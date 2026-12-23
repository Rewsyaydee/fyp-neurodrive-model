"""Pre-flight signal-quality gate for live EEG data collection.

The protocol should not start its timed recording sequence while electrodes are
loose, flat, saturated, or dominated by movement artifact. This small, pure
state object accumulates continuous good-signal time before allowing the
protocol to start, while exposing progress and bad-channel names for the UI.
"""

from __future__ import annotations

import math
from typing import Any, Dict, Optional


class SignalGate:
    """Track continuous clean-signal time before auto-starting the protocol."""

    def __init__(
        self,
        *,
        enabled: bool = True,
        required_good_seconds: float = 5.0,
        max_wait_seconds: float = 30.0,
        min_valid_fraction: float = 1.0,
        channel_count: int = 4,
    ) -> None:
        self.enabled = bool(enabled)
        try:
            self.required_good_seconds = max(0.0, float(required_good_seconds))
        except (TypeError, ValueError):
            self.required_good_seconds = 5.0
        try:
            self.max_wait_seconds = max(0.0, float(max_wait_seconds))
        except (TypeError, ValueError):
            self.max_wait_seconds = 30.0
        try:
            self.min_valid_fraction = max(0.0, min(1.0, float(min_valid_fraction)))
        except (TypeError, ValueError):
            self.min_valid_fraction = 1.0
        self.channel_count = max(1, int(channel_count or 4))
        self.reset()

    def reset(self, now: Optional[float] = None) -> None:
        self.started_at: Optional[float] = None if now is None else float(now)
        self.last_update_at: Optional[float] = None if now is None else float(now)
        self.good_seconds = 0.0
        self.last_bad_channels: list[str] = []
        self.last_quality_score: Optional[float] = None
        self.last_valid_channel_count: int = 0
        self.overridden = False
        self.passed = not self.enabled
        self.evaluations = 0

    @property
    def required_channels(self) -> int:
        if self.min_valid_fraction <= 0:
            return 1
        return max(
            1,
            min(
                self.channel_count,
                int(math.ceil(self.channel_count * self.min_valid_fraction)),
            ),
        )

    @property
    def status(self) -> str:
        if not self.enabled:
            return "disabled"
        if self.overridden:
            return "overridden"
        if self.passed:
            return "ready"
        return "checking"

    def update(self, quality: Optional[Dict[str, Any]], now: float) -> Dict[str, Any]:
        """Update the gate with one epoch quality result and return its snapshot."""
        current = float(now)
        if self.started_at is None:
            self.started_at = current
        if not self.enabled:
            self.last_update_at = current
            return self.snapshot(now=current)
        if self.passed:
            self.last_update_at = current
            return self.snapshot(now=current)

        dt = 0.0
        if self.last_update_at is not None:
            dt = max(0.0, current - self.last_update_at)
            # Guard against a long sleep/thread stall being counted as clean time.
            dt = min(dt, 1.0)
        self.last_update_at = current
        self.evaluations += 1

        payload = quality if isinstance(quality, dict) else {}
        raw_bad = payload.get("bad_channels") or []
        if isinstance(raw_bad, list):
            self.last_bad_channels = [str(name) for name in raw_bad]
        elif isinstance(raw_bad, str):
            self.last_bad_channels = [part.strip() for part in raw_bad.split(";") if part.strip()]
        else:
            self.last_bad_channels = []

        valid_channels = payload.get("valid_channel_count")
        if valid_channels is None:
            valid_channels = self.channel_count - len(self.last_bad_channels)
        try:
            self.last_valid_channel_count = max(0, int(valid_channels))
        except (TypeError, ValueError):
            self.last_valid_channel_count = 0
        try:
            score = payload.get("quality_score")
            self.last_quality_score = None if score is None else float(score)
        except (TypeError, ValueError):
            self.last_quality_score = None

        if payload:
            artifact_flag = bool(payload.get("artifact_flag"))
            good = (
                not artifact_flag
                and self.last_valid_channel_count >= self.required_channels
            )
        else:
            good = False
        if good:
            self.good_seconds = min(self.required_good_seconds, self.good_seconds + dt)
            if self.good_seconds >= self.required_good_seconds:
                self.passed = True
        else:
            self.good_seconds = 0.0
        return self.snapshot(now=current)

    def override(self, now: Optional[float] = None) -> Dict[str, Any]:
        current = self.last_update_at if now is None else float(now)
        if current is None:
            current = 0.0
        if self.started_at is None:
            self.started_at = current
        self.overridden = True
        self.passed = True
        self.last_update_at = current
        return self.snapshot(now=current)

    def snapshot(self, now: Optional[float] = None) -> Dict[str, Any]:
        if now is None:
            if self.last_update_at is not None:
                now = self.last_update_at
            elif self.started_at is not None:
                now = self.started_at
            else:
                now = 0.0
        current = float(now)
        waited = 0.0
        if self.started_at is not None:
            waited = max(0.0, current - self.started_at)
        required = self.required_good_seconds
        progress = 100.0 if (self.passed or required <= 0) else (
            max(0.0, min(100.0, (self.good_seconds / required) * 100.0))
            if required > 0
            else 100.0
        )
        timed_out = bool(
            self.enabled
            and not self.passed
            and self.max_wait_seconds > 0
            and waited >= self.max_wait_seconds
        )
        return {
            "enabled": self.enabled,
            "started": self.started_at is not None,
            "status": self.status,
            "passed": bool(self.passed),
            "overridden": bool(self.overridden),
            "timed_out": timed_out,
            "required_good_seconds": round(required, 2),
            "good_seconds": round(min(self.good_seconds, required), 2),
            "progress_pct": round(progress, 1),
            "waited_seconds": round(waited, 2),
            "max_wait_seconds": round(self.max_wait_seconds, 2),
            "min_valid_fraction": self.min_valid_fraction,
            "required_channels": self.required_channels,
            "channel_count": self.channel_count,
            "valid_channel_count": self.last_valid_channel_count,
            "bad_channels": list(self.last_bad_channels),
            "quality_score": self.last_quality_score,
            "evaluations": self.evaluations,
        }
