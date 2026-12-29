"""Continuous live EEG session management for the NeuroDrive dashboard.

The dashboard owns the live session: it discovers the Muse/OpenMuse LSL stream,
records raw EEG, computes the same qEEG features used offline, accepts manual
start/end segment markers, and survives stream disconnects.

The module is deliberately independent of Flask. The web layer passes a
Socket.IO object and a shutdown callback, which keeps the session engine
testable and usable from other frontends.
"""

from __future__ import annotations

import csv
import io
import json
import math
import os
import re
import threading
import time
import zipfile
from collections import deque
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Callable, Deque, Dict, List, Optional, Sequence, Tuple

import numpy as np

from neurodrive.artifacts import ArtifactConfig, epoch_quality
from neurodrive.audio import StageAudioPlayer
from neurodrive.features import CHANNELS, FeatureConfig, apply_filters, extract_epoch_features
from neurodrive.protocol import ProtocolError, ProtocolStateMachine, load_protocol_config
from neurodrive.questionnaires import validate_timepoint_submission
from neurodrive.signal_gate import SignalGate
from neurodrive.signal_health import analyze_signal_diagnostics
from neurodrive.signal_profile import (
    ATHENA_LEGACY_PROFILE,
    PROFILE_ENV,
    allows_three_of_four,
    is_athena_stream_name,
    normalize_profile,
    profile_from_env,
)
from neurodrive.tts import SpeechQueue
from utils.anxiety_calculator import anxiety_label, calculate_anxiety_estimate

try:  # pragma: no cover - optional dependency
    import pylsl
except Exception:  # pragma: no cover
    pylsl = None


PROJECT_ROOT = Path(__file__).resolve().parents[1]
SCHEMA_VERSION = 1
DEFAULT_SAMPLE_RATE = 256.0
WINDOW_SECONDS = 2.0
FEATURE_INTERVAL_SECONDS = 0.25
STALE_SECONDS = 5.0
DISCOVERY_TIMEOUT_SECONDS = 0.5
STATE_EMIT_INTERVAL_SECONDS = 0.5
METADATA_INTERVAL_SECONDS = 5.0
SEGMENT_CONDITIONS = ("CALM", "STRESS", "BASELINE", "PRACTICE", "CUSTOM")
EEG_BATCH_INTERVAL_SECONDS = 0.12
EEG_RECENT_SECONDS = 10.0
EEG_CHANNEL_LABELS = ["AF7", "AF8", "TP9", "TP10"]


class SessionError(RuntimeError):
    """Raised when a dashboard session request is invalid."""


def _now_iso() -> str:
    return datetime.now().isoformat(timespec="milliseconds")


def _slugify(value: str, fallback: str = "session") -> str:
    text = str(value or "").strip()
    safe = re.sub(r"[^A-Za-z0-9_-]+", "_", text).strip("_")
    if not safe:
        safe = fallback
    return safe[:64]


def _normalise_label(label: str) -> str:
    text = str(label or "").strip().upper()
    text = text.replace("EEG_", "").replace("EEG", "")
    text = text.replace("-", "_").replace(" ", "_").strip("_")
    return text


def _finite(value: Any, default: float = 0.0) -> float:
    try:
        result = float(value)
    except (TypeError, ValueError):
        return default
    return result if math.isfinite(result) else default


def _float_text(value: Any, digits: int = 6) -> str:
    return f"{_finite(value):.{digits}f}"


@dataclass(frozen=True)
class SessionPaths:
    raw: Path
    features: Path
    markers: Path
    metadata: Path

    @classmethod
    def build(cls, raw_dir: Path, session_id: str) -> "SessionPaths":
        return cls(
            raw=raw_dir / f"{session_id}_eeg_raw.csv",
            features=raw_dir / f"{session_id}_features.csv",
            markers=raw_dir / f"{session_id}_markers.csv",
            metadata=raw_dir / f"{session_id}_session.json",
        )

    def names(self) -> Dict[str, str]:
        return {
            "raw": self.raw.name,
            "features": self.features.name,
            "markers": self.markers.name,
            "metadata": self.metadata.name,
        }


class _SessionFiles:
    """Incremental CSV writers with a small, bounded flush cost."""

    RAW_HEADER = [
        "sample_index",
        "lsl_time_s",
        "host_time_iso",
        "af7",
        "af8",
        "tp9",
        "tp10",
        "segment_label",
        "stage_index",
    ]
    FEATURE_HEADER = [
        "sequence",
        "timestamp_lsl_s",
        "timestamp_iso",
        "delta",
        "theta",
        "alpha",
        "beta",
        "gamma",
        "theta_beta_ratio",
        "alpha_sum_ratio",
        "high_freq_ratio",
        "anxiety",
        "anxiety_label",
        "anxiety_method",
        "anxiety_raw",
        "anxiety_reliable",
        "clean_channel_count",
        "signal_quality",
        "bad_channels",
        "artifact_flag",
        "valid_channel_count",
        "bad_reasons",
        "heart_rate",
        "heart_rate_available",
        "stream_name",
        "sample_rate",
        "channel_quality",
    ]
    MARKER_HEADER = [
        "event_index",
        "marker",
        "label",
        "lsl_time_s",
        "host_time_iso",
        "source",
        "session_id",
    ]

    def __init__(self, paths: SessionPaths, session_id: str):
        self.paths = paths
        self.session_id = session_id
        self._lock = threading.RLock()
        self._raw_handle = None
        self._feature_handle = None
        self._marker_handle = None
        self._raw_writer = None
        self._feature_writer = None
        self._marker_writer = None
        self._closed = False

    def open(self) -> None:
        with self._lock:
            if self._raw_handle is not None:
                return
            self.paths.raw.parent.mkdir(parents=True, exist_ok=True)
            self._raw_handle = self.paths.raw.open("w", newline="", encoding="utf-8")
            self._feature_handle = self.paths.features.open("w", newline="", encoding="utf-8")
            self._marker_handle = self.paths.markers.open("w", newline="", encoding="utf-8")
            self._raw_writer = csv.writer(self._raw_handle)
            self._feature_writer = csv.writer(self._feature_handle)
            self._marker_writer = csv.writer(self._marker_handle)
            self._raw_writer.writerow(self.RAW_HEADER)
            self._feature_writer.writerow(self.FEATURE_HEADER)
            self._marker_writer.writerow(self.MARKER_HEADER)
            self.flush()

    def write_raw(
        self,
        sample_index: int,
        lsl_time: float,
        host_time_iso: str,
        values: Sequence[float],
        segment_label: str = "",
        stage_index: Any = "",
    ) -> None:
        with self._lock:
            if self._closed or self._raw_writer is None:
                return
            self._raw_writer.writerow(
                [sample_index, f"{lsl_time:.6f}", host_time_iso]
                + [_float_text(value) for value in values]
                + [str(segment_label or ""), "" if stage_index is None else str(stage_index)]
            )

    def write_feature(self, payload: Dict[str, Any]) -> None:
        with self._lock:
            if self._closed or self._feature_writer is None:
                return
            channel_quality = payload.get("channel_quality") or {}
            self._feature_writer.writerow(
                [
                    payload.get("sequence", 0),
                    f"{_finite(payload.get('timestamp_lsl_s')):.6f}",
                    payload.get("timestamp_iso", ""),
                    _float_text(payload.get("delta")),
                    _float_text(payload.get("theta")),
                    _float_text(payload.get("alpha")),
                    _float_text(payload.get("beta")),
                    _float_text(payload.get("gamma")),
                    _float_text(payload.get("theta_beta_ratio")),
                    _float_text(payload.get("alpha_sum_ratio")),
                    _float_text(payload.get("high_freq_ratio")),
                    _float_text(payload.get("anxiety")),
                    payload.get("anxiety_label", ""),
                    payload.get("anxiety_method", ""),
                    _float_text(payload.get("anxiety_raw")),
                    int(bool(payload.get("anxiety_reliable", True))),
                    int(_finite(payload.get("clean_channel_count"), 0)),
                    _float_text(payload.get("signal_quality")),
                    payload.get("bad_channels", ""),
                    int(payload.get("artifact_flag", 0)),
                    int(_finite(payload.get("valid_channel_count"), 0)),
                    payload.get("bad_reasons", ""),
                    _float_text(payload.get("heart_rate")),
                    int(bool(payload.get("heart_rate_available", False))),
                    payload.get("stream_name", ""),
                    _float_text(payload.get("sample_rate")),
                    ";".join(f"{key}:{_finite(value):.0f}" for key, value in channel_quality.items()),
                ]
            )

    def write_marker(
        self,
        event_index: int,
        marker: str,
        label: str,
        lsl_time: float,
        host_time_iso: str,
        source: str,
        session_id: str,
    ) -> None:
        with self._lock:
            if self._closed or self._marker_writer is None:
                return
            self._marker_writer.writerow(
                [event_index, marker, label, f"{lsl_time:.6f}", host_time_iso, source, session_id]
            )

    def flush(self) -> None:
        with self._lock:
            for handle in (self._raw_handle, self._feature_handle, self._marker_handle):
                if handle is not None and not handle.closed:
                    try:
                        handle.flush()
                    except Exception:
                        pass

    def close(self) -> None:
        with self._lock:
            if self._closed:
                return
            self._closed = True
            for handle in (self._raw_handle, self._feature_handle, self._marker_handle):
                if handle is not None and not handle.closed:
                    try:
                        handle.flush()
                    except Exception:
                        pass
                    try:
                        handle.close()
                    except Exception:
                        pass
            self._raw_handle = None
            self._feature_handle = None
            self._marker_handle = None
            self._raw_writer = None
            self._feature_writer = None
            self._marker_writer = None


class LiveSessionManager:
    """Own one continuous dashboard recording session at a time."""

    def __init__(
        self,
        data_dir: Path,
        socketio: Any = None,
        feature_config: FeatureConfig | None = None,
        artifact_config: ArtifactConfig | None = None,
        protocol_config: Optional[Dict[str, Any]] = None,
        speech_queue: Optional[SpeechQueue] = None,
        protocol_clock: Optional[Callable[[], float]] = None,
        audio_player: Optional[Any] = None,
        signal_profile: Optional[str] = None,
    ):
        self._data_dir = Path(data_dir)
        self._raw_dir = self._data_dir / "raw"
        self._raw_dir.mkdir(parents=True, exist_ok=True)
        self._socketio = socketio
        self._feature_config = feature_config or FeatureConfig()
        self._artifact_config = artifact_config or ArtifactConfig()

        self._lock = threading.RLock()
        self._stop_event = threading.Event()
        self._thread: Optional[threading.Thread] = None
        self._protocol_thread: Optional[threading.Thread] = None
        self._protocol_config = protocol_config if protocol_config is not None else load_protocol_config()
        self._protocol = ProtocolStateMachine(
            self._protocol_config,
            clock=protocol_clock,
            on_transition=self._on_protocol_transition,
            on_announce=self._on_protocol_announce,
            on_complete=self._on_protocol_complete,
        )
        tts_cfg = self._protocol_config.get("tts") or {}
        self._tts = speech_queue if speech_queue is not None else SpeechQueue(
            enabled=bool(tts_cfg.get("enabled", True)),
            rate=int(tts_cfg.get("rate", 0) or 0),
            volume=int(tts_cfg.get("volume", 100) or 100),
            voice=str(tts_cfg.get("voice") or ""),
        )
        audio_cfg = self._protocol_config.get("audio") or {}
        try:
            tts_volume = max(0.0, min(1.0, float(tts_cfg.get("volume", 100)) / 100.0))
        except (TypeError, ValueError):
            tts_volume = 1.0
        self._stage_audio = audio_player if audio_player is not None else StageAudioPlayer(
            enabled=bool(audio_cfg.get("enabled", True)),
            volume=float(audio_cfg.get("volume", 0.85) or 0.85),
            cue_enabled=bool(tts_cfg.get("enabled", True)),
            cue_volume=tts_volume,
            log=print,
        )
        self._protocol_transition_log: List[Dict[str, Any]] = []
        self._protocol_wake = threading.Event()
        self._protocol_spans: List[Dict[str, Any]] = []
        self._current_protocol_span: Optional[Dict[str, Any]] = None
        self._boundary_lsl_cache: Dict[float, float] = {}
        self._boundary_host_cache: Dict[float, str] = {}
        self._signal_profile_explicit = signal_profile is not None or PROFILE_ENV in os.environ
        self._signal_profile = normalize_profile(
            signal_profile if signal_profile is not None else profile_from_env()
        )
        self._signal_gate = self._make_signal_gate()
        self._signal_gate_pending = False
        self._last_gate_key = ""
        self._anxiety_history: Deque[float] = deque(maxlen=5)
        self._eeg_recent: Deque[Tuple[float, List[Optional[float]]]] = deque(maxlen=4096)
        self._eeg_pending: List[List[Any]] = []
        self._last_eeg_batch_emit = 0.0
        self._active = False
        self._started_monotonic: Optional[float] = None

        self._session_id = ""
        self._display_name = ""
        self._participant = ""
        self._condition = ""
        self._notes = ""
        self._started_at = ""
        self._ended_at = ""
        self._paths: Optional[SessionPaths] = None
        self._files: Optional[_SessionFiles] = None
        self._last_paths: Optional[SessionPaths] = None

        self._stream_status = "idle"
        self._stream_detail = "No session active."
        self._stream_name = ""
        self._stream_type = ""
        self._sample_rate = DEFAULT_SAMPLE_RATE
        self._stream_connected = False
        self._last_sample_monotonic: Optional[float] = None
        self._last_sample_lsl: Optional[float] = None
        self._last_sample_iso = ""

        self._buffer: List[Deque[float]] = []
        self._channel_indices: List[int] = []
        self._channel_labels: List[str] = []

        self._raw_count = 0
        self._feature_count = 0
        self._marker_count = 0
        self._gap_count = 0
        self._dropped_samples = 0
        self._gap_open = False

        self._latest_payload: Optional[Dict[str, Any]] = None
        self._recent_markers: Deque[Dict[str, Any]] = deque(maxlen=100)
        self._segments: List[Dict[str, Any]] = []
        self._segment: Optional[Dict[str, Any]] = None

        self._marker_outlet = None
        self._marker_source_id = f"neurodrive-dashboard-{os.getpid()}"
        self._marker_error = ""

        self._last_state_emit = 0.0
        self._last_metadata_write = 0.0
        self._last_feature_monotonic = 0.0
        self._shutdown_callback: Optional[Callable[[], None]] = None

    def _make_signal_gate(self) -> SignalGate:
        if self._signal_profile == ATHENA_LEGACY_PROFILE:
            return SignalGate(
                enabled=False,
                required_good_seconds=0.0,
                max_wait_seconds=0.0,
                min_valid_fraction=1.0,
                channel_count=len(CHANNELS),
            )
        signal_cfg = self._protocol_config.get("signal_check") or {}
        return SignalGate(
            enabled=bool(signal_cfg.get("enabled", True)),
            required_good_seconds=signal_cfg.get("required_good_seconds", 5.0),
            max_wait_seconds=signal_cfg.get("max_wait_seconds", 30.0),
            min_valid_fraction=signal_cfg.get("min_valid_fraction", 1.0),
            channel_count=len(CHANNELS),
        )

    def _set_signal_profile_locked(self, profile: str) -> None:
        normalized = normalize_profile(profile)
        if normalized == self._signal_profile:
            return
        self._signal_profile = normalized
        self._signal_gate = self._make_signal_gate()
        self._signal_gate_pending = False

    # ------------------------------------------------------------------
    # Public configuration and lifecycle
    # ------------------------------------------------------------------
    def set_socketio(self, socketio: Any) -> None:
        self._socketio = socketio

    def set_shutdown_callback(self, callback: Callable[[], None]) -> None:
        self._shutdown_callback = callback

    # ------------------------------------------------------------------
    # Protocol state machine integration
    # ------------------------------------------------------------------
    def protocol_state(self) -> Dict[str, Any]:
        return self._protocol.snapshot()

    def protocol_config(self) -> Dict[str, Any]:
        return self._protocol.config_snapshot()

    def _require_active_protocol_session(self) -> None:
        with self._lock:
            if not self._active:
                raise ProtocolError("No active recording session.")

    def start_protocol_scenario(self, gate: Optional[Any] = None) -> Dict[str, Any]:
        self._require_active_protocol_session()
        self._protocol.start_scenario(gate)
        self._protocol_wake.set()
        self._emit_state(force=True)
        return self.get_state()

    def pause_protocol(self) -> Dict[str, Any]:
        self._require_active_protocol_session()
        self._protocol.pause()
        self._protocol_wake.set()
        self._emit_state(force=True)
        return self.get_state()

    def resume_protocol(self) -> Dict[str, Any]:
        self._require_active_protocol_session()
        self._protocol.resume()
        self._protocol_wake.set()
        self._emit_state(force=True)
        return self.get_state()

    def next_protocol_stage(self) -> Dict[str, Any]:
        self._require_active_protocol_session()
        self._protocol.next_stage()
        self._protocol_wake.set()
        self._emit_state(force=True)
        return self.get_state()

    def exit_protocol(self) -> Dict[str, Any]:
        self._require_active_protocol_session()
        self._protocol.exit(reason="exit")
        self._protocol_wake.set()
        self.end_session()
        return self.get_state()

    def override_signal_check(self) -> Dict[str, Any]:
        """Start the protocol even if the preflight signal gate has not passed."""
        with self._lock:
            if not self._active:
                raise SessionError("No active recording session.")
            if self._protocol.snapshot().get("state") != "waiting_for_stream":
                raise ProtocolError("Signal check is only available before the protocol starts.")
            if not self._stream_connected:
                raise ProtocolError("EEG stream is not connected yet.")
            snapshot = self._signal_gate.override(time.monotonic())
            self._signal_gate_pending = False
            bad = list(snapshot.get("bad_channels") or [])
            self._add_marker_locked(
                "SIGNAL_CHECK_OVERRIDE",
                label=",".join(bad) if bad else "manual override",
            )
            self._write_metadata_locked()
        self._protocol.stream_connected()
        self._protocol_wake.set()
        self._emit_state(force=True)
        return self.get_state()

    def recent_eeg(
        self,
        seconds: float = EEG_RECENT_SECONDS,
        filtered: bool = False,
    ) -> Dict[str, Any]:
        with self._lock:
            sample_rate = float(self._sample_rate)
            items = list(self._eeg_recent)
        if items:
            last_timestamp = items[-1][0]
            cutoff = last_timestamp - max(0.1, float(seconds))
            items = [item for item in items if item[0] >= cutoff]
        samples = [
            [round(timestamp, 6), *values]
            for timestamp, values in items
        ]
        filtered_applied = False
        if filtered and samples and sample_rate > 0:
            try:
                timestamps = [row[0] for row in samples]
                matrix = np.asarray(
                    [
                        [np.nan if value is None else float(value) for value in row[1:5]]
                        for row in samples
                    ],
                    dtype=float,
                ).T
                if matrix.shape[1] >= 32 and np.all(np.isfinite(matrix)):
                    display = apply_filters(matrix, sample_rate, self._feature_config)
                    samples = [
                        [timestamps[index], *[round(float(value), 4) for value in display[:, index]]]
                        for index in range(len(timestamps))
                    ]
                    filtered_applied = True
            except Exception:
                filtered_applied = False
        return {
            "sample_rate": sample_rate,
            "channels": list(EEG_CHANNEL_LABELS),
            "filtered": filtered_applied,
            "samples": samples,
        }

    def _record_questionnaire_gate_locked(self) -> None:
        snapshot = self._protocol.snapshot()
        gate = snapshot.get("questionnaire_gate")
        if snapshot.get("state") != "questionnaire_gate" or not isinstance(gate, dict):
            self._last_gate_key = ""
            return
        key = f"{gate.get('timepoint', '')}|{gate.get('opened_at_monotonic', '')}"
        if key == self._last_gate_key:
            return
        self._last_gate_key = key
        timepoint = str(gate.get("timepoint") or "").strip().upper()
        if timepoint:
            self._add_marker_locked(
                f"QUESTIONNAIRE_{timepoint}_GATE",
                label=f"next_stage={gate.get('next_stage_id', '')}",
            )
            self._write_metadata_locked()

    def _protocol_loop(self) -> None:
        while True:
            if not self._active or self._stop_event.is_set():
                break
            try:
                self._protocol.tick()
            except Exception:
                pass
            with self._lock:
                if self._active:
                    self._record_questionnaire_gate_locked()
            self._emit_state()
            deadline = self._protocol.next_deadline()
            wait_s = 0.25
            if deadline is not None:
                wait_s = max(0.002, min(0.25, float(deadline) - self._protocol.now()))
            else:
                wait_s = 0.1
            self._protocol_wake.wait(timeout=wait_s)
            self._protocol_wake.clear()
            if self._stop_event.is_set():
                break

    def save_questionnaire(
        self,
        timepoint: str,
        answers: Optional[Dict[str, Any]] = None,
        skip_reason: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Save the currently due questionnaire or log an explicit skip."""
        timepoint_key = str(timepoint or "").strip().lower()
        skip_text = str(skip_reason or "").strip()
        skipped = bool(skip_reason is not None)
        if skipped and not skip_text:
            raise ProtocolError("A skip reason is required when skipping a questionnaire.")
        with self._lock:
            if not self._active:
                raise SessionError("No active recording session.")
            snapshot = self._protocol.snapshot()
            gate = snapshot.get("questionnaire_gate")
            if snapshot.get("state") != "questionnaire_gate" or not isinstance(gate, dict):
                raise ProtocolError("No questionnaire is due right now.")
            self._record_questionnaire_gate_locked()
            expected = str(gate.get("timepoint") or "").strip().lower()
            if timepoint_key != expected:
                raise ProtocolError(f"Questionnaire due is {expected}, got {timepoint_key or '(blank)'}.")
            cleaned: Dict[str, Any] = {}
            if not skipped:
                cleaned, errors = validate_timepoint_submission(expected, answers)
                if errors:
                    raise ProtocolError("Questionnaire incomplete: " + "; ".join(errors))
            now_iso = _now_iso()
            saved = self._save_questionnaire_to_labels_locked(
                expected,
                cleaned if not skipped else {},
                skipped=skipped,
                skip_reason=skip_text,
                gate=gate,
                now_iso=now_iso,
            )
            marker = f"QUESTIONNAIRE_{expected.upper()}_{'SKIPPED' if skipped else 'SAVED'}"
            label = f"reason={skip_text}" if skipped else "complete"
            self._add_marker_locked(marker, label=label)
            self._write_metadata_locked()
            if not saved:
                raise SessionError("Could not save questionnaire labels file.")
        self._protocol.continue_after_questionnaire(now=self._protocol.now())
        self._protocol_wake.set()
        self._emit_state(force=True)
        return self.get_state()

    def _protocol_event_timing(self, event: Dict[str, Any]) -> Tuple[float, str]:
        """Convert an exact monotonic event boundary to LSL/host timestamps."""
        try:
            boundary_mono = float(event.get("at_monotonic"))
        except (TypeError, ValueError):
            boundary_mono = self._protocol.now()
        key = round(boundary_mono, 6)
        cached_lsl = self._boundary_lsl_cache.get(key)
        if cached_lsl is not None:
            return cached_lsl, self._boundary_host_cache.get(key, _now_iso())
        lateness = max(0.0, self._protocol.now() - boundary_mono)
        boundary_lsl = self._local_clock() - lateness
        boundary_host = (
            datetime.now() - timedelta(seconds=lateness)
        ).isoformat(timespec="milliseconds")
        self._boundary_lsl_cache[key] = boundary_lsl
        self._boundary_host_cache[key] = boundary_host
        if len(self._boundary_lsl_cache) > 400:
            for old_key in list(self._boundary_lsl_cache)[:-200]:
                self._boundary_lsl_cache.pop(old_key, None)
                self._boundary_host_cache.pop(old_key, None)
        return boundary_lsl, boundary_host

    def _on_protocol_transition(self, event: Dict[str, Any]) -> None:
        boundary_lsl, boundary_host = self._protocol_event_timing(event)
        with self._lock:
            if not self._active:
                return
            stage_id = str(event.get("stage_id") or "").strip().upper()
            event_type = str(event.get("event") or "")
            is_start = event_type == "start"
            if event_type == "pause":
                marker_name = f"PROTOCOL_{stage_id}_PAUSE"
            elif event_type == "resume":
                marker_name = f"PROTOCOL_{stage_id}_RESUME"
            else:
                marker_name = f"PROTOCOL_{stage_id}_{'START' if is_start else 'END'}"
            label_parts = [
                f"index={event.get('stage_index')}",
                f"segment_label={event.get('segment_label')}",
            ]
            if event.get("reason"):
                label_parts.append(str(event.get("reason")))
            marker_label = "; ".join(label_parts)
            lsl_time = self._add_marker_locked(
                marker_name,
                label=marker_label,
                lsl_time=boundary_lsl,
                host_time_iso=boundary_host,
            )
            extra_markers: List[str] = []

            if is_start:
                if self._current_protocol_span is not None and self._current_protocol_span.get("end_lsl") is None:
                    self._current_protocol_span["end_lsl"] = float(lsl_time)
                span = {
                    "start_lsl": float(lsl_time),
                    "end_lsl": None,
                    "stage_id": stage_id,
                    "stage_index": event.get("stage_index"),
                    "segment_label": str(event.get("segment_label") or ""),
                    "kind": str(event.get("kind") or ""),
                }
                self._protocol_spans.append(span)
                self._current_protocol_span = span
                if len(self._protocol_spans) > 500:
                    del self._protocol_spans[: len(self._protocol_spans) - 500]
            elif event_type == "end":
                span = self._current_protocol_span
                if span is not None and span.get("stage_id") == stage_id:
                    span["end_lsl"] = max(float(lsl_time), float(span.get("start_lsl", lsl_time)))
                    self._current_protocol_span = None

            study_marker = ""
            if stage_id == "DRIVING_HIGH_TRAFFIC_RAIN":
                study_marker = "STRESS"
            elif stage_id == "DRIVING_LOW_TRAFFIC_CLEAR":
                study_marker = "CALM"
            if study_marker and event_type in ("start", "end"):
                extra_name = f"{study_marker}_{'START' if is_start else 'END'}"
                self._add_marker_locked(
                    extra_name,
                    label=f"protocol:{stage_id}",
                    lsl_time=boundary_lsl,
                    host_time_iso=boundary_host,
                )
                extra_markers.append(extra_name)
            if event_type == "end" and event.get("reason") == "exit":
                self._add_marker_locked(
                    "PROTOCOL_EXIT",
                    label=marker_label,
                    lsl_time=boundary_lsl,
                    host_time_iso=boundary_host,
                )
                extra_markers.append("PROTOCOL_EXIT")

            record = dict(event)
            record["marker"] = marker_name
            record["lsl_time_s"] = float(lsl_time)
            record["extra_markers"] = extra_markers
            record["host_time_iso"] = boundary_host
            self._protocol_transition_log.append(record)
            self._write_metadata_locked()
        self._emit_state(force=True)
        # Audio loading/playback must not hold the live-session lock.
        self._apply_protocol_audio(event)

    def _label_for_sample_locked(self, timestamp: float) -> Tuple[str, Optional[int]]:
        """Resolve the protocol stage active at the sample's own LSL timestamp."""
        try:
            ts = float(timestamp)
        except (TypeError, ValueError):
            ts = None
        if ts is not None:
            for span in reversed(self._protocol_spans):
                start = float(span.get("start_lsl", 0.0))
                end = span.get("end_lsl")
                if ts >= start and (end is None or ts < float(end)):
                    return str(span.get("segment_label") or ""), span.get("stage_index")
        snapshot = self._protocol.snapshot()
        if snapshot.get("state") in ("idle", "aborted", "exited"):
            return "", None
        return str(snapshot.get("segment_label") or ""), snapshot.get("stage_index")

    def _stage_audio_path(self, stage: Optional[Dict[str, Any]]) -> Optional[Path]:
        if not stage:
            return None
        media = stage.get("media") or {}
        audio_url = str(media.get("audio") or "").strip()
        if audio_url:
            relative = audio_url.lstrip("/")
            if relative.startswith("static/"):
                return PROJECT_ROOT / relative
        return PROJECT_ROOT / "static" / "protocol" / "audio" / f"{str(stage.get('id') or '').lower()}.ogg"

    def _static_asset_path(self, url: str) -> Optional[Path]:
        text = str(url or "").strip()
        if not text:
            return None
        relative = text.lstrip("/")
        if relative.startswith("static/"):
            return PROJECT_ROOT / relative
        return None

    def _protocol_tts_audio_path(self, stage: Optional[Dict[str, Any]]) -> Optional[Path]:
        if not stage:
            return None
        return self._static_asset_path(str(stage.get("tts_audio") or ""))

    def _protocol_cue_paths(self) -> List[Path]:
        paths: List[Path] = []
        seen: set[str] = set()
        for stage in self._protocol.stages:
            path = self._protocol_tts_audio_path(stage)
            if path is None:
                continue
            key = str(path)
            if key in seen:
                continue
            seen.add(key)
            paths.append(path)
        return paths

    def _prepare_protocol_audio(self) -> None:
        """Warm the mixer and preload cue WAVs outside the live-session lock."""
        try:
            stop = getattr(self._stage_audio, "stop", None)
            if callable(stop):
                stop()
            prepare = getattr(self._stage_audio, "prepare", None)
            if callable(prepare):
                prepare(self._protocol_cue_paths())
        except Exception:
            pass

    def _clear_speech(self) -> None:
        clear = getattr(self._tts, "clear", None)
        if callable(clear):
            try:
                clear()
            except Exception:
                pass

    def _apply_protocol_audio(self, event: Dict[str, Any]) -> None:
        event_type = str(event.get("event") or "")
        stage_id = str(event.get("stage_id") or "")
        kind = str(event.get("kind") or "")
        stage = self._protocol.stage_by_id.get(stage_id)
        if event_type == "start":
            self._clear_speech()
            if kind == "emotion" and stage is not None:
                stop_cue = getattr(self._stage_audio, "stop_cue", None)
                if callable(stop_cue):
                    stop_cue()
                path = self._stage_audio_path(stage)
                if path is not None:
                    self._stage_audio.play(stage_id.lower(), str(path))
            else:
                self._stage_audio.stop()
        elif event_type == "end":
            self._clear_speech()
            self._stage_audio.stop()
        elif event_type == "pause":
            self._clear_speech()
            self._stage_audio.pause()
            stop_cue = getattr(self._stage_audio, "stop_cue", None)
            if callable(stop_cue):
                stop_cue()
        elif event_type == "resume" and kind == "emotion":
            self._stage_audio.resume()

    def _on_protocol_announce(self, stage: Dict[str, Any]) -> None:
        if not self._active:
            return
        text = str(stage.get("tts") or "").strip()
        cue_path = self._protocol_tts_audio_path(stage)
        cue_id = str(stage.get("id") or "").lower()
        played = False
        if cue_path is not None:
            play_cue = getattr(self._stage_audio, "play_cue", None)
            if callable(play_cue):
                try:
                    played = bool(play_cue(cue_id, str(cue_path)))
                except Exception:
                    played = False
        if not played and text:
            self._tts.speak(text)

    def _on_protocol_complete(self) -> None:
        if not self._active:
            return
        print("Protocol completed; stopping recording and finalizing the session files.")
        try:
            self.end_session()
        except Exception as exc:  # pragma: no cover - defensive
            print(f"Could not finalize the protocol session: {exc}")

    def _emit_eeg_chunk(self, payload: Dict[str, Any]) -> None:
        socketio = self._socketio
        if socketio is None:
            return
        try:
            socketio.emit("eeg_chunk", payload)
        except Exception:
            pass

    @property
    def active(self) -> bool:
        with self._lock:
            return self._active

    def start_session(
        self,
        session_id: str,
        display_name: str = "",
        participant: str = "",
        condition: str = "",
        notes: str = "",
    ) -> Dict[str, Any]:
        with self._lock:
            if self._active:
                raise SessionError("A session is already recording. End it before starting another.")
        # Warm pygame and preload cue WAVs outside the live-session lock.
        self._prepare_protocol_audio()
        with self._lock:
            if self._active:
                raise SessionError("A session is already recording. End it before starting another.")
            safe_id = _slugify(session_id)
            if not safe_id:
                raise SessionError("A session name is required.")
            paths = SessionPaths.build(self._raw_dir, safe_id)
            existing = [path for path in paths.__dict__.values() if isinstance(path, Path) and path.exists()]
            if existing:
                raise SessionError(
                    f"A session named '{safe_id}' already exists. Choose another name."
                )

            files = _SessionFiles(paths, safe_id)
            try:
                files.open()
            except Exception:
                files.close()
                raise

            self._session_id = safe_id
            self._display_name = str(display_name or session_id).strip() or safe_id
            self._participant = str(participant or "").strip()
            self._condition = str(condition or "").strip()
            self._notes = str(notes or "").strip()
            self._started_at = _now_iso()
            self._started_monotonic = time.monotonic()
            self._ended_at = ""
            self._paths = paths
            self._last_paths = paths
            self._files = files
            self._active = True
            self._stop_event.clear()

            self._stream_status = "waiting"
            self._stream_detail = "Waiting for the Muse EEG stream..."
            self._stream_connected = False
            self._stream_name = ""
            self._stream_type = ""
            self._sample_rate = DEFAULT_SAMPLE_RATE
            self._last_sample_monotonic = None
            self._last_sample_lsl = None
            self._last_sample_iso = ""
            self._raw_count = 0
            self._feature_count = 0
            self._marker_count = 0
            self._gap_count = 0
            self._dropped_samples = 0
            self._gap_open = False
            self._latest_payload = None
            self._recent_markers.clear()
            self._segments.clear()
            self._segment = None
            self._buffer = []
            self._channel_indices = []
            self._channel_labels = []
            self._last_feature_monotonic = 0.0
            self._marker_error = ""
            self._protocol_transition_log = []
            self._protocol_spans = []
            self._current_protocol_span = None
            self._boundary_lsl_cache = {}
            self._boundary_host_cache = {}
            self._protocol_wake.clear()
            self._eeg_recent.clear()
            self._eeg_pending = []
            self._last_eeg_batch_emit = 0.0
            self._signal_gate.reset()
            self._signal_gate_pending = False
            self._last_gate_key = ""
            self._anxiety_history.clear()
            self._protocol.arm()
            self._ensure_marker_outlet_locked()
            self._add_marker_locked("SESSION_START", label="session")
            self._write_metadata_locked()
            self._thread = threading.Thread(
                target=self._run,
                name=f"neurodrive-live-{safe_id}",
                daemon=True,
            )
            self._thread.start()
            self._protocol_thread = threading.Thread(
                target=self._protocol_loop,
                name=f"neurodrive-protocol-{safe_id}",
                daemon=True,
            )
            self._protocol_thread.start()

        self._emit_state(force=True)
        return self.get_state()

    def end_session(self) -> Dict[str, Any]:
        self._protocol.abort(reason="session_ended")
        with self._lock:
            if not self._active:
                return self.get_state()
            if self._segment is not None:
                self._end_segment_locked()
            self._add_marker_locked("SESSION_END", label="session")
            self._stop_event.set()
            thread = self._thread
            protocol_thread = self._protocol_thread

        if thread is not None and thread is not threading.current_thread():
            thread.join(timeout=4.0)
        if protocol_thread is not None and protocol_thread is not threading.current_thread():
            protocol_thread.join(timeout=1.0)

        with self._lock:
            self._active = False
            self._ended_at = _now_iso()
            self._stream_connected = False
            self._stream_status = "idle"
            self._stream_detail = "Session saved."
            self._signal_gate_pending = False
            if self._files is not None:
                self._files.flush()
                self._write_metadata_locked()
                self._files.close()
            self._files = None
            self._thread = None
            self._protocol_thread = None
            self._buffer = []
            self._eeg_pending = []
            self._write_labels_draft()

        try:
            if self._protocol.snapshot().get("state") == "completed":
                # Let the final spoken cue finish after the recording is saved.
                stop_music = getattr(self._stage_audio, "stop_music", None)
                if callable(stop_music):
                    stop_music()
                else:
                    self._stage_audio.stop()
            else:
                self._clear_speech()
                self._stage_audio.stop()
        except Exception:
            pass
        self._emit_state(force=True)
        return self.get_state()

    def _draft_segments_locked(self) -> List[Dict[str, Any]]:
        segments: List[Dict[str, Any]] = []
        for record in self._segments:
            condition = str(record.get("condition") or "").strip().upper()
            if condition not in ("CALM", "STRESS"):
                continue
            start = _finite(record.get("started_lsl"), 0.0)
            end = _finite(record.get("ended_lsl"), 0.0)
            if end - start <= 0.5:
                continue
            segments.append(
                {
                    "start_lsl_s": round(float(start), 6),
                    "end_lsl_s": round(float(end), 6),
                    "condition": condition,
                    "tags": [],
                    "feeling": "",
                    "notes": "Draft from manual segment markers.",
                    "source": "manual",
                }
            )
        if not segments:
            fallback_end = (
                float(self._last_sample_lsl)
                if self._last_sample_lsl is not None
                else float(self._local_clock())
            )
            for span in self._protocol_spans:
                stage_id = str(span.get("stage_id") or "").strip().upper()
                if stage_id == "DRIVING_HIGH_TRAFFIC_RAIN":
                    condition = "STRESS"
                    tags = ["heavy_traffic", "traffic_jam", "rain"]
                elif stage_id == "DRIVING_LOW_TRAFFIC_CLEAR":
                    condition = "CALM"
                    tags = ["calm_traffic"]
                else:
                    continue
                start = span.get("start_lsl")
                if start is None:
                    continue
                end = span.get("end_lsl")
                end_value = fallback_end if end is None else float(end)
                if end_value - float(start) <= 0.5:
                    continue
                segments.append(
                    {
                        "start_lsl_s": round(float(start), 6),
                        "end_lsl_s": round(float(end_value), 6),
                        "condition": condition,
                        "tags": list(tags),
                        "feeling": "",
                        "notes": "Auto-draft from protocol driving markers; verify before export.",
                        "source": "auto",
                    }
                )
        if not segments:
            return []
        segments.sort(key=lambda item: item["start_lsl_s"])
        for index, segment in enumerate(segments, start=1):
            segment["id"] = f"draft-{index}"
        return segments

    @staticmethod
    def _condition_order_for_segments(segments: List[Dict[str, Any]]) -> str:
        conditions = [str(item.get("condition") or "").upper() for item in segments]
        if "CALM" in conditions and "STRESS" in conditions:
            return "CALM_STRESS" if conditions.index("CALM") < conditions.index("STRESS") else "STRESS_CALM"
        return ""

    @staticmethod
    def _segments_overlap(first: Dict[str, Any], second: Dict[str, Any]) -> bool:
        try:
            a0 = float(first.get("start_lsl_s"))
            a1 = float(first.get("end_lsl_s"))
            b0 = float(second.get("start_lsl_s"))
            b1 = float(second.get("end_lsl_s"))
        except (TypeError, ValueError):
            return False
        return a0 < b1 - 0.5 and a1 > b0 + 0.5

    @classmethod
    def _merge_missing_segments(
        cls,
        existing: List[Dict[str, Any]],
        draft: List[Dict[str, Any]],
    ) -> bool:
        """Add draft segments that do not overlap existing segments."""
        changed = False
        used_ids = {str(item.get("id") or "") for item in existing if isinstance(item, dict)}
        for segment in draft:
            if any(cls._segments_overlap(segment, other) for other in existing):
                continue
            item = dict(segment)
            base_id = str(item.get("id") or "auto")
            new_id = base_id
            suffix = 2
            while new_id in used_ids:
                new_id = f"{base_id}-{suffix}"
                suffix += 1
            item["id"] = new_id
            used_ids.add(new_id)
            existing.append(item)
            changed = True
        if changed:
            existing.sort(key=lambda item: float(item.get("start_lsl_s") or 0))
        return changed

    def _write_labels_file_locked(self, path: Path, payload: Dict[str, Any]) -> bool:
        temp = path.with_name(path.name + ".tmp")
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            temp.write_text(
                json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8"
            )
            temp.replace(path)
            return True
        except Exception:
            try:
                if temp.exists():
                    temp.unlink()
            except Exception:
                pass
            return False

    def _save_questionnaire_to_labels_locked(
        self,
        timepoint: str,
        answers: Dict[str, Any],
        *,
        skipped: bool,
        skip_reason: str,
        gate: Dict[str, Any],
        now_iso: str,
    ) -> bool:
        session_id = self._session_id
        if not session_id:
            return False
        labels_dir = self._data_dir / "labels"
        path = labels_dir / f"{session_id}.json"
        payload: Dict[str, Any] = {}
        if path.exists():
            try:
                existing = json.loads(path.read_text(encoding="utf-8", errors="replace"))
                if isinstance(existing, dict):
                    payload = existing
            except Exception:
                payload = {}
        payload.setdefault("schema_version", 1)
        payload["session_id"] = session_id
        payload.setdefault("condition_order", "")
        payload.setdefault("session_tags", [])
        payload.setdefault("include", True)
        payload.setdefault("exclude_reason", "")
        payload.setdefault("notes", "")
        payload.setdefault("segments", [])
        payload.setdefault("questionnaires", {})
        payload.setdefault("questionnaire_meta", {})
        segments = self._draft_segments_locked()
        if segments:
            existing_segments = [item for item in payload.get("segments", []) if isinstance(item, dict)]
            self._merge_missing_segments(existing_segments, segments)
            payload["segments"] = existing_segments
        if not payload.get("condition_order") and segments:
            payload["condition_order"] = self._condition_order_for_segments(segments)
        questionnaires = payload.get("questionnaires")
        if not isinstance(questionnaires, dict):
            questionnaires = {}
        if not skipped:
            questionnaires[timepoint] = answers
        payload["questionnaires"] = questionnaires
        meta = payload.get("questionnaire_meta")
        if not isinstance(meta, dict):
            meta = {}
        delay = None
        try:
            if gate.get("opened_at_monotonic") is not None:
                delay = round(max(0.0, time.monotonic() - float(gate["opened_at_monotonic"])), 2)
        except (TypeError, ValueError):
            delay = None
        meta[timepoint] = {
            "status": "skipped" if skipped else "complete",
            "source": "live_gate",
            "administered_at_iso": now_iso,
            "trigger_stage": str(gate.get("next_stage_id") or ""),
            "gate_opened_at_iso": str(gate.get("opened_at_iso") or ""),
            "delay_s": delay,
            "skip_reason": skip_reason if skipped else "",
        }
        payload["questionnaire_meta"] = meta
        payload["updated_at"] = now_iso
        return self._write_labels_file_locked(path, payload)

    def _write_labels_draft(self) -> bool:
        """Write/merge an auto-segment label draft without overwriting saved labels."""
        session_id = self._session_id
        if not session_id:
            return False
        labels_dir = self._data_dir / "labels"
        path = labels_dir / f"{session_id}.json"
        segments = self._draft_segments_locked()
        if not segments:
            return False
        order = self._condition_order_for_segments(segments)
        if path.exists():
            try:
                existing = json.loads(path.read_text(encoding="utf-8", errors="replace"))
            except Exception:
                return False
            if not isinstance(existing, dict):
                return False
            if not (
                existing.get("session_id") == session_id
                and "questionnaires" in existing
                and "questionnaire_meta" in existing
            ):
                return False
            current = [item for item in existing.get("segments", []) if isinstance(item, dict)]
            self._merge_missing_segments(current, segments)
            existing["segments"] = current
            if not existing.get("condition_order") and order:
                existing["condition_order"] = order
            existing["updated_at"] = _now_iso()
            return self._write_labels_file_locked(path, existing)
        payload = {
            "schema_version": 1,
            "session_id": session_id,
            "condition_order": order,
            "session_tags": [],
            "include": True,
            "exclude_reason": "",
            "notes": (
                "Auto-draft from recording markers; verify segments and complete "
                "post-calm/post-stress STAI-6 + SAM in Review."
            ),
            "questionnaires": {},
            "questionnaire_meta": {},
            "segments": segments,
            "updated_at": _now_iso(),
        }
        return self._write_labels_file_locked(path, payload)

    def close(self) -> None:
        try:
            self.end_session()
        finally:
            self._tts.stop()
            close_audio = getattr(self._stage_audio, "close", None)
            if callable(close_audio):
                close_audio()
            outlet = self._marker_outlet
            self._marker_outlet = None
            if outlet is not None:
                try:
                    outlet.close()
                except Exception:
                    pass

    def shutdown(self) -> None:
        """Save the session and ask the web layer to stop the server."""
        self.end_session()
        callback = self._shutdown_callback
        if callback is not None:
            callback()

    # ------------------------------------------------------------------
    # Segments and markers
    # ------------------------------------------------------------------
    def start_segment(self, condition: str = "CALM", label: str = "") -> Dict[str, Any]:
        with self._lock:
            self._require_active_locked()
            if self._protocol.snapshot().get("state") in ("running", "user_paused", "paused", "questionnaire_gate"):
                raise SessionError("Manual segments are disabled while the autonomous protocol is running.")
            condition_key = self._normalise_condition(condition)
            if self._segment is not None:
                self._end_segment_locked()
            start_lsl = self._add_marker_locked(
                f"{condition_key}_START" if condition_key != "CUSTOM" else "SEGMENT_START",
                label=label or condition_key,
            )
            self._segment = {
                "condition": condition_key,
                "label": str(label or condition_key).strip() or condition_key,
                "started_at": _now_iso(),
                "started_lsl": start_lsl,
                "started_monotonic": time.monotonic(),
                "start_marker": f"{condition_key}_START" if condition_key != "CUSTOM" else "SEGMENT_START",
            }
            self._write_metadata_locked()
        self._emit_state(force=True)
        return self.get_state()

    def end_segment(self) -> Dict[str, Any]:
        with self._lock:
            self._require_active_locked()
            if self._protocol.snapshot().get("state") in ("running", "user_paused", "paused", "questionnaire_gate"):
                raise SessionError("Manual segments are disabled while the autonomous protocol is running.")
            if self._segment is None:
                raise SessionError("No segment is currently open.")
            self._end_segment_locked()
            self._write_metadata_locked()
        self._emit_state(force=True)
        return self.get_state()

    def add_marker(self, marker: str, label: str = "") -> Dict[str, Any]:
        with self._lock:
            self._require_active_locked()
            self._add_marker_locked(marker, label=label)
            self._write_metadata_locked()
        self._emit_state(force=True)
        return self.get_state()

    def _normalise_condition(self, condition: str) -> str:
        text = str(condition or "").strip().upper()
        if text not in SEGMENT_CONDITIONS:
            raise SessionError(f"Condition must be one of: {', '.join(SEGMENT_CONDITIONS)}")
        return text

    def _end_segment_locked(self) -> None:
        segment = self._segment
        if segment is None:
            return
        condition = str(segment["condition"])
        end_marker = f"{condition}_END" if condition != "CUSTOM" else "SEGMENT_END"
        end_lsl = self._add_marker_locked(end_marker, label=str(segment.get("label", "")))
        ended_monotonic = time.monotonic()
        record = {
            "condition": condition,
            "label": segment.get("label", ""),
            "started_at": segment.get("started_at", ""),
            "ended_at": _now_iso(),
            "started_lsl": float(segment.get("started_lsl", 0.0)),
            "ended_lsl": float(end_lsl),
            "duration_s": round(max(0.0, ended_monotonic - float(segment.get("started_monotonic", ended_monotonic))), 3),
            "start_marker": segment.get("start_marker", ""),
            "end_marker": end_marker,
        }
        self._segments.append(record)
        self._segment = None

    def _add_marker_locked(
        self,
        marker: str,
        label: str = "",
        lsl_time: Optional[float] = None,
        host_time_iso: Optional[str] = None,
    ) -> float:
        marker_text = re.sub(r"[^A-Za-z0-9_]+", "_", str(marker or "").strip()).strip("_").upper()
        if not marker_text:
            raise SessionError("Marker text is required.")
        marker_lsl = float(lsl_time) if lsl_time is not None else self._local_clock()
        host_time = str(host_time_iso) if host_time_iso else _now_iso()
        self._push_lsl_marker(marker_text)
        self._file_write_marker(marker_text, label, marker_lsl, host_time)
        lsl_time = marker_lsl
        self._marker_count += 1
        event = {
            "index": self._marker_count - 1,
            "marker": marker_text,
            "label": str(label or ""),
            "lsl_time_s": float(lsl_time),
            "host_time_iso": host_time,
            "source": "DASHBOARD",
        }
        self._recent_markers.append(event)
        self._emit_marker(event)
        return lsl_time

    def _file_write_marker(self, marker: str, label: str, lsl_time: float, host_time: str) -> None:
        files = self._files
        if files is None:
            return
        files.write_marker(
            self._marker_count,
            marker,
            str(label or ""),
            lsl_time,
            host_time,
            "DASHBOARD",
            self._session_id,
        )
        files.flush()

    def _ensure_marker_outlet_locked(self) -> None:
        if self._marker_outlet is not None or pylsl is None:
            return
        try:
            info = pylsl.StreamInfo(
                "NeuroDrive_Markers",
                "Markers",
                1,
                0,
                pylsl.cf_string,
                self._marker_source_id,
            )
            self._marker_outlet = pylsl.StreamOutlet(info)
        except Exception as exc:  # pragma: no cover - hardware dependent
            self._marker_error = str(exc)
            self._marker_outlet = None

    def _local_clock(self) -> float:
        if pylsl is not None:
            try:
                return float(pylsl.local_clock())
            except Exception:
                pass
        return time.time()

    def _push_lsl_marker(self, marker: str) -> None:
        outlet = self._marker_outlet
        if outlet is None:
            return
        try:
            outlet.push_sample([marker])
        except Exception as exc:  # pragma: no cover - hardware dependent
            self._marker_error = str(exc)

    # ------------------------------------------------------------------
    # LSL worker
    # ------------------------------------------------------------------
    def _run(self) -> None:
        self._set_stream("waiting", "Searching for the Muse EEG stream...")
        retrying = False
        while not self._stop_event.is_set():
            if pylsl is None:
                self._set_stream("unavailable", "pylsl is not installed. Install it to receive EEG.")
                self._stop_event.wait(2.0)
                continue

            stream_info = self._discover_stream()
            if stream_info is None:
                if retrying:
                    self._set_stream("reconnecting", "EEG stream lost; searching for the headband again...")
                else:
                    self._set_stream("waiting", "Waiting for OpenMuse / Muse EEG stream...")
                self._stop_event.wait(0.5)
                continue

            inlet = None
            try:
                stream_name = self._safe_call(stream_info, "name") or "Muse EEG"
                stream_type = self._safe_call(stream_info, "type") or "EEG"
                sample_rate = _finite(self._safe_call(stream_info, "nominal_srate"), DEFAULT_SAMPLE_RATE)
                if sample_rate <= 0:
                    sample_rate = DEFAULT_SAMPLE_RATE
                labels = self._extract_labels(stream_info)
                channel_count = int(_finite(self._safe_call(stream_info, "channel_count"), len(labels)) or len(labels))
                indices = self._select_channel_indices(labels, channel_count)

                with self._lock:
                    if (
                        not self._signal_profile_explicit
                        and is_athena_stream_name(stream_name)
                        and self._signal_profile != ATHENA_LEGACY_PROFILE
                    ):
                        self._set_signal_profile_locked(ATHENA_LEGACY_PROFILE)
                    self._stream_name = stream_name
                    self._stream_type = stream_type
                    self._sample_rate = sample_rate
                    self._channel_labels = labels
                    self._channel_indices = indices
                    self._buffer = [
                        deque(maxlen=max(64, int(round(sample_rate * WINDOW_SECONDS))))
                        for _ in range(4)
                    ]
                    self._last_sample_monotonic = time.monotonic()
                    self._last_feature_monotonic = 0.0
                    self._stream_connected = True
                    self._stream_status = "connected"
                    self._stream_detail = f"Recording {stream_name} at {sample_rate:.0f} Hz."
                    self._add_marker_locked("STREAM_CONNECTED", label=stream_name)
                    gate_needed = bool(
                        self._signal_gate.enabled
                        and self._protocol.snapshot().get("state") == "waiting_for_stream"
                    )
                    self._signal_gate.reset(time.monotonic())
                    self._signal_gate_pending = gate_needed
                    if gate_needed:
                        self._add_marker_locked(
                            "SIGNAL_CHECK_STARTED",
                            label="waiting for stable 4-channel contact",
                        )
                    self._write_metadata_locked()
                retrying = False
                if not gate_needed:
                    self._protocol.stream_connected()
                    self._protocol_wake.set()

                self._emit_state(force=True)
                inlet = pylsl.StreamInlet(stream_info, max_buflen=8, recover=True)
                self._capture_loop(inlet, indices)
            except Exception as exc:  # pragma: no cover - hardware dependent
                retrying = True
                with self._lock:
                    if self._active:
                        self._stream_connected = False
                        self._stream_status = "reconnecting"
                        self._stream_detail = f"EEG stream lost: {exc}. Retrying..."
                        if self._signal_gate_pending:
                            self._signal_gate_pending = False
                            self._add_marker_locked(
                                "SIGNAL_CHECK_INTERRUPTED",
                                label=str(exc)[:100],
                            )
                        self._add_marker_locked("STREAM_LOST", label=str(exc)[:120])
                        self._write_metadata_locked()
                self._protocol.stream_disconnected()
                self._protocol_wake.set()
                self._emit_state(force=True)
                self._stop_event.wait(1.0)
            finally:
                if inlet is not None:
                    try:
                        inlet.close_stream()
                    except Exception:
                        pass

        with self._lock:
            self._stream_connected = False
            if self._active:
                self._stream_status = "idle"
                self._stream_detail = "Recorder stopped."

    def _capture_loop(self, inlet: Any, indices: Sequence[int]) -> None:
        last_sample_seen = time.monotonic()
        next_flush = time.monotonic() + 1.0
        next_metadata = time.monotonic() + METADATA_INTERVAL_SECONDS
        minimum_samples = max(64, int(round(self._sample_rate * 1.0)))

        while not self._stop_event.is_set():
            try:
                sample, timestamp = inlet.pull_sample(timeout=0.05)
            except Exception as exc:
                raise RuntimeError(str(exc)) from exc

            now = time.monotonic()
            if sample is not None:
                self._handle_sample(sample, float(timestamp or self._local_clock()), indices)
                last_sample_seen = now
                if (
                    self._buffer
                    and len(self._buffer[0]) >= minimum_samples
                    and now - self._last_feature_monotonic >= FEATURE_INTERVAL_SECONDS
                ):
                    self._update_features()
            elif now - last_sample_seen > STALE_SECONDS:
                raise RuntimeError("no EEG samples received for several seconds")

            if now >= next_flush:
                files = self._files
                if files is not None:
                    files.flush()
                next_flush = now + 1.0

            if now >= next_metadata:
                with self._lock:
                    self._write_metadata_locked()
                next_metadata = now + METADATA_INTERVAL_SECONDS

    def _handle_sample(self, sample: Sequence[Any], timestamp: float, indices: Sequence[int]) -> None:
        values: List[float] = []
        for index in indices[:4]:
            try:
                values.append(float(sample[index]))
            except (IndexError, TypeError, ValueError):
                values.append(float("nan"))
        while len(values) < 4:
            values.append(float("nan"))

        eeg_payload: Optional[Dict[str, Any]] = None
        now_mono = time.monotonic()
        with self._lock:
            if not self._active:
                return
            sample_index = self._raw_count
            self._raw_count += 1
            if self._last_sample_lsl is not None:
                delta = timestamp - self._last_sample_lsl
                if delta > max(0.5, 3.0 / max(self._sample_rate, 1.0)):
                    self._gap_count += 1
                    self._dropped_samples += max(0, int(round(delta * self._sample_rate)) - 1)
                    if not self._gap_open:
                        self._gap_open = True
                        self._add_marker_locked("SIGNAL_GAP_START", label=f"{delta:.3f}s")
                elif self._gap_open:
                    self._gap_open = False
                    self._add_marker_locked("SIGNAL_GAP_END", label="stream resumed")
            self._last_sample_lsl = timestamp
            self._last_sample_monotonic = now_mono
            self._last_sample_iso = _now_iso()
            segment_label, stage_index = self._label_for_sample_locked(timestamp)
            files = self._files
            if files is not None:
                files.write_raw(
                    sample_index,
                    timestamp,
                    self._last_sample_iso,
                    values,
                    segment_label=segment_label,
                    stage_index=stage_index,
                )
            if self._buffer:
                for channel_index, value in enumerate(values):
                    self._buffer[channel_index].append(value)
            safe_values: List[Optional[float]] = [
                round(value, 4) if math.isfinite(value) else None for value in values
            ]
            open_eeg: Deque[Tuple[float, List[Optional[float]]]] = self._eeg_recent
            open_eeg.append((float(timestamp), safe_values))
            self._eeg_pending.append([round(float(timestamp), 6), *safe_values])
            if self._eeg_pending and (now_mono - self._last_eeg_batch_emit) >= EEG_BATCH_INTERVAL_SECONDS:
                eeg_payload = {
                    "sample_rate": float(self._sample_rate),
                    "channels": list(EEG_CHANNEL_LABELS),
                    "samples": self._eeg_pending,
                }
                self._eeg_pending = []
                self._last_eeg_batch_emit = now_mono
        if eeg_payload is not None:
            self._emit_eeg_chunk(eeg_payload)

    def _update_features(self) -> None:
        pending_start = False
        with self._lock:
            if not self._active or not self._buffer:
                return
            raw_epoch = np.asarray([list(buffer) for buffer in self._buffer], dtype=float)
            if raw_epoch.shape[1] < 32 or not np.all(np.isfinite(raw_epoch)):
                return
            sample_rate = self._sample_rate
            try:
                filtered_epoch = apply_filters(
                    raw_epoch, sample_rate, self._feature_config
                )
                features = extract_epoch_features(
                    filtered_epoch,
                    sample_rate,
                    channel_names=CHANNELS,
                    config=self._feature_config,
                    filtered=True,
                )
                quality = epoch_quality(
                    filtered_epoch,
                    CHANNELS,
                    self._artifact_config,
                    raw_epoch=raw_epoch,
                    usable_min_channels=3 if allows_three_of_four(self._signal_profile) else None,
                )
                diagnostics = analyze_signal_diagnostics(raw_epoch, sample_rate)
            except Exception:
                return

            unavailable = {str(name) for name in (quality.get("bad_channels") or [])}
            clean_channels = [channel for channel in CHANNELS if channel not in unavailable]
            clean_count = len(clean_channels)
            selected_channels = clean_channels or list(CHANNELS)

            def median_relative(band: str) -> float:
                return float(
                    np.median(
                        [
                            features.get(f"{channel.lower()}_{band}_rel", 0.0)
                            for channel in selected_channels
                        ]
                    )
                    * 100.0
                )

            delta = median_relative("delta")
            theta = median_relative("theta")
            alpha = median_relative("alpha")
            beta = median_relative("beta")
            gamma = median_relative("gamma")
            theta_beta_ratio = float(
                np.median(
                    [
                        features.get(f"{channel.lower()}_tbr", 0.0)
                        for channel in selected_channels
                    ]
                )
            )
            alpha_sum_ratio = alpha / 100.0
            high_freq_ratio = beta / (alpha + beta + 1e-9)
            estimate = calculate_anxiety_estimate(
                delta=delta,
                theta=theta,
                alpha=alpha,
                beta=beta,
                gamma=gamma,
            )
            raw_score = float(estimate.score)
            reliable = clean_count >= 2
            if clean_count == 0:
                anxiety_score = 0.0
                anxiety_method = "insufficient clean signal"
                estimate_label = "no signal"
            else:
                anxiety_method = estimate.method
                if clean_count < len(CHANNELS):
                    anxiety_method += " (clean-channel median)"
                if reliable:
                    self._anxiety_history.append(raw_score)
                    anxiety_score = float(np.median(list(self._anxiety_history)))
                else:
                    anxiety_score = raw_score
                estimate_label = anxiety_label(anxiety_score)
            payload = {
                "sequence": self._feature_count,
                "timestamp_lsl_s": float(self._last_sample_lsl or 0.0),
                "timestamp_iso": _now_iso(),
                "delta": delta,
                "theta": theta,
                "alpha": alpha,
                "beta": beta,
                "gamma": gamma,
                "theta_beta_ratio": theta_beta_ratio,
                "alpha_sum_ratio": alpha_sum_ratio,
                "high_freq_ratio": high_freq_ratio,
                "anxiety": anxiety_score,
                "anxiety_raw": raw_score,
                "anxiety_label": estimate_label,
                "anxiety_method": anxiety_method,
                "anxiety_reliable": bool(reliable),
                "clean_channel_count": int(clean_count),
                "signal_quality": float(quality.get("quality_score", 0.0)),
                "bad_channels": ";".join(quality.get("bad_channels", [])),
                "artifact_flag": int(quality.get("artifact_flag", 0)),
                "valid_channel_count": int(quality.get("valid_channel_count", 0)),
                "bad_reasons": "; ".join(quality.get("bad_reasons") or []),
                "channel_quality": dict(quality.get("channel_quality", {})),
                "channel_reasons": dict(quality.get("channel_reasons") or {}),
                "signal_profile": self._signal_profile,
                "signal_usable": bool(quality.get("usable", False)),
                "signal_diagnostics": diagnostics,
                "signal_issue": diagnostics.get("issue", "ok"),
                "signal_hint": diagnostics.get("hint", ""),
                "heart_rate": 0.0,
                "heart_rate_available": False,
                "stream_name": self._stream_name,
                "stream_type": self._stream_type,
                "sample_rate": sample_rate,
            }
            self._feature_count += 1
            self._latest_payload = payload
            files = self._files
            if files is not None:
                files.write_feature(payload)
            now = time.monotonic()
            self._last_feature_monotonic = now
            if self._signal_gate_pending:
                gate_snapshot = self._signal_gate.update(quality, now)
                if gate_snapshot.get("passed"):
                    self._signal_gate_pending = False
                    overridden = bool(gate_snapshot.get("overridden"))
                    bad = ",".join(gate_snapshot.get("bad_channels") or [])
                    marker = "SIGNAL_CHECK_OVERRIDE" if overridden else "SIGNAL_CHECK_PASSED"
                    self._add_marker_locked(
                        marker,
                        label=bad if overridden and bad else "all channels clean",
                    )
                    self._write_metadata_locked()
                    pending_start = True

        if pending_start:
            self._protocol.stream_connected()
            self._protocol_wake.set()
            self._emit_state(force=True)
        self._emit_metrics(payload)
        self._emit_state()

    # ------------------------------------------------------------------
    # Stream discovery and state
    # ------------------------------------------------------------------
    def _discover_stream(self, wait_time: float | None = None) -> Any:
        timeout = DISCOVERY_TIMEOUT_SECONDS if wait_time is None else max(0.1, float(wait_time))
        try:
            resolver = (
                getattr(pylsl, "resolve_streams", None)
                or getattr(pylsl, "resolve_stream", None)
                or getattr(pylsl, "resolve", None)
            )
            if resolver is None:
                self._set_stream("unavailable", "This pylsl build has no stream resolver.")
                return None
            try:
                streams = list(resolver(wait_time=timeout) or [])
            except TypeError:
                try:
                    streams = list(resolver(timeout=timeout) or [])
                except TypeError:
                    streams = list(resolver(timeout) or [])
        except Exception as exc:
            self._set_stream("reconnecting", f"LSL discovery error: {exc}")
            return None

        best = None
        best_score = 0
        for stream in streams:
            score = self._stream_score(stream)
            if score > best_score:
                best = stream
                best_score = score
        return best if best_score > 0 else None

    def probe_stream(self, wait_time: float = 0.5) -> Optional[Dict[str, Any]]:
        """Check for a usable EEG stream without starting a recording.

        The LSL worker only runs inside an active session, so the launcher uses
        this probe to wait for the Muse before creating the session.
        """
        if pylsl is None:
            return None
        stream = self._discover_stream(wait_time=wait_time)
        if stream is None:
            return None
        return {
            "name": str(self._safe_call(stream, "name") or ""),
            "type": str(self._safe_call(stream, "type") or ""),
            "channels": int(_finite(self._safe_call(stream, "channel_count"), 0) or 0),
            "source_id": str(self._safe_call(stream, "source_id") or ""),
        }

    def _stream_score(self, stream: Any) -> int:
        name = (self._safe_call(stream, "name") or "").lower()
        stream_type = (self._safe_call(stream, "type") or "").lower()
        channel_count = int(_finite(self._safe_call(stream, "channel_count"), 0) or 0)
        labels = {_normalise_label(label) for label in self._extract_labels(stream)}
        score = 0
        if "muse" in name:
            score += 100
        if "muse" in stream_type:
            score += 60
        if "eeg" in stream_type:
            score += 60
        if "eeg" in name:
            score += 20
        if channel_count >= 4:
            score += 20
        if {"AF7", "AF8", "TP9", "TP10"}.issubset(labels):
            score += 100
        elif labels and "eeg" in stream_type:
            # A derived/unnamed EEG-like stream is still usable, but prefer a
            # stream that advertises the four Muse electrode labels.
            score -= 20
        if channel_count < 4:
            score = 0
        return score

    def _extract_labels(self, stream_info: Any) -> List[str]:
        labels: List[str] = []
        try:
            import xml.etree.ElementTree as ET

            root = ET.fromstring(stream_info.as_xml())
            for node in root.findall(".//channels/channel"):
                label = (node.findtext("label") or "").strip()
                if label:
                    labels.append(_normalise_label(label))
        except Exception:
            pass
        if labels:
            return labels
        channel_count = int(_finite(self._safe_call(stream_info, "channel_count"), 0) or 0)
        return ["AF7", "AF8", "TP9", "TP10"][:channel_count] if channel_count else []

    def _select_channel_indices(self, labels: Sequence[str], channel_count: int) -> List[int]:
        indices: List[int] = []
        upper = [str(label).upper() for label in labels]
        for target in CHANNELS:
            try:
                indices.append(upper.index(target))
            except ValueError:
                indices = []
                break
        if len(indices) != 4:
            indices = list(range(min(4, max(channel_count, 0))))
        while len(indices) < 4:
            indices.append(indices[-1] if indices else 0)
        return indices

    def _set_stream(self, status: str, detail: str) -> None:
        with self._lock:
            self._stream_status = status
            self._stream_detail = detail
            self._stream_connected = status == "connected"
        self._emit_state(force=True)

    def _require_active_locked(self) -> None:
        if not self._active:
            raise SessionError("No session is recording. Start a session first.")

    # ------------------------------------------------------------------
    # State and reporting
    # ------------------------------------------------------------------
    def get_state(self) -> Dict[str, Any]:
        with self._lock:
            now_monotonic = time.monotonic()
            duration = 0.0
            if self._started_monotonic is not None:
                end = now_monotonic if self._active else (self._started_monotonic + self._duration_from_metadata())
                duration = max(0.0, end - self._started_monotonic)
            stream_age = None
            if self._last_sample_monotonic is not None:
                stream_age = max(0.0, now_monotonic - self._last_sample_monotonic)
            connected = bool(
                self._stream_status == "connected"
                and stream_age is not None
                and stream_age <= 3.0
            )
            segment = None
            if self._segment is not None:
                segment = {
                    "active": True,
                    "condition": self._segment.get("condition", ""),
                    "label": self._segment.get("label", ""),
                    "started_at": self._segment.get("started_at", ""),
                    "elapsed_s": round(
                        max(0.0, now_monotonic - float(self._segment.get("started_monotonic", now_monotonic))),
                        3,
                    ),
                }
            files = self._paths.names() if self._paths is not None else {}
            last_paths = self._last_paths.names() if self._last_paths is not None else {}
            return {
                "ok": True,
                "mode": "live",
                "server_time_iso": _now_iso(),
                "session": {
                    "active": self._active,
                    "recording": self._active and not self._stop_event.is_set(),
                    "id": self._session_id,
                    "display_name": self._display_name,
                    "participant": self._participant,
                    "condition": self._condition,
                    "notes": self._notes,
                    "started_at": self._started_at,
                    "ended_at": self._ended_at,
                    "duration_s": round(duration, 3),
                    "files": files or last_paths,
                },
                "stream": {
                    "status": self._stream_status,
                    "connected": connected,
                    "name": self._stream_name,
                    "type": self._stream_type,
                    "sample_rate": self._sample_rate,
                    "last_sample_age_s": None if stream_age is None else round(stream_age, 3),
                    "detail": self._stream_detail,
                    "marker_outlet": self._marker_outlet is not None,
                    "marker_error": self._marker_error,
                    "channels": list(self._channel_labels),
                },
                "segment": segment or {"active": False},
                "segments": list(self._segments[-25:]),
                "counts": {
                    "samples": self._raw_count,
                    "features": self._feature_count,
                    "markers": self._marker_count,
                    "gaps": self._gap_count,
                    "dropped_samples": self._dropped_samples,
                },
                "latest": dict(self._latest_payload) if self._latest_payload is not None else None,
                "recent_markers": list(self._recent_markers)[-25:],
                "protocol": self._protocol.snapshot(),
                "signal_check": self._signal_gate.snapshot(),
                "signal_profile": self._signal_profile,
            }

    def _duration_from_metadata(self) -> float:
        if not self._ended_at or not self._started_at:
            return 0.0
        try:
            start = datetime.fromisoformat(self._started_at)
            end = datetime.fromisoformat(self._ended_at)
            return max(0.0, (end - start).total_seconds())
        except Exception:
            return 0.0

    def _metadata_locked(self) -> Dict[str, Any]:
        return {
            "schema_version": SCHEMA_VERSION,
            "app": "NeuroDrive dashboard",
            "signal_profile": self._signal_profile,
            "session": {
                "id": self._session_id,
                "display_name": self._display_name,
                "participant": self._participant,
                "condition": self._condition,
                "notes": self._notes,
                "started_at": self._started_at,
                "ended_at": self._ended_at,
                "active": self._active,
            },
            "stream": {
                "status": self._stream_status,
                "name": self._stream_name,
                "type": self._stream_type,
                "sample_rate": self._sample_rate,
                "channels": list(self._channel_labels),
            },
            "counts": {
                "samples": self._raw_count,
                "features": self._feature_count,
                "markers": self._marker_count,
                "gaps": self._gap_count,
                "dropped_samples": self._dropped_samples,
            },
            "segments": list(self._segments),
            "recent_markers": list(self._recent_markers),
            "latest": self._latest_payload,
            "protocol": {
                **self._protocol.snapshot(),
                "transitions": list(self._protocol_transition_log),
            },
            "signal_check": self._signal_gate.snapshot(),
            "files": self._paths.names() if self._paths is not None else {},
        }

    def _write_metadata_locked(self) -> None:
        paths = self._paths
        if paths is None:
            return
        try:
            payload = self._metadata_locked()
            temp = paths.metadata.with_name(paths.metadata.name + ".tmp")
            temp.write_text(json.dumps(payload, indent=2, default=str), encoding="utf-8")
            temp.replace(paths.metadata)
            self._last_metadata_write = time.monotonic()
        except Exception:
            pass

    def list_sessions(self) -> List[Dict[str, Any]]:
        sessions: List[Dict[str, Any]] = []
        with self._lock:
            paths = sorted(
                self._raw_dir.glob("*_session.json"),
                key=lambda path: path.stat().st_mtime if path.exists() else 0.0,
                reverse=True,
            )
        for path in paths:
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
            except Exception:
                continue
            session = data.get("session", {})
            counts = data.get("counts", {})
            files = data.get("files", {})
            sessions.append(
                {
                    "session_id": session.get("id") or path.name.removesuffix("_session.json"),
                    "display_name": session.get("display_name", ""),
                    "participant": session.get("participant", ""),
                    "condition": session.get("condition", ""),
                    "started_at": session.get("started_at", ""),
                    "ended_at": session.get("ended_at", ""),
                    "active": session.get("active", False),
                    "samples": counts.get("samples", 0),
                    "features": counts.get("features", 0),
                    "markers": counts.get("markers", 0),
                    "files": files,
                }
            )
        return sessions

    def get_session_metadata(self, session_id: str) -> Dict[str, Any]:
        safe_id = _slugify(session_id)
        path = self._raw_dir / f"{safe_id}_session.json"
        if not path.exists():
            raise SessionError(f"Session '{safe_id}' was not found.")
        return json.loads(path.read_text(encoding="utf-8"))

    def build_session_zip(self, session_id: str) -> Tuple[bytes, str]:
        safe_id = _slugify(session_id)
        suffixes = ("eeg_raw.csv", "features.csv", "markers.csv", "session.json")
        matches = [self._raw_dir / f"{safe_id}_{suffix}" for suffix in suffixes]
        matches = [path for path in matches if path.is_file()]
        if not matches:
            raise SessionError(f"Session '{safe_id}' was not found.")
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w", compression=zipfile.ZIP_DEFLATED) as archive:
            for path in matches:
                archive.write(path, arcname=path.name)
        return buffer.getvalue(), f"{safe_id}_neurodrive.zip"

    # ------------------------------------------------------------------
    # Socket helpers
    # ------------------------------------------------------------------
    def _emit_metrics(self, payload: Dict[str, Any]) -> None:
        socketio = self._socketio
        if socketio is None:
            return
        try:
            socketio.emit("metrics_update", payload)
        except Exception:
            pass

    def _emit_marker(self, payload: Dict[str, Any]) -> None:
        socketio = self._socketio
        if socketio is None:
            return
        try:
            socketio.emit("marker_update", payload)
        except Exception:
            pass

    def _emit_state(self, force: bool = False) -> None:
        socketio = self._socketio
        if socketio is None:
            return
        now = time.monotonic()
        if not force and now - self._last_state_emit < STATE_EMIT_INTERVAL_SECONDS:
            return
        self._last_state_emit = now
        try:
            socketio.emit("state_update", self.get_state())
        except Exception:
            pass

    # ------------------------------------------------------------------
    # Small utilities
    # ------------------------------------------------------------------
    @staticmethod
    def _safe_call(stream: Any, name: str) -> Any:
        try:
            value = getattr(stream, name, "")
            return value() if callable(value) else value
        except Exception:
            return ""


__all__ = [
    "LiveSessionManager",
    "SessionError",
    "SessionPaths",
    "SEGMENT_CONDITIONS",
]
