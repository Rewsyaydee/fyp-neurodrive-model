#!/usr/bin/env python3
"""Own the complete NeuroDrive session lifecycle.

One process starts the dashboard, the EEG stream (OpenMuse or muselsl), the
in-game HUD overlay and the G29 event bridge. When the dashboard exits - for
example after the researcher clicks "Stop NeuroDrive" - every child process is
terminated. The game itself is never started or stopped by this runner.

Used by:
    tools/start_stream.py   (Muse S Athena / OpenMuse)
    tools/start_muselsl.py  (Muse 2 / original Muse S)
"""

from __future__ import annotations

import ctypes
import ctypes.wintypes
import importlib.util
import json
import os
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

ROOT = Path(__file__).resolve().parents[1]
API_URL = "http://127.0.0.1:5000"
DASHBOARD_URL = API_URL + "/"

# Muse connection supervisor settings (seconds).
STREAM_RESTART_DELAY_S = 5.0  # kept for backwards compatibility
STREAM_RESTART_DELAYS_S = (1.0, 2.0, 5.0, 10.0, 20.0, 30.0)
STREAM_CONNECT_TIMEOUT_S = 30.0
STREAM_STALE_TIMEOUT_S = 8.0
STREAM_STABLE_CONNECTION_S = 10.0
STREAM_SCAN_TIMEOUT_S = 5.0
STREAM_SCAN_RETRY_S = 3.0

MUSE_STATUS_PATH = ROOT / "data" / "metadata" / "muse_status.json"
MUSE_RECONNECT_FLAG = ROOT / "data" / "metadata" / "muse_reconnect.flag"

if __package__:
    from .hud_client import http_json
else:  # executed as `python tools/start_stream.py`
    from hud_client import http_json

# ----------------------------------------------------------------------
# Windows: kill every child when the supervisor dies
# ----------------------------------------------------------------------
JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE = 0x00002000
JOB_OBJECT_EXTENDED_LIMIT_INFORMATION_CLASS = 9


class _IO_COUNTERS(ctypes.Structure):
    _fields_ = [
        ("ReadOperationCount", ctypes.c_uint64),
        ("WriteOperationCount", ctypes.c_uint64),
        ("OtherOperationCount", ctypes.c_uint64),
        ("ReadTransferCount", ctypes.c_uint64),
        ("WriteTransferCount", ctypes.c_uint64),
        ("OtherTransferCount", ctypes.c_uint64),
    ]


class _JOBOBJECT_BASIC_LIMIT_INFORMATION(ctypes.Structure):
    _fields_ = [
        ("PerProcessUserTimeLimit", ctypes.c_int64),
        ("PerJobUserTimeLimit", ctypes.c_int64),
        ("LimitFlags", ctypes.wintypes.DWORD),
        ("MinimumWorkingSetSize", ctypes.c_size_t),
        ("MaximumWorkingSetSize", ctypes.c_size_t),
        ("ActiveProcessLimit", ctypes.wintypes.DWORD),
        ("Affinity", ctypes.c_size_t),
        ("PriorityClass", ctypes.wintypes.DWORD),
        ("SchedulingClass", ctypes.wintypes.DWORD),
    ]


class _JOBOBJECT_EXTENDED_LIMIT_INFORMATION(ctypes.Structure):
    _fields_ = [
        ("BasicLimitInformation", _JOBOBJECT_BASIC_LIMIT_INFORMATION),
        ("IoInfo", _IO_COUNTERS),
        ("ProcessMemoryLimit", ctypes.c_size_t),
        ("JobMemoryLimit", ctypes.c_size_t),
        ("PeakProcessMemoryUsed", ctypes.c_size_t),
        ("PeakJobMemoryUsed", ctypes.c_size_t),
    ]


_JOB_HANDLE = None


def install_kill_on_close_job() -> None:
    """Put this process in a job so closing the launcher kills its children.

    The game is launched manually outside this job, so it keeps running.
    """
    global _JOB_HANDLE
    if os.name != "nt" or _JOB_HANDLE is not None:
        return
    try:
        kernel32 = ctypes.windll.kernel32
        kernel32.CreateJobObjectW.restype = ctypes.wintypes.HANDLE
        kernel32.CreateJobObjectW.argtypes = [ctypes.c_void_p, ctypes.wintypes.LPCWSTR]
        kernel32.AssignProcessToJobObject.argtypes = [
            ctypes.wintypes.HANDLE,
            ctypes.wintypes.HANDLE,
        ]
        kernel32.GetCurrentProcess.restype = ctypes.wintypes.HANDLE

        job = kernel32.CreateJobObjectW(None, None)
        if not job:
            print("Note: could not create a Windows cleanup job.")
            return

        info = _JOBOBJECT_EXTENDED_LIMIT_INFORMATION()
        info.BasicLimitInformation.LimitFlags = JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
        ok = kernel32.SetInformationJobObject(
            job,
            JOB_OBJECT_EXTENDED_LIMIT_INFORMATION_CLASS,
            ctypes.byref(info),
            ctypes.sizeof(info),
        )
        if not ok:
            print("Note: could not configure the Windows cleanup job.")
            kernel32.CloseHandle(job)
            return

        if not kernel32.AssignProcessToJobObject(job, kernel32.GetCurrentProcess()):
            print("Note: could not attach the launcher to the cleanup job.")
            kernel32.CloseHandle(job)
            return
        _JOB_HANDLE = job
    except Exception as exc:  # pragma: no cover - Windows-specific
        print(f"Note: Windows cleanup job unavailable ({exc}).")


# ----------------------------------------------------------------------
# Small helpers
# ----------------------------------------------------------------------
def _available(module: str) -> bool:
    try:
        return importlib.util.find_spec(module) is not None
    except Exception:
        return False


def _state() -> Tuple[int, Dict[str, Any]]:
    return http_json(f"{API_URL}/api/state", timeout=2.0)


def _probe_stream() -> Optional[Dict[str, Any]]:
    status, body = http_json(f"{API_URL}/api/stream/probe", timeout=3.0)
    if status == 200 and body.get("ok") and body.get("stream"):
        return body["stream"]
    return None


def _session_active(state: Dict[str, Any]) -> bool:
    return bool((state.get("session") or {}).get("active"))


def _stream_connected(state: Dict[str, Any]) -> bool:
    return bool((state.get("stream") or {}).get("connected"))


def default_session_id() -> str:
    return time.strftime("SESSION_%Y%m%d_%H%M%S")


def _terminate(process: Optional[subprocess.Popen], name: str) -> None:
    if process is None or process.poll() is not None:
        return
    print(f"Stopping {name}...")
    try:
        process.terminate()
        process.wait(timeout=5)
    except subprocess.TimeoutExpired:
        try:
            process.kill()
            process.wait(timeout=5)
        except Exception:
            pass
    except Exception:
        pass


def _start(cmd: List[str], name: str) -> Optional[subprocess.Popen]:
    try:
        process = subprocess.Popen(cmd, cwd=ROOT, env=os.environ.copy())
        print(f"{name} started (pid {process.pid}).")
        return process
    except Exception as exc:
        print(f"Could not start {name}: {exc}")
        return None


def _extract_address(cmd: Optional[List[str]]) -> str:
    if not cmd:
        return ""
    try:
        index = cmd.index("--address")
    except ValueError:
        return ""
    if index + 1 < len(cmd):
        candidate = str(cmd[index + 1]).strip()
        if candidate and not candidate.startswith("-"):
            return candidate
    return ""


def _default_muse_scanner(timeout: float) -> Any:
    """Scan for Muse headsets with OpenMuse's BLE helper."""
    from OpenMuse.muse import find_muse

    return find_muse(timeout=timeout, verbose=False)


def _scan_items(found: Any) -> List[Tuple[str, str]]:
    items: List[Tuple[str, str]] = []
    for entry in found or []:
        if isinstance(entry, dict):
            address = str(entry.get("address") or entry.get("mac") or "").strip()
            name = str(entry.get("name") or "").strip()
        else:
            address = str(entry or "").strip()
            name = ""
        if address:
            items.append((name, address))
    return items


class StreamManager:
    """Supervise the EEG stream process (OpenMuse / muselsl).

    Watches for process exits, missing LSL streams, stalled samples and manual
    reconnect requests. Restarts with backoff and records a status snapshot for
    the dashboard (``data/metadata/muse_status.json``).
    """

    def __init__(
        self,
        cmd: Optional[List[str]],
        label: str,
        *,
        address: Optional[str] = None,
        scan_enabled: bool = False,
        auto_address: bool = False,
        scanner: Optional[Callable[[float], Any]] = None,
        scan_timeout_s: Optional[float] = None,
        scan_retry_s: Optional[float] = None,
        connect_timeout_s: Optional[float] = None,
        stale_timeout_s: Optional[float] = None,
        stable_connection_s: Optional[float] = None,
        restart_delays_s: Optional[Tuple[float, ...]] = None,
        status_path: Optional[Path] = MUSE_STATUS_PATH,
        reconnect_flag_path: Optional[Path] = MUSE_RECONNECT_FLAG,
        start_process: Optional[Callable[[List[str], str], Optional[subprocess.Popen]]] = None,
        on_address_selected: Optional[Callable[[str, str], None]] = None,
        clock: Callable[[], float] = time.monotonic,
        log: Callable[[str], None] = print,
    ) -> None:
        self.cmd = list(cmd) if cmd is not None else None
        self.label = label
        self.address = (address if address is not None else _extract_address(self.cmd) or os.environ.get("NEURODRIVE_ATHENA_ADDRESS", "")).strip()
        self.scan_enabled = bool(scan_enabled)
        self.auto_address = bool(auto_address)
        self._scanner = scanner
        if self._scanner is None and self.scan_enabled:
            self._scanner = _default_muse_scanner
        self._scanner_unavailable = self._scanner is None
        self.scan_timeout_s = float(scan_timeout_s if scan_timeout_s is not None else STREAM_SCAN_TIMEOUT_S)
        self.scan_retry_s = float(scan_retry_s if scan_retry_s is not None else STREAM_SCAN_RETRY_S)
        self.connect_timeout_s = float(connect_timeout_s if connect_timeout_s is not None else STREAM_CONNECT_TIMEOUT_S)
        self.stale_timeout_s = float(stale_timeout_s if stale_timeout_s is not None else STREAM_STALE_TIMEOUT_S)
        self.stable_connection_s = float(stable_connection_s if stable_connection_s is not None else STREAM_STABLE_CONNECTION_S)
        self.restart_delays_s = tuple(restart_delays_s or STREAM_RESTART_DELAYS_S)
        self.status_path = Path(status_path) if status_path is not None else None
        self.reconnect_flag_path = Path(reconnect_flag_path) if reconnect_flag_path is not None else None
        self._start_process = start_process or _start
        self.on_address_selected = on_address_selected
        self.clock = clock
        self.log = log

        self.process: Optional[subprocess.Popen] = None
        self.state = "idle"
        self.attempt = 0
        self.drops = 0
        self.last_error = ""
        self.last_sample_age_s: Optional[float] = None
        self._failures = 0
        self._spawned_at: Optional[float] = None
        self._next_action_at = 0.0
        self._connected_seen = False
        self._connected_since: Optional[float] = None
        self._lost_since: Optional[float] = None
        self._last_status_write = -1.0e9
        self._last_status_state: Optional[str] = None
        self._last_wait_message = ""

    # ------------------------------------------------------------------
    # Status helpers
    # ------------------------------------------------------------------
    def snapshot(self) -> Dict[str, Any]:
        alive = False
        if self.process is not None:
            try:
                alive = self.process.poll() is None
            except Exception:
                alive = False
        return {
            "state": self.state,
            "label": self.label,
            "address": self.address,
            "attempt": self.attempt,
            "drops": self.drops,
            "failures": self._failures,
            "last_error": self.last_error,
            "last_sample_age_s": self.last_sample_age_s,
            "process_alive": alive,
            "updated_at": datetime.now().isoformat(timespec="seconds"),
        }

    def _write_status(self, now: float, force: bool = False) -> None:
        if self.status_path is None:
            return
        state_changed = self.state != self._last_status_state
        if not force and not state_changed and now - self._last_status_write < 1.0:
            return
        self._last_status_write = now
        self._last_status_state = self.state
        try:
            self.status_path.parent.mkdir(parents=True, exist_ok=True)
            temporary = self.status_path.with_name(self.status_path.name + ".tmp")
            temporary.write_text(json.dumps(self.snapshot(), indent=2), encoding="utf-8")
            os.replace(temporary, self.status_path)
        except Exception:
            pass

    def _consume_reconnect_flag(self) -> bool:
        if self.reconnect_flag_path is None:
            return False
        try:
            if self.reconnect_flag_path.exists():
                self.reconnect_flag_path.unlink()
                return True
        except OSError:
            pass
        return False

    # ------------------------------------------------------------------
    # Process and connection helpers
    # ------------------------------------------------------------------
    def _reset_connection(self) -> None:
        self._connected_seen = False
        self._connected_since = None
        self._lost_since = None
        self._spawned_at = None

    def _stop_process(self) -> None:
        if self.process is not None:
            _terminate(self.process, self.label)
            self.process = None
        self._reset_connection()

    def _schedule_restart(self, now: float) -> None:
        delay = self.restart_delays_s[min(self._failures, len(self.restart_delays_s) - 1)]
        self._failures += 1
        self._next_action_at = now + delay
        self.state = "reconnecting"

    def _command_for_address(self, address: str) -> List[str]:
        command = list(self.cmd or [])
        if not address:
            return command
        try:
            index = command.index("--address")
        except ValueError:
            insert_at = command.index("stream") + 1 if "stream" in command else len(command)
            command[insert_at:insert_at] = ["--address", address]
            return command
        if index + 1 < len(command):
            command[index + 1] = address
        else:
            command.append(address)
        return command

    def _select_address(self, items: List[Tuple[str, str]]) -> Optional[str]:
        configured = (self.address or "").strip()
        if configured:
            for _name, addr in items:
                if addr.casefold() == configured.casefold():
                    return addr
        if not configured and items:
            return items[0][1]
        if self.auto_address and items:
            return items[0][1]
        return None

    def _scan(self, now: float) -> Optional[List[Tuple[str, str]]]:
        if self._scanner is None or self._scanner_unavailable:
            return None
        try:
            self.log(f"{self.label}: scanning for Muse headset ({self.scan_timeout_s:.0f} s)...")
            found = self._scanner(self.scan_timeout_s)
        except Exception as exc:
            self.log(f"{self.label}: Bluetooth scan unavailable ({exc}); using configured address.")
            self._scanner_unavailable = True
            return None
        return _scan_items(found)

    def _spawn(self, now: float) -> None:
        if self.cmd is None:
            return
        command = self._command_for_address(self.address)
        self.attempt += 1
        self._spawned_at = now
        self._connected_seen = False
        self._connected_since = None
        self._lost_since = None
        self.state = "connecting"
        self.last_error = ""
        self.log(f"{self.label}: connecting to {self.address or 'Muse'} (attempt {self.attempt})...")
        self.process = self._start_process(command, self.label)
        if self.process is None:
            self.last_error = f"Could not start {self.label}."
            self._schedule_restart(now)

    # ------------------------------------------------------------------
    # Main loop entry point
    # ------------------------------------------------------------------
    def ensure(self, health: Optional[Dict[str, Any]] = None) -> None:
        if self.cmd is None:
            return
        now = self.clock()
        health = health or {}
        connected = bool(health.get("connected"))
        age = health.get("last_sample_age_s")
        if age is not None:
            try:
                self.last_sample_age_s = round(float(age), 3)
            except (TypeError, ValueError):
                pass
        elif connected:
            self.last_sample_age_s = 0.0
        elif not health:
            self.last_sample_age_s = None

        if self._consume_reconnect_flag():
            self.log(f"{self.label}: manual reconnect requested.")
            self._stop_process()
            self._failures = 0
            self.attempt = 0
            self.last_error = "Reconnect requested"
            self.state = "reconnecting"
            self._next_action_at = now + 0.1
            self._write_status(now, force=True)
            return

        if self.process is not None:
            exit_code = self.process.poll()
            if exit_code is not None:
                was_connected = self._connected_seen
                self.process = None
                self._reset_connection()
                if was_connected:
                    self.drops += 1
                    message = f"{self.label} exited after the EEG stream dropped (code {exit_code})."
                elif exit_code:
                    message = f"{self.label} exited with code {exit_code}."
                else:
                    message = f"{self.label} stopped unexpectedly (code 0)."
                self.last_error = message
                self.log(message)
                self._schedule_restart(now)
                self._write_status(now, force=True)
                return

            if connected:
                if not self._connected_seen:
                    self._connected_seen = True
                    self._connected_since = now
                    self.log(f"{self.label}: EEG stream connected.")
                self._lost_since = None
                self.last_error = ""
                self.state = "streaming"
                if (
                    self._connected_since is not None
                    and now - self._connected_since >= self.stable_connection_s
                    and (self._failures or self.attempt)
                ):
                    self._failures = 0
                    self.attempt = 0
                self._write_status(now)
                return

            if self._connected_seen:
                if self._lost_since is None:
                    self._lost_since = now
                    self.log(f"{self.label}: EEG stream lost; watching for recovery...")
                self.state = "reconnecting"
                detail = str(health.get("detail") or "").strip()
                self.last_error = detail or "EEG stream stopped (no recent samples)."
                if now - self._lost_since > self.stale_timeout_s:
                    self.log(f"{self.label}: no EEG data for {self.stale_timeout_s:.0f} s; restarting...")
                    self.drops += 1
                    self._stop_process()
                    self._schedule_restart(now)
                    self._write_status(now, force=True)
                    return
                self._write_status(now)
                return

            self.state = "connecting"
            if self._spawned_at is not None and now - self._spawned_at > self.connect_timeout_s:
                self.last_error = f"No EEG stream from {self.label} within {self.connect_timeout_s:.0f} s."
                self.log(self.last_error + " Restarting...")
                self._stop_process()
                self._schedule_restart(now)
                self._write_status(now, force=True)
                return
            self._write_status(now)
            return

        # No process: wait for scan/retry deadline, or scan and spawn.
        if now < self._next_action_at:
            self._write_status(now)
            return

        if self._scanner is not None and not self._scanner_unavailable:
            self.state = "waiting_for_headset"
            self.last_error = "Scanning for Muse headset..."
            self._write_status(now, force=True)
            items = self._scan(now)
            if items is None:
                self._scanner = None
            else:
                chosen = self._select_address(items)
                if chosen is None:
                    if not items:
                        message = "No Muse headset found. Turn it on and keep it near this computer."
                    else:
                        seen = ", ".join(addr for _name, addr in items)
                        message = f"Configured headset {self.address or '(none)'} not found; saw {seen}."
                    if message != self._last_wait_message:
                        self.log(f"{self.label}: {message}")
                        self._last_wait_message = message
                    self.state = "waiting_for_headset"
                    self.last_error = message
                    self._next_action_at = now + self.scan_retry_s
                    self._write_status(now, force=True)
                    return
                was_configured = bool(self.address)
                chosen_name = next(
                    (name for name, addr in items if addr.casefold() == chosen.casefold()),
                    "",
                )
                if was_configured and chosen.casefold() != self.address.casefold():
                    self.log(
                        f"{self.label}: using discovered Muse {chosen} "
                        f"(configured {self.address})."
                    )
                elif not was_configured:
                    label = f"{chosen_name} ({chosen})" if chosen_name else chosen
                    self.log(f"{self.label}: using discovered Muse {label}.")
                self.address = chosen
                if not was_configured and self.on_address_selected is not None:
                    try:
                        self.on_address_selected(chosen, chosen_name)
                    except Exception as exc:
                        self.log(f"{self.label}: could not save discovered Muse ({exc}).")
                self._last_wait_message = ""
                now = self.clock()

        self._spawn(now)
        self._write_status(now, force=True)

    def stop(self) -> None:
        _terminate(self.process, self.label)
        self.process = None
        self._reset_connection()
        self.state = "stopped"
        self.last_error = ""
        if self.reconnect_flag_path is not None:
            try:
                self.reconnect_flag_path.unlink(missing_ok=True)
            except OSError:
                pass
        self._write_status(self.clock(), force=True)


def _wait_for_dashboard(dashboard: subprocess.Popen, timeout_s: float = 60.0) -> Optional[Dict[str, Any]]:
    deadline = time.monotonic() + timeout_s
    last_note = 0.0
    while time.monotonic() < deadline:
        if dashboard.poll() is not None:
            print("The dashboard exited before it became ready.")
            return None
        status, state = _state()
        if status == 200 and state.get("ok"):
            print("Dashboard online at " + DASHBOARD_URL)
            return state
        if time.monotonic() - last_note > 5.0:
            print("Waiting for the dashboard...")
            last_note = time.monotonic()
        time.sleep(0.5)
    print("The dashboard did not respond within 60 seconds.")
    return None


def _wait_for_stream(
    dashboard: subprocess.Popen,
    stream_manager: StreamManager,
    timeout_s: float = 0.0,
) -> bool:
    """Wait until the Muse/OpenMuse LSL stream is advertising."""
    started = time.monotonic()
    last_note = 0.0
    while True:
        if dashboard.poll() is not None:
            return False
        probe = _probe_stream()
        stream_manager.ensure({
            "connected": bool(probe),
            "last_sample_age_s": 0.0 if probe else None,
            "detail": "Stream advertising" if probe else "Waiting for the Muse EEG stream",
        })
        if probe:
            name = probe.get("name") or "EEG"
            channels = probe.get("channels")
            suffix = f" ({channels} channels)" if channels else ""
            print(f"Muse stream detected: {name}{suffix}")
            return True
        now = time.monotonic()
        if now - last_note > 10.0:
            print("Waiting for Muse EEG... (turn the headset on and check the launcher)")
            last_note = now
        if timeout_s > 0 and now - started > timeout_s:
            print("No EEG stream detected in time; continuing without one.")
            return False
        time.sleep(1.0)


def _wait_for_connection(
    dashboard: subprocess.Popen,
    stream_manager: StreamManager,
    timeout_s: float = 0.0,
) -> bool:
    """Wait until the recording session actually receives EEG samples."""
    consecutive = 0
    started = time.monotonic()
    last_note = 0.0
    while True:
        if dashboard.poll() is not None:
            return False
        status, state = _state()
        if status == 200 and state.get("ok"):
            stream_state = state.get("stream") or {}
            if _session_active(state):
                health: Dict[str, Any] = {
                    "connected": _stream_connected(state),
                    "last_sample_age_s": stream_state.get("last_sample_age_s"),
                    "detail": stream_state.get("detail") or stream_state.get("status") or "",
                }
            else:
                probe = _probe_stream()
                health = {
                    "connected": bool(probe),
                    "last_sample_age_s": 0.0 if probe else None,
                    "detail": "Stream advertising" if probe else (stream_state.get("detail") or ""),
                }
            stream_manager.ensure(health)
        else:
            stream_manager.ensure({})
        if status == 200 and _stream_connected(state):
            consecutive += 1
            if consecutive >= 3:
                stream_state = state.get("stream") or {}
                name = stream_state.get("name") or "Muse"
                rate = stream_state.get("sample_rate")
                print(f"EEG connected: {name}" + (f" ({rate} Hz)" if rate else ""))
                return True
        else:
            consecutive = 0
            if time.monotonic() - last_note > 10.0:
                detail = "waiting for EEG samples"
                if status == 200:
                    stream_state = state.get("stream") or {}
                    detail = stream_state.get("detail") or stream_state.get("status") or detail
                else:
                    detail = str(state.get("error") or "dashboard not ready")
                print(f"Waiting for EEG connection... ({detail})")
                last_note = time.monotonic()
        if timeout_s > 0 and time.monotonic() - started > timeout_s:
            print("EEG did not connect in time; continuing without a stream.")
            return False
        time.sleep(1.0)


def _start_session(session_id: str) -> bool:
    status, state = _state()
    if status == 200 and _session_active(state):
        active_id = (state.get("session") or {}).get("id")
        print(f"A session is already recording: {active_id}")
        return True

    base = session_id.strip() or default_session_id()
    candidate = base
    for attempt in range(4):
        participant = candidate.split("_")[0] if "_" in candidate else ""
        status, body = http_json(
            f"{API_URL}/api/session/start",
            {
                "session_id": candidate,
                "display_name": candidate,
                "participant": participant,
            },
        )
        if status == 200:
            print(f"Recording session: {candidate}")
            return True
        if status == 409:
            candidate = f"{base}_{attempt + 2}"
            print(f"Session '{base}' already exists; trying '{candidate}'...")
            continue
        print(f"Could not start the session: {body.get('error') or status}")
        return False
    print("Could not find a free session id; start a session in the dashboard.")
    return False


def _open_dashboard_window() -> None:
    """Open/focus the live dashboard once the headset stream connects."""
    if os.environ.get("NEURODRIVE_NO_BROWSER", "").strip().lower() in {"1", "true", "yes"}:
        return
    try:
        import webbrowser

        webbrowser.open(DASHBOARD_URL)
        print(f"Opened live dashboard: {DASHBOARD_URL}")
    except Exception as exc:
        print(f"Could not open the dashboard browser automatically: {exc}")


def _offer_review(session_id: str) -> None:
    print()
    print("Review the saved session:")
    print("  START_REVIEW.bat  (or START_NEURODRIVE.bat -> 4) Review recorded sessions)")
    if os.environ.get("NEURODRIVE_NO_BROWSER", "").strip().lower() in {"1", "true", "yes"}:
        return
    status, body = http_json("http://127.0.0.1:8000/api/health", timeout=1.0)
    if status == 200 and (body.get("ok") or {}):
        try:
            import webbrowser
            from urllib.parse import quote

            url = f"http://127.0.0.1:8000/session/{quote(session_id)}"
            webbrowser.open(url)
            print(f"Review dashboard is running; opened {url}")
        except Exception:
            pass


def _print_flow() -> None:
    print()
    print("-" * 64)
    print("HUD is live. You can now launch City Car Driving 2.0.")
    print("Use BORDERLESS WINDOWED mode, otherwise the overlay is hidden.")
    print()
    print("  Ctrl+Alt+1  participant HUD      Ctrl+Alt+2  researcher HUD")
    print("  Ctrl+Alt+3  hide HUD             Ctrl+Alt+M  custom marker")
    print("  Ctrl+Alt+C  start/end CALM       Ctrl+Alt+X  start/end STRESS")
    print("  Ctrl+Alt+B  start/end BASELINE   Ctrl+Alt+S  start/end segment")
    print()
    print("The semi-autonomous protocol runs automatically after EEG connection.")
    print("At the manual simulator setup pauses, click Start Scenario 1 / 2 in the dashboard.")
    print("Ending at COMPLETED saves the session automatically; use Stop NeuroDrive to close.")
    print()
    print('When finished, click "Stop NeuroDrive" in the dashboard.')
    print("That saves the session and closes the HUD, bridge and EEG stream.")
    print("The game keeps running; close it yourself when ready.")
    print("-" * 64)
    print()


# ----------------------------------------------------------------------
# Main runner
# ----------------------------------------------------------------------
def run(
    stream_cmd: Optional[List[str]],
    stream_label: str = "EEG stream",
    eeg_timeout_s: Optional[float] = None,
    stream_manager: Optional[Any] = None,
) -> int:
    try:
        sys.stdout.reconfigure(line_buffering=True)
    except Exception:
        pass

    install_kill_on_close_job()

    session_id = os.environ.get("NEURODRIVE_SESSION_ID", "").strip() or default_session_id()

    print("=" * 64)
    print("NEURODRIVE - live session + in-game HUD")
    print("=" * 64)
    print(f"Session ID : {session_id}")
    print(f"Dashboard  : {DASHBOARD_URL}")
    print("City Car Driving 2.0 is started manually; it is never closed by NeuroDrive.")
    print()

    environment = os.environ.copy()
    environment["NEURODRIVE_SKIP_MUSE_CHECK"] = "1"
    environment["PYTHONUTF8"] = "1"
    environment["NEURODRIVE_DEFER_BROWSER"] = "1"

    dashboard = subprocess.Popen(
        [sys.executable, str(ROOT / "app.py")],
        cwd=ROOT,
        env=environment,
    )

    stream = stream_manager if stream_manager is not None else StreamManager(stream_cmd, stream_label)
    hud: Optional[subprocess.Popen] = None
    bridge: Optional[subprocess.Popen] = None
    hud_reported = False
    bridge_reported = False
    exit_code = 0

    try:
        state = _wait_for_dashboard(dashboard)
        if state is None:
            return 1

        timeout = eeg_timeout_s
        if timeout is None:
            raw = os.environ.get("NEURODRIVE_EEG_TIMEOUT", "").strip()
            try:
                timeout = float(raw) if raw else 0.0
            except ValueError:
                timeout = 0.0
        _wait_for_stream(dashboard, stream, timeout)
        _start_session(session_id)
        _open_dashboard_window()
        _wait_for_connection(dashboard, stream, timeout)

        if _available("PySide6"):
            hud = _start(
                [sys.executable, str(ROOT / "tools" / "hud_overlay.py")],
                "HUD overlay",
            )
        else:
            print(
                "HUD skipped: PySide6 is missing. Run "
                "`.venv\\Scripts\\python.exe -m pip install -r requirements-overlay.txt`."
            )

        if _available("pygame"):
            bridge = _start(
                [sys.executable, str(ROOT / "tools" / "game_event_bridge.py")],
                "Game event bridge",
            )
        else:
            print("Bridge skipped: pygame is missing (see requirements-overlay.txt).")

        _print_flow()

        last_probe = False
        next_probe_at = 0.0
        while dashboard.poll() is None:
            status, state = _state()
            now = time.monotonic()
            health: Dict[str, Any] = {}
            if status == 200 and state.get("ok"):
                stream_state = state.get("stream") or {}
                if _session_active(state):
                    health = {
                        "connected": _stream_connected(state),
                        "last_sample_age_s": stream_state.get("last_sample_age_s"),
                        "detail": stream_state.get("detail") or stream_state.get("status") or "",
                    }
                else:
                    if now >= next_probe_at:
                        last_probe = _probe_stream() is not None
                        next_probe_at = now + 1.0
                    health = {
                        "connected": bool(last_probe),
                        "last_sample_age_s": 0.0 if last_probe else None,
                        "detail": "Stream advertising" if last_probe else (stream_state.get("detail") or ""),
                    }
            stream.ensure(health)
            if hud is not None and hud.poll() is not None and not hud_reported:
                print("The HUD overlay has closed. The dashboard keeps recording.")
                hud_reported = True
            if bridge is not None and bridge.poll() is not None and not bridge_reported:
                print("The game event bridge has stopped (no wheel connected?).")
                bridge_reported = True
            time.sleep(0.5)

        exit_code = int(dashboard.returncode or 0)
        print("Dashboard stopped. Closing HUD, bridge, and EEG stream...")
        _offer_review(session_id)
    except KeyboardInterrupt:
        print("\nStopping NeuroDrive...")
    finally:
        _terminate(hud, "HUD overlay")
        _terminate(bridge, "game event bridge")
        stream.stop()
        _terminate(dashboard, "dashboard")

    return exit_code


if __name__ == "__main__":
    raise SystemExit(run(stream_cmd=None))
