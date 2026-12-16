#!/usr/bin/env python3
"""Convert G29 control inputs into NeuroDrive markers and a CSV trace.

City Car Driving 2.0 exposes no telemetry API, so this tool logs the signals
that are available without modifying the game: steering, throttle and brake.
Events are detected locally, posted to the NeuroDrive dashboard as markers (so
they share the EEG clock) and written to ``data/raw/<session>_game_events.csv``.

Windows usage:
    python tools/game_event_bridge.py --list
    python tools/game_event_bridge.py
    python tools/game_event_bridge.py --simulate          # no wheel needed
    python tools/game_event_bridge.py --duration 10 --simulate --no-api

Requirements:
    python -m pip install -r requirements-overlay.txt
"""

from __future__ import annotations

import argparse
import csv
import json
import logging
import math
import os
import re
import sys
import threading
import time
from collections import deque
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, Deque, Dict, List, Optional, Tuple

LOGGER = logging.getLogger("neurodrive.game_events")

REPO_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_CONFIG_PATH = REPO_ROOT / "config" / "game_events.json"
DEFAULT_DATA_DIR = REPO_ROOT / "data" / "raw"

if __package__:
    from .hud_client import http_json
else:  # executed as `python tools/game_event_bridge.py`
    from hud_client import http_json

try:
    import pylsl
except Exception:  # pragma: no cover - optional dependency
    pylsl = None


DEFAULT_CONFIG: Dict[str, Any] = {
    "url": "http://127.0.0.1:5000",
    "device": 0,
    "rate_hz": 50,
    "axes": {"steering": 0, "throttle": None, "brake": None, "clutch": 3},
    "pedals": {"invert": "auto"},
    "steering_range_deg": 900.0,
    "detector": {
        "hard_brake_pct": 85,
        "hard_brake_release_pct": 40,
        "hard_brake_hold_ms": 150,
        "steer_min_abs": 0.35,
        "steer_neutral_abs": 0.15,
        "steer_reversal_window_ms": 1200,
        "throttle_high_pct": 55,
        "throttle_drop_points": 40,
        "throttle_drop_window_ms": 300,
    },
    "cooldowns_ms": {
        "hard_brake": 1500,
        "steer_reversal": 1000,
        "throttle_drop": 1500,
    },
    "post_markers": True,
    "poll_interval_s": 1.5,
    "log_controls": True,
    "controls_flush_s": 1.0,
    "server_exit_grace_s": 30.0,
}


# ----------------------------------------------------------------------
# Data types
# ----------------------------------------------------------------------
@dataclass
class WheelSample:
    monotonic: float
    steer_raw: float
    steer_deg: float
    throttle_raw: float
    throttle_pct: float
    brake_raw: float
    brake_pct: float
    clutch_raw: float = 0.0
    clutch_pct: float = 0.0
    buttons: str = ""


@dataclass
class DetectedEvent:
    name: str
    note: str
    sample: WheelSample
    gap_ms: Optional[int] = None
    api_status: int = 0
    api_error: str = ""
    server_lsl: Optional[float] = None


def _normalise_pedal(value: float, invert: bool) -> float:
    """Match tools/g29_logger.py: most pedals rest near -1 and reach +1."""
    normalised = (float(value) + 1.0) / 2.0
    if invert:
        normalised = 1.0 - normalised
    return max(0.0, min(1.0, normalised)) * 100.0


# ----------------------------------------------------------------------
# Event detection (pure logic; unit-tested without hardware)
# ----------------------------------------------------------------------
class EventDetector:
    """Threshold detector for hard braking, steering reversals and lift-off."""

    def __init__(self, detector: Dict[str, Any], cooldowns: Dict[str, Any]) -> None:
        self.hard_brake_pct = float(detector.get("hard_brake_pct", 85))
        self.hard_brake_release_pct = float(detector.get("hard_brake_release_pct", 40))
        self.hard_brake_hold_s = float(detector.get("hard_brake_hold_ms", 150)) / 1000.0
        self.steer_min_abs = float(detector.get("steer_min_abs", 0.35))
        self.steer_neutral_abs = float(detector.get("steer_neutral_abs", 0.15))
        self.steer_window_s = float(detector.get("steer_reversal_window_ms", 1200)) / 1000.0
        self.throttle_high_pct = float(detector.get("throttle_high_pct", 55))
        self.throttle_drop_points = float(detector.get("throttle_drop_points", 40))
        self.throttle_window_s = float(detector.get("throttle_drop_window_ms", 300)) / 1000.0
        self.cooldown = {
            name: float(value) / 1000.0 for name, value in (cooldowns or {}).items()
        }
        self.reset()

    def reset(self) -> None:
        self._brake_since: Optional[float] = None
        self._brake_armed = True
        self._brake_last = -1e9

        self._steer_side = 0
        self._steer_prev_side = 0
        self._steer_neutral_at: Optional[float] = None
        self._steer_last = -1e9

        self._throttle_history: Deque[Tuple[float, float]] = deque()
        self._throttle_last = -1e9

    def _cooldown_ok(self, name: str, now: float, last: float) -> bool:
        return (now - last) >= self.cooldown.get(name, 0.0)

    def feed(self, sample: WheelSample) -> List[DetectedEvent]:
        events: List[DetectedEvent] = []
        now = sample.monotonic

        # ---- hard braking ------------------------------------------------
        if sample.brake_pct >= self.hard_brake_pct:
            if self._brake_since is None:
                self._brake_since = now
            held = now - self._brake_since
            if (
                self._brake_armed
                and held >= self.hard_brake_hold_s
                and self._cooldown_ok("hard_brake", now, self._brake_last)
            ):
                self._brake_armed = False
                self._brake_last = now
                events.append(
                    DetectedEvent(
                        name="HARD_BRAKE",
                        note=f"brake={sample.brake_pct:.0f}% held {held * 1000.0:.0f} ms",
                        sample=sample,
                    )
                )
        elif sample.brake_pct <= self.hard_brake_release_pct:
            self._brake_since = None
            self._brake_armed = True

        # ---- steering reversal ------------------------------------------
        abs_steer = abs(sample.steer_raw)
        if abs_steer >= self.steer_min_abs:
            side = 1 if sample.steer_raw > 0 else -1
            if (
                self._steer_prev_side
                and side != self._steer_prev_side
                and self._steer_neutral_at is not None
                and (now - self._steer_neutral_at) <= self.steer_window_s
                and self._cooldown_ok("steer_reversal", now, self._steer_last)
            ):
                self._steer_last = now
                events.append(
                    DetectedEvent(
                        name="STEER_REVERSAL",
                        note=(
                            f"steer={sample.steer_raw:+.2f} "
                            f"({sample.steer_deg:+.0f} deg) after "
                            f"{(now - self._steer_neutral_at) * 1000.0:.0f} ms"
                        ),
                        sample=sample,
                    )
                )
            self._steer_side = side
            self._steer_prev_side = side
            self._steer_neutral_at = None
        elif abs_steer <= self.steer_neutral_abs and self._steer_side != 0:
            self._steer_side = 0
            self._steer_neutral_at = now

        # ---- rapid throttle lift-off ------------------------------------
        self._throttle_history.append((now, sample.throttle_pct))
        while (
            self._throttle_history
            and now - self._throttle_history[0][0] > self.throttle_window_s
        ):
            self._throttle_history.popleft()
        peak_at, peak_pct = max(self._throttle_history, key=lambda item: item[1])
        if (
            peak_pct >= self.throttle_high_pct
            and (peak_pct - sample.throttle_pct) >= self.throttle_drop_points
            and self._cooldown_ok("throttle_drop", now, self._throttle_last)
        ):
            self._throttle_last = now
            self._throttle_history.clear()
            events.append(
                DetectedEvent(
                    name="THROTTLE_DROP",
                    note=(
                        f"throttle {peak_pct:.0f}% -> {sample.throttle_pct:.0f}% "
                        f"in {(now - peak_at) * 1000.0:.0f} ms"
                    ),
                    sample=sample,
                )
            )

        return events


# ----------------------------------------------------------------------
# HTTP session watcher
# ----------------------------------------------------------------------
class SessionWatcher(threading.Thread):
    """Poll /api/state so markers are only written inside an active session."""

    def __init__(self, api_url: str, interval_s: float = 1.5) -> None:
        super().__init__(name="session-watcher", daemon=True)
        self.api_url = api_url.rstrip("/")
        self.interval_s = max(0.5, float(interval_s))
        self._stop_event = threading.Event()
        self._lock = threading.Lock()
        self.active = False
        self.online = False
        self.session_id: Optional[str] = None
        self.segment_id = ""
        self.error = ""

    def run(self) -> None:
        while not self._stop_event.is_set():
            status, state = http_json(f"{self.api_url}/api/state", timeout=2.0)
            self._apply(status, state)
            self._stop_event.wait(self.interval_s)

    def _apply(self, status: int, state: Dict[str, Any]) -> None:
        with self._lock:
            self.online = status == 200
            if status == 200:
                session = state.get("session") or {}
                self.active = bool(session.get("active"))
                self.session_id = str(session.get("id")) if self.active else None
                segment = state.get("segment") or {}
                self.segment_id = (
                    str(segment.get("started_at") or "open")
                    if segment.get("active")
                    else ""
                )
                self.error = ""
            else:
                self.active = False
                self.error = str(state.get("error") or f"HTTP {status}")

    def prime(self, timeout_s: float = 5.0) -> bool:
        """Fetch the state once so the first events are not dropped at startup."""
        deadline = time.monotonic() + max(0.5, timeout_s)
        while time.monotonic() < deadline and not self._stop_event.is_set():
            status, state = http_json(f"{self.api_url}/api/state", timeout=2.0)
            self._apply(status, state)
            if status == 200:
                return True
            self._stop_event.wait(0.25)
        return False

    def snapshot(self) -> Tuple[bool, bool, Optional[str], str, str]:
        with self._lock:
            return self.active, self.online, self.session_id, self.segment_id, self.error

    def stop(self) -> None:
        self._stop_event.set()


# ----------------------------------------------------------------------
# CSV output
# ----------------------------------------------------------------------
class GameEventWriter:
    FIELDS = [
        "timestamp_lsl_s",
        "host_time_iso",
        "session_id",
        "segment_id",
        "event_type",
        "steer_raw",
        "steer_deg_est",
        "throttle_raw",
        "throttle_pct",
        "brake_raw",
        "brake_pct",
        "gap_ms",
        "api_status",
        "note",
    ]

    def __init__(self, data_dir: Path) -> None:
        self.data_dir = Path(data_dir)
        self.session_id: Optional[str] = None
        self.path: Optional[Path] = None
        self._handle = None
        self._writer: Optional[csv.DictWriter] = None

    def _lsl_now(self) -> str:
        if pylsl is not None:
            try:
                return f"{pylsl.local_clock():.6f}"
            except Exception:
                pass
        return ""

    def ensure_session(self, session_id: str) -> None:
        if not session_id:
            return
        if self._writer is not None and session_id == self.session_id:
            return
        self.close()
        safe = re.sub(r"[^A-Za-z0-9_.-]+", "_", session_id).strip("_") or "session"
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.path = self.data_dir / f"{safe}_game_events.csv"
        self._handle = self.path.open("w", newline="", encoding="utf-8")
        self._writer = csv.DictWriter(self._handle, fieldnames=self.FIELDS)
        self._writer.writeheader()
        self._handle.flush()
        self.session_id = session_id
        LOGGER.info("Writing game events to %s", self.path)

    def write(self, event: DetectedEvent, session_id: str, segment_id: str) -> None:
        if self._writer is None or self._handle is None:
            return
        sample = event.sample
        timestamp = (
            f"{event.server_lsl:.6f}"
            if event.server_lsl is not None
            else self._lsl_now()
        )
        self._writer.writerow(
            {
                "timestamp_lsl_s": timestamp,
                "host_time_iso": datetime.now().isoformat(timespec="milliseconds"),
                "session_id": session_id,
                "segment_id": segment_id,
                "event_type": event.name,
                "steer_raw": f"{sample.steer_raw:.6f}",
                "steer_deg_est": f"{sample.steer_deg:.3f}",
                "throttle_raw": f"{sample.throttle_raw:.6f}",
                "throttle_pct": f"{sample.throttle_pct:.3f}",
                "brake_raw": f"{sample.brake_raw:.6f}",
                "brake_pct": f"{sample.brake_pct:.3f}",
                "gap_ms": "" if event.gap_ms is None else str(event.gap_ms),
                "api_status": str(event.api_status),
                "note": event.note + (f" | {event.api_error}" if event.api_error else ""),
            }
        )
        self._handle.flush()

    def close(self) -> None:
        if self._handle is not None:
            try:
                self._handle.close()
            except Exception:
                pass
        self._handle = None
        self._writer = None
        self.session_id = None


class ControlWriter:
    """Continuous G29 trace at the bridge sample rate.

    Columns match tools/g29_logger.py so existing analysis scripts keep working.
    """

    FIELDS = [
        "timestamp_lsl_s",
        "host_time_iso",
        "session_id",
        "source",
        "steering_raw",
        "steering_deg_est",
        "throttle_raw",
        "throttle_pct",
        "brake_raw",
        "brake_pct",
        "clutch_raw",
        "clutch_pct",
        "buttons",
    ]

    def __init__(self, data_dir: Path, flush_interval_s: float = 1.0) -> None:
        self.data_dir = Path(data_dir)
        self.flush_interval_s = max(0.2, float(flush_interval_s))
        self.session_id: Optional[str] = None
        self.path: Optional[Path] = None
        self._handle = None
        self._writer: Optional[csv.DictWriter] = None
        self._last_flush = 0.0

    @staticmethod
    def _lsl_now() -> str:
        if pylsl is not None:
            try:
                return f"{pylsl.local_clock():.6f}"
            except Exception:
                pass
        return ""

    def ensure_session(self, session_id: str) -> None:
        if not session_id:
            return
        if self._writer is not None and session_id == self.session_id:
            return
        self.close()
        safe = re.sub(r"[^A-Za-z0-9_.-]+", "_", session_id).strip("_") or "session"
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.path = self.data_dir / f"{safe}_telemetry.csv"
        self._handle = self.path.open("w", newline="", encoding="utf-8")
        self._writer = csv.DictWriter(self._handle, fieldnames=self.FIELDS)
        self._writer.writeheader()
        self._handle.flush()
        self.session_id = session_id
        self._last_flush = time.monotonic()
        LOGGER.info("Writing controls to %s", self.path)

    def write(self, sample: WheelSample, session_id: str, source: str) -> None:
        if self._writer is None or self._handle is None:
            return
        self._writer.writerow(
            {
                "timestamp_lsl_s": self._lsl_now(),
                "host_time_iso": datetime.now().isoformat(timespec="milliseconds"),
                "session_id": session_id,
                "source": source,
                "steering_raw": f"{sample.steer_raw:.6f}",
                "steering_deg_est": f"{sample.steer_deg:.3f}",
                "throttle_raw": f"{sample.throttle_raw:.6f}",
                "throttle_pct": f"{sample.throttle_pct:.3f}",
                "brake_raw": f"{sample.brake_raw:.6f}",
                "brake_pct": f"{sample.brake_pct:.3f}",
                "clutch_raw": f"{sample.clutch_raw:.6f}",
                "clutch_pct": f"{sample.clutch_pct:.3f}",
                "buttons": sample.buttons,
            }
        )
        now = time.monotonic()
        if now - self._last_flush >= self.flush_interval_s:
            self._handle.flush()
            self._last_flush = now

    def close(self) -> None:
        if self._handle is not None:
            try:
                self._handle.flush()
                self._handle.close()
            except Exception:
                pass
        self._handle = None
        self._writer = None
        self.session_id = None


# ----------------------------------------------------------------------
# Input sources
# ----------------------------------------------------------------------
class JoystickSource:
    def __init__(
        self,
        device: int,
        axes: Dict[str, Any],
        pedals: Dict[str, Any],
        steering_range_deg: float,
    ) -> None:
        try:
            os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
            import pygame
        except Exception as exc:
            raise RuntimeError(
                "pygame is not installed. Run: python -m pip install -r requirements-overlay.txt"
            ) from exc

        self.pygame = pygame
        self.pygame.init()
        self.pygame.joystick.init()
        if self.pygame.joystick.get_count() == 0:
            raise RuntimeError(
                "No joystick/wheel detected. Connect the G29, check Windows Game Controllers, "
                "or use --simulate."
            )
        if device < 0 or device >= self.pygame.joystick.get_count():
            raise RuntimeError(f"Device index {device} is out of range.")
        self.joystick = self.pygame.joystick.Joystick(device)
        self.joystick.init()

        num_axes = self.joystick.get_numaxes()
        auto_invert = num_axes == 4
        steering = axes.get("steering", 0)
        throttle = axes.get("throttle")
        brake = axes.get("brake")
        if throttle is None:
            throttle = 1 if auto_invert else 4
        if brake is None:
            brake = 2 if auto_invert else 5
        invert = pedals.get("invert", "auto")
        if isinstance(invert, str) and invert.lower() == "auto":
            invert = auto_invert
        self.steer_axis = int(steering)
        self.throttle_axis = int(throttle)
        self.brake_axis = int(brake)
        self.clutch_axis = int(axes.get("clutch", 3))
        self.invert = bool(invert)
        self.clutch_invert = bool(pedals.get("clutch_invert", False))
        self.steering_range_deg = float(steering_range_deg)
        self.device_name = self.joystick.get_name()
        self.num_axes = num_axes
        self.num_buttons = self.joystick.get_numbuttons()
        LOGGER.info(
            "Wheel: %s | axes=%d steering=%d throttle=%d brake=%d clutch=%d invert=%s",
            self.device_name,
            num_axes,
            self.steer_axis,
            self.throttle_axis,
            self.brake_axis,
            self.clutch_axis,
            self.invert,
        )

    def read(self) -> WheelSample:
        self.pygame.event.pump()
        axes = [self.joystick.get_axis(i) for i in range(self.num_axes)]

        def axis(index: int) -> float:
            return float(axes[index]) if 0 <= index < len(axes) else 0.0

        steer_raw = axis(self.steer_axis)
        throttle_raw = axis(self.throttle_axis)
        brake_raw = axis(self.brake_axis)
        clutch_raw = axis(self.clutch_axis)
        buttons = ";".join(
            str(index)
            for index in range(self.num_buttons)
            if self.joystick.get_button(index)
        )
        return WheelSample(
            monotonic=time.monotonic(),
            steer_raw=steer_raw,
            steer_deg=steer_raw * (self.steering_range_deg / 2.0),
            throttle_raw=throttle_raw,
            throttle_pct=_normalise_pedal(throttle_raw, self.invert),
            brake_raw=brake_raw,
            brake_pct=_normalise_pedal(brake_raw, self.invert),
            clutch_raw=clutch_raw,
            clutch_pct=_normalise_pedal(clutch_raw, self.clutch_invert),
            buttons=buttons,
        )

    def close(self) -> None:
        try:
            self.pygame.quit()
        except Exception:
            pass


class SimulatedSource:
    """Deterministic input for pipeline tests and demos without a wheel."""

    def __init__(self) -> None:
        self.started = time.monotonic()

    def read(self) -> WheelSample:
        t = time.monotonic() - self.started
        steer_raw = 0.55 * math.sin(2 * math.pi * 0.27 * t) + 0.03 * math.sin(
            2 * math.pi * 2.3 * t
        )
        throttle_pct = 65.0 + 20.0 * math.sin(2 * math.pi * 0.08 * t)
        brake_pct = 92.0 if (t % 6.0) < 0.45 else 4.0
        return WheelSample(
            monotonic=time.monotonic(),
            steer_raw=steer_raw,
            steer_deg=steer_raw * 450.0,
            throttle_raw=throttle_pct / 100.0 * 2.0 - 1.0,
            throttle_pct=throttle_pct,
            brake_raw=brake_pct / 100.0 * 2.0 - 1.0,
            brake_pct=brake_pct,
        )


def list_devices() -> int:
    try:
        os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
        import pygame
    except Exception as exc:
        print("ERROR: pygame is not installed.")
        print(f"  {exc}")
        print("Install it with: python -m pip install -r requirements-overlay.txt")
        return 1
    pygame.init()
    pygame.joystick.init()
    count = pygame.joystick.get_count()
    if count == 0:
        print("No joystick/wheel detected.")
        pygame.quit()
        return 2
    print(f"Detected {count} joystick device(s):")
    for index in range(count):
        joystick = pygame.joystick.Joystick(index)
        joystick.init()
        print(f"\n[{index}] {joystick.get_name()}")
        print(
            f"    axes: {joystick.get_numaxes()}, "
            f"buttons: {joystick.get_numbuttons()}, hats: {joystick.get_numhats()}"
        )
        for axis_index in range(joystick.get_numaxes()):
            print(f"    axis {axis_index}: {joystick.get_axis(axis_index):+.3f}")
    pygame.quit()
    return 0


# ----------------------------------------------------------------------
# Config / CLI
# ----------------------------------------------------------------------
def _deep_merge(base: Dict[str, Any], overlay: Dict[str, Any]) -> Dict[str, Any]:
    result = dict(base)
    for key, value in overlay.items():
        if isinstance(value, dict) and isinstance(result.get(key), dict):
            result[key] = _deep_merge(result[key], value)
        else:
            result[key] = value
    return result


def load_config(path: Path) -> Dict[str, Any]:
    config = DEFAULT_CONFIG
    if path.exists():
        try:
            with path.open("r", encoding="utf-8") as handle:
                config = _deep_merge(config, json.load(handle))
        except Exception as exc:
            LOGGER.warning("Could not read %s: %s (using defaults)", path, exc)
    else:
        LOGGER.warning("Config not found at %s; using defaults", path)
    return config


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Detect driving events from G29 inputs and forward them to NeuroDrive"
    )
    parser.add_argument("--config", help=f"config path (default: {DEFAULT_CONFIG_PATH})")
    parser.add_argument("--url", help="NeuroDrive base URL")
    parser.add_argument("--device", type=int, help="joystick index")
    parser.add_argument("--rate", type=float, help="samples per second")
    parser.add_argument("--steering-axis", type=int, help="steering axis index")
    parser.add_argument("--throttle-axis", type=int, help="throttle axis index")
    parser.add_argument("--brake-axis", type=int, help="brake axis index")
    parser.add_argument(
        "--pedal-invert",
        choices=("auto", "true", "false"),
        help="pedal axis inversion",
    )
    parser.add_argument(
        "--session-id",
        help="session id to use with --no-api (default: OFFLINE)",
    )
    parser.add_argument(
        "--data-dir",
        default=str(DEFAULT_DATA_DIR),
        help=f"CSV output directory (default: {DEFAULT_DATA_DIR})",
    )
    parser.add_argument(
        "--no-api",
        action="store_true",
        help="do not post markers to the dashboard (CSV only)",
    )
    parser.add_argument(
        "--no-controls",
        action="store_true",
        help="do not write the continuous G29 telemetry CSV",
    )
    parser.add_argument(
        "--simulate",
        action="store_true",
        help="generate synthetic inputs instead of reading a wheel",
    )
    parser.add_argument(
        "--duration",
        type=float,
        default=0.0,
        help="stop after N seconds (0 = until Ctrl+C)",
    )
    parser.add_argument("--list", action="store_true", help="list joystick devices and exit")
    parser.add_argument("--verbose", action="store_true", help="debug logging")
    return parser


def main() -> int:
    args = build_parser().parse_args()
    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(asctime)s %(levelname)-7s %(message)s",
        datefmt="%H:%M:%S",
    )

    if args.list:
        return list_devices()

    config_path = Path(args.config).resolve() if args.config else DEFAULT_CONFIG_PATH
    config = load_config(config_path)
    if args.url:
        config["url"] = args.url
    if args.device is not None:
        config["device"] = args.device
    if args.rate:
        config["rate_hz"] = args.rate
    axes = dict(config.get("axes") or {})
    if args.steering_axis is not None:
        axes["steering"] = args.steering_axis
    if args.throttle_axis is not None:
        axes["throttle"] = args.throttle_axis
    if args.brake_axis is not None:
        axes["brake"] = args.brake_axis
    pedals = dict(config.get("pedals") or {})
    if args.pedal_invert:
        pedals["invert"] = args.pedal_invert

    rate = max(1.0, float(config.get("rate_hz", 50)))
    api_url = str(config.get("url", "http://127.0.0.1:5000")).rstrip("/")

    detector = EventDetector(
        config.get("detector") or {},
        config.get("cooldowns_ms") or {},
    )
    writer = GameEventWriter(Path(args.data_dir))
    log_controls = bool(config.get("log_controls", True)) and not args.no_controls
    control_writer = (
        ControlWriter(Path(args.data_dir), float(config.get("controls_flush_s", 1.0)))
        if log_controls
        else None
    )
    source_label = "SIM" if args.simulate else "G29"
    server_exit_grace_s = float(config.get("server_exit_grace_s", 30.0))

    watcher: Optional[SessionWatcher] = None
    post_markers = bool(config.get("post_markers", True)) and not args.no_api
    if post_markers:
        watcher = SessionWatcher(
            api_url, float(config.get("poll_interval_s", 1.5))
        )
        watcher.start()
        if watcher.prime():
            LOGGER.info("Posting markers to %s/api/marker", api_url)
        else:
            LOGGER.warning(
                "Server not reachable yet at %s; will keep retrying", api_url
            )
    else:
        LOGGER.info("API disabled: writing CSV only")

    # Create the input source after the session watcher is ready so the first
    # samples (and the simulation clock) start together with the main loop.
    source: Any
    if args.simulate:
        source = SimulatedSource()
        LOGGER.info("Simulation mode: synthetic steering, throttle and brake")
    else:
        try:
            source = JoystickSource(
                int(config.get("device", 0)),
                axes,
                pedals,
                float(config.get("steering_range_deg", 900.0)),
            )
        except RuntimeError as exc:
            if watcher is not None:
                watcher.stop()
            LOGGER.error("%s", exc)
            return 2

    offline_session = args.session_id or "OFFLINE"
    LOGGER.info("Event thresholds: %s", config.get("detector"))
    LOGGER.info("Press Ctrl+C to stop.")

    interval = 1.0 / rate
    next_sample = time.perf_counter()
    deadline = time.monotonic() + args.duration if args.duration > 0 else None
    last_event_at: Optional[float] = None
    last_wait_log = 0.0
    event_count = 0
    was_online = False
    offline_since: Optional[float] = None

    try:
        while True:
            now = time.perf_counter()
            if now < next_sample:
                time.sleep(min(interval, next_sample - now))
                continue
            next_sample += interval

            try:
                sample = source.read()
            except Exception as exc:
                LOGGER.error("Input read failed: %s", exc)
                break

            # Resolve the session once per sample; the control log and event
            # log must agree on the session id.
            session_id = offline_session
            segment_id = ""
            active = True
            online = True
            error = ""
            if watcher is not None:
                active, online, active_session, segment_id, error = watcher.snapshot()
                if active:
                    session_id = active_session or "session"
                if online:
                    was_online = True
                    offline_since = None
                elif was_online:
                    if offline_since is None:
                        offline_since = time.monotonic()
                    elif time.monotonic() - offline_since >= server_exit_grace_s:
                        LOGGER.warning(
                            "NeuroDrive server offline for %.0fs; stopping the bridge.",
                            server_exit_grace_s,
                        )
                        break

            if control_writer is not None:
                if active and session_id:
                    control_writer.ensure_session(session_id)
                    control_writer.write(sample, session_id, source_label)
                else:
                    control_writer.close()

            if not active:
                now_mono = time.monotonic()
                if now_mono - last_wait_log > 10.0:
                    detail = (
                        "no active session"
                        if online
                        else f"server not reachable ({error or 'connection failed'})"
                    )
                    LOGGER.info("Waiting for recording: %s", detail)
                    last_wait_log = now_mono

            for event in detector.feed(sample):
                gap: Optional[int] = None
                if last_event_at is not None:
                    gap = int(round((sample.monotonic - last_event_at) * 1000.0))
                event.gap_ms = gap
                last_event_at = sample.monotonic

                if not active:
                    continue

                writer.ensure_session(session_id)
                if post_markers:
                    status, body = http_json(
                        f"{api_url}/api/marker",
                        payload={"marker": event.name, "label": event.note},
                    )
                    event.api_status = status
                    if status != 200:
                        event.api_error = str(body.get("error") or f"HTTP {status}")
                    else:
                        # Use the server marker time so EEG and driving events share
                        # exactly the same LSL timestamp.
                        for marker_event in reversed(body.get("recent_markers") or []):
                            if marker_event.get("marker") == event.name:
                                try:
                                    event.server_lsl = float(marker_event.get("lsl_time_s"))
                                except (TypeError, ValueError):
                                    pass
                                break
                else:
                    event.api_status = -1

                writer.write(event, session_id, segment_id)
                event_count += 1
                LOGGER.info(
                    "EVENT %-15s | %s | session=%s marker=%s",
                    event.name,
                    event.note,
                    session_id,
                    event.api_status if post_markers else "n/a",
                )

            if deadline is not None and time.monotonic() >= deadline:
                break
    except KeyboardInterrupt:
        LOGGER.info("Stopping game event bridge...")
    finally:
        if watcher is not None:
            watcher.stop()
        writer.close()
        if control_writer is not None:
            control_writer.close()
        try:
            source.close()
        except Exception:
            pass
        LOGGER.info("Detected %d event(s).", event_count)

    return 0


if __name__ == "__main__":
    sys.exit(main())
