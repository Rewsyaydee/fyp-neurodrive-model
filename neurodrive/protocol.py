"""Semi-autonomous EEG data-collection protocol state machine.

All timings, prompts, media and TTS announcements live in
``config/protocol.json`` (override with ``NEURODRIVE_PROTOCOL_CONFIG``). The
state machine is deliberately independent from Flask and from the live session
manager so it can be unit-tested with a fake clock.

Timers use exact scheduled deadlines (not the tick time) so transitions do not
accumulate drift even if the scheduler wakes slightly late. Timed stages can be
paused/resumed, skipped to the next stage, or exited early.
"""

from __future__ import annotations

import copy
import json
import os
import threading
import time
from datetime import datetime
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Sequence

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_PROTOCOL_CONFIG_PATH = ROOT / "config" / "protocol.json"


class ProtocolError(RuntimeError):
    """Raised when a manual protocol action is not valid in the current state."""


def _now_iso() -> str:
    return datetime.now().isoformat(timespec="milliseconds")


def _env_config_path() -> Path:
    override = os.environ.get("NEURODRIVE_PROTOCOL_CONFIG", "").strip()
    if override:
        return Path(override)
    return DEFAULT_PROTOCOL_CONFIG_PATH


def _validate_config(config: Dict[str, Any]) -> Dict[str, Any]:
    if not isinstance(config, dict):
        raise ProtocolError("Protocol config must be a JSON object.")
    stages = config.get("stages")
    if not isinstance(stages, list) or not stages:
        raise ProtocolError("Protocol config must contain a non-empty 'stages' list.")
    seen_ids: set[str] = set()
    seen_indexes: set[int] = set()
    normalized: List[Dict[str, Any]] = []
    for raw in stages:
        if not isinstance(raw, dict):
            raise ProtocolError("Each protocol stage must be an object.")
        stage_id = str(raw.get("id") or "").strip()
        if not stage_id:
            raise ProtocolError("Each protocol stage needs an 'id'.")
        if stage_id in seen_ids:
            raise ProtocolError(f"Duplicate protocol stage id: {stage_id}")
        seen_ids.add(stage_id)
        try:
            stage_index = int(raw.get("stage_index"))
        except (TypeError, ValueError) as exc:
            raise ProtocolError(f"Stage {stage_id} needs an integer stage_index.") from exc
        if stage_index in seen_indexes:
            raise ProtocolError(f"Duplicate stage_index: {stage_index}")
        seen_indexes.add(stage_index)
        duration = raw.get("duration_s")
        if duration is not None:
            try:
                duration = float(duration)
            except (TypeError, ValueError) as exc:
                raise ProtocolError(f"Stage {stage_id} has an invalid duration_s.") from exc
            if duration <= 0:
                raise ProtocolError(f"Stage {stage_id} duration_s must be positive.")
        stage = copy.deepcopy(raw)
        stage["id"] = stage_id
        stage["stage_index"] = stage_index
        stage["segment_label"] = str(raw.get("segment_label") or "")
        stage["kind"] = str(raw.get("kind") or "timed").strip().lower()
        stage["duration_s"] = duration
        stage["prompt"] = str(raw.get("prompt") or stage_id)
        # An explicit empty tts string suppresses speech for that stage; an
        # optional tts_audio path points at a pre-generated neural cue WAV.
        if "tts" in raw:
            stage["tts"] = str(raw.get("tts") or "").strip()
        else:
            stage["tts"] = str(stage["prompt"])
        stage["tts_audio"] = str(raw.get("tts_audio") or "").strip()
        normalized.append(stage)
    normalized.sort(key=lambda item: item["stage_index"])
    configured = copy.deepcopy(config)
    configured["stages"] = normalized
    configured["enabled"] = bool(config.get("enabled", True))
    try:
        configured["announcement_seconds"] = max(0.0, float(config.get("announcement_seconds", 5.0)))
    except (TypeError, ValueError):
        configured["announcement_seconds"] = 5.0
    try:
        configured["stabilization_seconds"] = max(0.0, float(config.get("stabilization_seconds", 10.0)))
    except (TypeError, ValueError):
        configured["stabilization_seconds"] = 10.0
    configured["total_stages"] = int(
        config.get("total_stages") or max(item["stage_index"] for item in normalized)
    )
    configured.setdefault("video_muted", True)
    configured.setdefault("tts", {"enabled": True, "rate": 0, "volume": 100, "voice": ""})
    signal_check = config.get("signal_check")
    if not isinstance(signal_check, dict):
        signal_check = {}
    def _float_option(key: str, default: float) -> float:
        try:
            return max(0.0, float(signal_check.get(key, default)))
        except (TypeError, ValueError):
            return default
    try:
        min_valid_fraction = max(0.0, min(1.0, float(signal_check.get("min_valid_fraction", 1.0))))
    except (TypeError, ValueError):
        min_valid_fraction = 1.0
    configured["signal_check"] = {
        "enabled": bool(signal_check.get("enabled", True)),
        "required_good_seconds": _float_option("required_good_seconds", 5.0),
        "max_wait_seconds": _float_option("max_wait_seconds", 30.0),
        "min_valid_fraction": min_valid_fraction,
    }
    gate_config = config.get("questionnaire_gates")
    if not isinstance(gate_config, dict):
        gate_config = {}
    gate_list: List[Dict[str, Any]] = []
    for raw_gate in gate_config.get("gates") or []:
        if not isinstance(raw_gate, dict):
            continue
        timepoint = str(raw_gate.get("timepoint") or "").strip().lower()
        if not timepoint:
            continue
        entry: Dict[str, Any] = {
            "timepoint": timepoint,
            "label": str(raw_gate.get("label") or timepoint.replace("_", " ").title()),
            "prompt": str(raw_gate.get("prompt") or ""),
            "button_label": str(raw_gate.get("button_label") or "Continue"),
        }
        before_stage = str(raw_gate.get("before_stage") or "").strip()
        after_condition = str(raw_gate.get("after_driving_condition") or "").strip().upper()
        if before_stage:
            entry["before_stage"] = before_stage
        if after_condition:
            entry["after_driving_condition"] = after_condition
        if "before_stage" in entry or "after_driving_condition" in entry:
            gate_list.append(entry)
    configured["questionnaire_gates"] = {
        "enabled": bool(gate_config.get("enabled", True)),
        "gates": gate_list,
    }
    return configured


def load_protocol_config(path: Optional[Path] = None) -> Dict[str, Any]:
    """Load and validate config/protocol.json (or NEURODRIVE_PROTOCOL_CONFIG)."""
    config_path = Path(path) if path is not None else _env_config_path()
    data = json.loads(config_path.read_text(encoding="utf-8"))
    return _validate_config(data)


class ProtocolStateMachine:
    """Thread-safe stage timer state machine.

    Events are dispatched outside the internal lock so callbacks may safely
    acquire other locks (for example the live session manager lock).
    """

    def __init__(
        self,
        config: Optional[Dict[str, Any]] = None,
        *,
        clock: Optional[Callable[[], float]] = None,
        on_transition: Optional[Callable[[Dict[str, Any]], None]] = None,
        on_announce: Optional[Callable[[Dict[str, Any]], None]] = None,
        on_complete: Optional[Callable[[], None]] = None,
        log: Optional[Callable[[str], None]] = None,
    ) -> None:
        self.config = _validate_config(config) if config is not None else load_protocol_config()
        self.stages: List[Dict[str, Any]] = self.config["stages"]
        self.stage_by_id: Dict[str, Dict[str, Any]] = {stage["id"]: stage for stage in self.stages}
        self.enabled = bool(self.config.get("enabled", True))
        self.announcement_seconds = float(self.config.get("announcement_seconds", 5.0))
        self._completion_stage_id = next(
            (stage["id"] for stage in self.stages if stage.get("kind") == "completion"),
            self.stages[-1]["id"],
        )
        self._clock = clock or time.monotonic
        self._on_transition = on_transition
        self._on_announce = on_announce
        self._on_complete = on_complete
        self._log = log or (lambda message: None)
        self._lock = threading.RLock()
        self._state = "idle"
        self._armed = False
        self._completed = False
        self._stage_pos = -1
        self._stage_started_at: Optional[float] = None
        self._stage_started_iso = ""
        self._stage_deadline: Optional[float] = None
        self._paused_elapsed: Optional[float] = None
        self._paused_remaining: Optional[float] = None
        self._buffer_interrupted = False
        gate_cfg = self.config.get("questionnaire_gates") or {}
        self.questionnaire_gates_enabled = bool(gate_cfg.get("enabled", False))
        self._questionnaire_gates: List[Dict[str, Any]] = list(gate_cfg.get("gates") or [])
        self._gate: Optional[Dict[str, Any]] = None
        self._gate_pending_pos: Optional[int] = None
        self._resolved_gates: set[str] = set()
        self._transitions: List[Dict[str, Any]] = []

    # ------------------------------------------------------------------
    # Public lifecycle
    # ------------------------------------------------------------------
    def now(self) -> float:
        return float(self._clock())

    def arm(self) -> None:
        """Reset for a new recording session and wait for the EEG stream."""
        with self._lock:
            self._transitions = []
            self._completed = False
            self._stage_pos = -1
            self._stage_started_at = None
            self._stage_started_iso = ""
            self._stage_deadline = None
            self._paused_elapsed = None
            self._paused_remaining = None
            self._buffer_interrupted = False
            self._gate = None
            self._gate_pending_pos = None
            self._resolved_gates = set()
            if not self.enabled:
                self._armed = False
                self._state = "idle"
            else:
                self._armed = True
                self._state = "waiting_for_stream"

    def stream_connected(self, now: Optional[float] = None) -> List[Dict[str, Any]]:
        """Start the 10 s buffer (or restart it after an early drop)."""
        now = self._clock() if now is None else float(now)
        with self._lock:
            if not self._armed or self._state != "waiting_for_stream":
                return []
            events: List[Dict[str, Any]] = []
            if self._stage_pos < 0:
                gate = self._gate_for_next_locked(None, 0)
                if gate is not None:
                    self._open_gate_locked(gate, 0, now)
                else:
                    events.extend(self._enter_stage_locked(0, now))
            elif self.stages[self._stage_pos].get("kind") == "buffer":
                # Buffer was interrupted by a stream drop: restart it cleanly.
                gate = self._gate_for_next_locked(self._stage_pos, 0)
                if gate is not None:
                    self._open_gate_locked(gate, 0, now)
                else:
                    events.extend(self._enter_stage_locked(0, now))
            else:
                self._state = "running"
            self._buffer_interrupted = False
        self._dispatch(events)
        return events

    def stream_disconnected(self, now: Optional[float] = None) -> List[Dict[str, Any]]:
        """Interrupt the stabilization buffer if the stream drops before it ends."""
        now = self._clock() if now is None else float(now)
        events: List[Dict[str, Any]] = []
        with self._lock:
            if self._state == "questionnaire_gate" and self._gate_pending_pos == 0:
                # Pre-session gate before CONNECTED_BUFFER: return to stream wait.
                self._gate = None
                self._gate_pending_pos = None
                self._state = "waiting_for_stream"
                self._buffer_interrupted = True
                return []
            if not self._armed or self._state not in ("running", "user_paused") or self._stage_pos < 0:
                return []
            stage = self.stages[self._stage_pos]
            if stage.get("kind") != "buffer":
                # Timers for slides/driving continue on wall-clock; the existing
                # STREAM_LOST / SIGNAL_GAP markers record the dropout.
                return []
            events.append(self._end_event_locked(stage, now, reason="stream_lost"))
            self._stage_started_at = None
            self._stage_deadline = None
            self._paused_elapsed = None
            self._paused_remaining = None
            self._state = "waiting_for_stream"
            self._buffer_interrupted = True
        self._dispatch(events)
        return events

    def tick(self, now: Optional[float] = None) -> List[Dict[str, Any]]:
        """Advance timed stages using exact scheduled deadlines."""
        now = self._clock() if now is None else float(now)
        events: List[Dict[str, Any]] = []
        completed_now = False
        with self._lock:
            if not self._armed or self._state != "running" or self._stage_pos < 0:
                return []
            guard = 0
            while self._state == "running" and 0 <= self._stage_pos < len(self.stages) and guard < 64:
                guard += 1
                stage = self.stages[self._stage_pos]
                duration = stage.get("duration_s")
                if duration is None:
                    break
                if self._stage_started_at is None:
                    self._stage_started_at = now
                if self._stage_deadline is None:
                    self._stage_deadline = float(self._stage_started_at) + float(duration)
                deadline = float(self._stage_deadline)
                if now < deadline - 1e-9:
                    break
                boundary = deadline
                ended_pos = self._stage_pos
                events.append(self._end_event_locked(stage, boundary, "duration_elapsed"))
                next_pos = self._stage_pos + 1
                if next_pos >= len(self.stages):
                    next_pos = len(self.stages) - 1
                gate = self._gate_for_next_locked(ended_pos, next_pos)
                if gate is not None:
                    self._open_gate_locked(gate, next_pos, boundary)
                    break
                entered = self._enter_stage_locked(next_pos, boundary)
                events.extend(entered)
                if any(item.get("event") == "start" and item.get("kind") == "completion" for item in entered):
                    completed_now = True
                if self._state != "running":
                    break
        self._dispatch(events)
        if completed_now:
            self._fire_complete()
        return events

    def next_deadline(self) -> Optional[float]:
        """Monotonic deadline of the current running stage, if any."""
        with self._lock:
            if self._state == "running" and self._stage_deadline is not None:
                return float(self._stage_deadline)
        return None

    def pause(self, now: Optional[float] = None) -> List[Dict[str, Any]]:
        """Pause a running timed stage without losing elapsed/remaining time."""
        now = self._clock() if now is None else float(now)
        events: List[Dict[str, Any]] = []
        with self._lock:
            if self._state != "running" or self._stage_pos < 0:
                raise ProtocolError("Only a running stage can be paused.")
            stage = self.stages[self._stage_pos]
            duration = stage.get("duration_s")
            if duration is None:
                raise ProtocolError("The current stage has no timed duration to pause.")
            started = self._stage_started_at if self._stage_started_at is not None else now
            elapsed = max(0.0, min(float(duration), now - started))
            remaining = max(0.0, float(duration) - elapsed)
            self._paused_elapsed = elapsed
            self._paused_remaining = remaining
            self._stage_deadline = None
            self._state = "user_paused"
            event = self._stage_event_locked("pause", stage, now, reason="user_pause")
            self._transitions.append(event)
            events.append(event)
        self._dispatch(events)
        return events

    def resume(self, now: Optional[float] = None) -> List[Dict[str, Any]]:
        """Resume a user-paused stage from the exact remaining time."""
        now = self._clock() if now is None else float(now)
        events: List[Dict[str, Any]] = []
        with self._lock:
            if self._state != "user_paused" or self._stage_pos < 0:
                raise ProtocolError("The protocol is not paused by the user.")
            stage = self.stages[self._stage_pos]
            duration = stage.get("duration_s")
            if duration is None:
                raise ProtocolError("The current stage has no timed duration to resume.")
            remaining = self._paused_remaining if self._paused_remaining is not None else 0.0
            remaining = max(0.0, min(float(duration), float(remaining)))
            elapsed = float(duration) - remaining
            self._stage_started_at = now - elapsed
            self._stage_deadline = now + remaining
            self._paused_elapsed = None
            self._paused_remaining = None
            self._state = "running"
            event = self._stage_event_locked("resume", stage, now, reason="user_resume")
            self._transitions.append(event)
            events.append(event)
        self._dispatch(events)
        return events

    def next_stage(self, now: Optional[float] = None) -> List[Dict[str, Any]]:
        """Skip to the next stage immediately (also works across manual gates)."""
        now = self._clock() if now is None else float(now)
        events: List[Dict[str, Any]] = []
        completed_now = False
        with self._lock:
            if not self._armed or self._state not in ("running", "user_paused", "paused") or self._stage_pos < 0:
                raise ProtocolError("There is no active stage to advance.")
            stage = self.stages[self._stage_pos]
            if stage.get("kind") == "completion" or self._state == "completed":
                raise ProtocolError("The protocol is already complete.")
            events.append(self._end_event_locked(stage, now, reason="manual_next"))
            ended_pos = self._stage_pos
            next_pos = self._stage_pos + 1
            if next_pos >= len(self.stages):
                next_pos = len(self.stages) - 1
            gate = self._gate_for_next_locked(ended_pos, next_pos)
            if gate is not None:
                self._open_gate_locked(gate, next_pos, now)
            else:
                entered = self._enter_stage_locked(next_pos, now)
                events.extend(entered)
                if any(item.get("event") == "start" and item.get("kind") == "completion" for item in entered):
                    completed_now = True
        self._dispatch(events)
        if completed_now:
            self._fire_complete()
        return events

    def start_scenario(self, gate: Optional[Any] = None, now: Optional[float] = None) -> List[Dict[str, Any]]:
        """Resume from a manual simulator setup pause."""
        now = self._clock() if now is None else float(now)
        events: List[Dict[str, Any]] = []
        with self._lock:
            if self._state != "paused" or self._stage_pos < 0:
                raise ProtocolError("No manual simulator setup is paused right now.")
            stage = self.stages[self._stage_pos]
            if stage.get("kind") != "setup":
                raise ProtocolError("The current stage is not a manual setup pause.")
            if gate is not None:
                text = str(gate).strip().upper()
                expected_id = stage["id"].upper()
                scenario_number = expected_id.rsplit("_", 1)[-1]
                allowed = {expected_id, scenario_number, f"SCENARIO_{scenario_number}"}
                if text not in allowed:
                    raise ProtocolError(
                        f"Gate mismatch: current setup stage is {stage['id']}, got {gate!r}."
                    )
            events.append(self._end_event_locked(stage, now, reason="scenario_started"))
            next_pos = self._stage_pos + 1
            if next_pos >= len(self.stages):
                next_pos = len(self.stages) - 1
            entered = self._enter_stage_locked(next_pos, now)
            events.extend(entered)
        self._dispatch(events)
        return events

    def continue_after_questionnaire(self, now: Optional[float] = None) -> List[Dict[str, Any]]:
        """Resume the protocol after a questionnaire gate was completed/skipped."""
        now = self._clock() if now is None else float(now)
        events: List[Dict[str, Any]] = []
        completed_now = False
        with self._lock:
            if self._state != "questionnaire_gate" or self._gate is None or self._gate_pending_pos is None:
                raise ProtocolError("No questionnaire gate is active right now.")
            gate = self._gate
            pending_pos = int(self._gate_pending_pos)
            self._resolved_gates.add(str(gate.get("timepoint") or ""))
            self._gate = None
            self._gate_pending_pos = None
            if pending_pos >= len(self.stages):
                pending_pos = len(self.stages) - 1
            entered = self._enter_stage_locked(pending_pos, now)
            events.extend(entered)
            if any(item.get("event") == "start" and item.get("kind") == "completion" for item in entered):
                completed_now = True
        self._dispatch(events)
        if completed_now:
            self._fire_complete()
        return events

    def _gate_for_next_locked(self, ended_pos: Optional[int], next_pos: int) -> Optional[Dict[str, Any]]:
        if not self.questionnaire_gates_enabled or self._gate is not None:
            return None
        if next_pos < 0 or next_pos >= len(self.stages):
            return None
        next_stage = self.stages[next_pos]
        ended_stage = self.stages[ended_pos] if ended_pos is not None and 0 <= ended_pos < len(self.stages) else None
        for gate in self._questionnaire_gates:
            timepoint = str(gate.get("timepoint") or "")
            if not timepoint or timepoint in self._resolved_gates:
                continue
            before_stage = str(gate.get("before_stage") or "")
            if before_stage and before_stage == str(next_stage.get("id") or ""):
                return gate
            condition = str(gate.get("after_driving_condition") or "").upper()
            if condition and ended_stage is not None:
                if ended_stage.get("kind") == "inter_stage_buffer" and ended_pos is not None and ended_pos > 0:
                    previous = self.stages[ended_pos - 1]
                    if (
                        previous.get("kind") == "driving"
                        and str(previous.get("study_condition") or "").upper() == condition
                    ):
                        return gate
                elif (
                    ended_stage.get("kind") == "driving"
                    and next_stage.get("kind") != "inter_stage_buffer"
                    and str(ended_stage.get("study_condition") or "").upper() == condition
                ):
                    return gate
        return None

    def _open_gate_locked(self, gate: Dict[str, Any], next_pos: int, now: float) -> None:
        next_stage = self.stages[next_pos]
        self._gate = {
            "timepoint": str(gate.get("timepoint") or ""),
            "label": str(gate.get("label") or ""),
            "prompt": str(gate.get("prompt") or ""),
            "button_label": str(gate.get("button_label") or "Continue"),
            "next_stage_id": str(next_stage.get("id") or ""),
            "next_stage_index": next_stage.get("stage_index"),
            "opened_at_monotonic": round(float(now), 6),
            "opened_at_iso": _now_iso(),
        }
        self._gate_pending_pos = next_pos
        self._state = "questionnaire_gate"
        self._stage_started_at = None
        self._stage_deadline = None
        self._paused_elapsed = None
        self._paused_remaining = None

    def abort(self, reason: str = "session_ended", now: Optional[float] = None) -> List[Dict[str, Any]]:
        """End the protocol because the session was stopped manually."""
        now = self._clock() if now is None else float(now)
        events: List[Dict[str, Any]] = []
        with self._lock:
            if not self._armed or self._state in ("idle", "aborted", "exited"):
                return []
            if self._completed or self._state == "completed":
                self._state = "completed"
                return []
            if self._state in ("running", "user_paused", "paused") and 0 <= self._stage_pos < len(self.stages):
                stage = self.stages[self._stage_pos]
                events.append(self._end_event_locked(stage, now, reason=reason))
            self._state = "aborted"
            self._armed = False
            self._gate = None
            self._gate_pending_pos = None
            self._stage_started_at = None
            self._stage_deadline = None
            self._paused_elapsed = None
            self._paused_remaining = None
        self._dispatch(events)
        return events

    def exit(self, reason: str = "exit", now: Optional[float] = None) -> List[Dict[str, Any]]:
        """Exit the protocol early; session finalization is handled by the caller."""
        now = self._clock() if now is None else float(now)
        events: List[Dict[str, Any]] = []
        with self._lock:
            if not self._armed or self._state in ("idle", "aborted", "exited"):
                return []
            if self._completed or self._state == "completed":
                self._state = "completed"
                return []
            if self._state in ("running", "user_paused", "paused") and 0 <= self._stage_pos < len(self.stages):
                stage = self.stages[self._stage_pos]
                events.append(self._end_event_locked(stage, now, reason=reason))
            self._state = "exited"
            self._armed = False
            self._gate = None
            self._gate_pending_pos = None
            self._stage_started_at = None
            self._stage_deadline = None
            self._paused_elapsed = None
            self._paused_remaining = None
        self._dispatch(events)
        return events

    # ------------------------------------------------------------------
    # Internal transitions
    # ------------------------------------------------------------------
    def _stage_event_locked(
        self,
        event_type: str,
        stage: Dict[str, Any],
        at: float,
        reason: str = "",
    ) -> Dict[str, Any]:
        return {
            "event": event_type,
            "stage_id": stage["id"],
            "stage_index": stage["stage_index"],
            "segment_label": stage.get("segment_label", ""),
            "kind": stage.get("kind", ""),
            "reason": reason,
            "at_monotonic": round(float(at), 6),
            "timestamp_iso": _now_iso(),
        }

    def _end_event_locked(self, stage: Dict[str, Any], now: float, reason: str) -> Dict[str, Any]:
        event = self._stage_event_locked("end", stage, now, reason=reason)
        self._transitions.append(event)
        return event

    def _enter_stage_locked(self, pos: int, now: float) -> List[Dict[str, Any]]:
        stage = self.stages[pos]
        self._stage_pos = pos
        self._stage_started_at = float(now)
        self._stage_started_iso = _now_iso()
        duration = stage.get("duration_s")
        self._stage_deadline = float(now) + float(duration) if duration is not None else None
        self._paused_elapsed = None
        self._paused_remaining = None
        kind = str(stage.get("kind") or "")
        if kind == "setup":
            self._state = "paused"
        elif kind == "completion":
            self._state = "completed"
            self._completed = True
        else:
            self._state = "running"
        event = self._stage_event_locked("start", stage, now)
        self._transitions.append(event)
        return [event]

    def _dispatch(self, events: Sequence[Dict[str, Any]]) -> None:
        for event in events:
            callback = self._on_transition
            if callback is not None:
                try:
                    callback(event)
                except Exception as exc:  # pragma: no cover - defensive
                    self._log(f"Protocol transition callback failed: {exc}")
            if event.get("event") == "start":
                stage = self.stage_by_id.get(event["stage_id"])
                announce = self._on_announce
                if announce is not None and stage is not None and (
                    str(stage.get("tts") or "").strip()
                    or str(stage.get("tts_audio") or "").strip()
                ):
                    try:
                        announce(stage)
                    except Exception as exc:  # pragma: no cover - defensive
                        self._log(f"Protocol announce callback failed: {exc}")

    def _fire_complete(self) -> None:
        callback = self._on_complete
        if callback is not None:
            try:
                callback()
            except Exception as exc:  # pragma: no cover - defensive
                self._log(f"Protocol completion callback failed: {exc}")

    # ------------------------------------------------------------------
    # Snapshots
    # ------------------------------------------------------------------
    def _stage_for_pos(self, pos: int) -> Optional[Dict[str, Any]]:
        if 0 <= pos < len(self.stages):
            return self.stages[pos]
        return None

    def snapshot(self, now: Optional[float] = None) -> Dict[str, Any]:
        now = self._clock() if now is None else float(now)
        with self._lock:
            state = self._state
            gate = copy.deepcopy(self._gate) if state == "questionnaire_gate" and self._gate else None
            stage = None if gate is not None else self._stage_for_pos(self._stage_pos)
            elapsed = 0.0
            remaining: Optional[float] = None
            duration: Optional[float] = None
            if stage is not None:
                duration = stage.get("duration_s")
                if state == "user_paused":
                    elapsed = float(self._paused_elapsed or 0.0)
                    remaining = None if duration is None else float(self._paused_remaining or 0.0)
                elif state == "running":
                    if self._stage_started_at is not None:
                        elapsed = max(0.0, now - self._stage_started_at)
                    if duration is not None:
                        if self._stage_deadline is not None:
                            remaining = max(0.0, self._stage_deadline - now)
                        else:
                            remaining = max(0.0, float(duration) - elapsed)
                elif state == "waiting_for_stream" and stage.get("kind") == "buffer" and duration is not None:
                    elapsed = 0.0
                    remaining = float(duration)
                elif self._stage_started_at is not None:
                    elapsed = max(0.0, now - self._stage_started_at)
            in_announcement = False
            announcement_remaining = 0.0
            if state in ("running", "user_paused", "paused") and stage is not None and (
                str(stage.get("tts") or "").strip() or str(stage.get("tts_audio") or "").strip()
            ):
                announcement_remaining = max(0.0, self.announcement_seconds - elapsed)
                in_announcement = elapsed < self.announcement_seconds
            active = bool(self._armed) and state in ("waiting_for_stream", "running", "user_paused", "paused", "questionnaire_gate", "completed")
            can_pause = bool(state == "running" and stage is not None and duration is not None)
            can_resume = bool(state == "user_paused" and stage is not None and duration is not None)
            can_next = bool(state in ("running", "user_paused", "paused") and stage is not None)
            can_exit = bool(state in ("waiting_for_stream", "running", "user_paused", "paused", "questionnaire_gate"))
            return {
                "available": True,
                "enabled": self.enabled,
                "state": state,
                "active": active,
                "completed": bool(self._completed),
                "paused_by_user": bool(state == "user_paused"),
                "can_pause": can_pause,
                "can_resume": can_resume,
                "can_next": can_next,
                "can_exit": can_exit,
                "stage_id": stage["id"] if stage else "",
                "stage_index": stage["stage_index"] if stage else None,
                "segment_label": stage.get("segment_label", "") if stage else "",
                "kind": stage.get("kind", "") if stage else "",
                "prompt": stage.get("prompt", "") if stage else "",
                "media": copy.deepcopy(stage.get("media")) if stage else None,
                "button_label": stage.get("button_label", "") if stage else "",
                "manual_gate": bool(stage and stage.get("kind") == "setup"),
                "study_condition": stage.get("study_condition", "") if stage else "",
                "stage_elapsed_s": round(float(elapsed), 3),
                "stage_duration_s": duration,
                "stage_remaining_s": None if remaining is None else round(float(remaining), 3),
                "stage_started_at": self._stage_started_iso if stage else "",
                "announcement_seconds": self.announcement_seconds,
                "announcement_remaining_s": round(float(announcement_remaining), 3),
                "in_announcement": bool(in_announcement),
                "total_stages": int(self.config.get("total_stages", len(self.stages))),
                "questionnaire_gate": gate,
            }

    def transitions(self) -> List[Dict[str, Any]]:
        with self._lock:
            return [dict(item) for item in self._transitions]

    def config_snapshot(self) -> Dict[str, Any]:
        """Public protocol config used by the dashboard/overlay to preload assets."""
        with self._lock:
            return {
                "version": self.config.get("version", 1),
                "enabled": self.enabled,
                "stabilization_seconds": self.config.get("stabilization_seconds", 10),
                "announcement_seconds": self.announcement_seconds,
                "total_stages": self.config.get("total_stages", len(self.stages)),
                "video_muted": bool(self.config.get("video_muted", True)),
                "tts": copy.deepcopy(self.config.get("tts") or {}),
                "signal_check": copy.deepcopy(self.config.get("signal_check") or {}),
                "questionnaire_gates": copy.deepcopy(self.config.get("questionnaire_gates") or {}),
                "stages": [
                    {
                        "id": stage["id"],
                        "stage_index": stage["stage_index"],
                        "segment_label": stage.get("segment_label", ""),
                        "kind": stage.get("kind", ""),
                        "duration_s": stage.get("duration_s"),
                        "prompt": stage.get("prompt", ""),
                        "media": copy.deepcopy(stage.get("media")),
                        "button_label": stage.get("button_label", ""),
                        "study_condition": stage.get("study_condition", ""),
                    }
                    for stage in self.stages
                ],
            }


__all__ = [
    "DEFAULT_PROTOCOL_CONFIG_PATH",
    "ProtocolError",
    "ProtocolStateMachine",
    "load_protocol_config",
]
