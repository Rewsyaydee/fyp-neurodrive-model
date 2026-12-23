"""Tests for the preflight signal-quality gate."""

from __future__ import annotations

import unittest

from neurodrive.signal_gate import SignalGate


def good_quality(channels: int = 4) -> dict:
    return {
        "bad_channels": [],
        "artifact_flag": 0,
        "valid_channel_count": channels,
        "quality_score": 100.0,
    }


def bad_quality(*channels: str, valid: int = 2, score: float = 75.0) -> dict:
    return {
        "bad_channels": list(channels),
        "artifact_flag": 1,
        "valid_channel_count": valid,
        "quality_score": score,
    }


class SignalGateTests(unittest.TestCase):
    def test_disabled_gate_passes_immediately(self) -> None:
        gate = SignalGate(enabled=False)
        snap = gate.snapshot(now=1.0)
        self.assertTrue(snap["passed"])
        self.assertEqual(snap["status"], "disabled")

    def test_requires_continuous_good_seconds(self) -> None:
        gate = SignalGate(required_good_seconds=5.0, max_wait_seconds=30.0)
        now = 100.0
        snap = gate.update(bad_quality("AF7", "TP10"), now)
        self.assertFalse(snap["passed"])
        self.assertEqual(snap["bad_channels"], ["AF7", "TP10"])
        self.assertEqual(snap["good_seconds"], 0.0)

        # 1 s of clean signal in 0.25 s feature updates.
        for _ in range(4):
            now += 0.25
            snap = gate.update(good_quality(), now)
        self.assertFalse(snap["passed"])
        self.assertAlmostEqual(snap["good_seconds"], 1.0, places=2)

        # A single bad update resets the streak.
        now += 0.25
        snap = gate.update(bad_quality("AF7"), now)
        self.assertEqual(snap["good_seconds"], 0.0)
        self.assertFalse(snap["passed"])

        for _ in range(20):
            now += 0.25
            snap = gate.update(good_quality(), now)
        self.assertTrue(snap["passed"])
        self.assertEqual(snap["status"], "ready")
        self.assertAlmostEqual(snap["good_seconds"], 5.0, places=2)

    def test_timeout_and_override(self) -> None:
        gate = SignalGate(required_good_seconds=5.0, max_wait_seconds=3.0)
        snap = gate.update(bad_quality("TP10"), now=10.0)
        snap = gate.update(bad_quality("TP10"), now=13.1)
        self.assertFalse(snap["passed"])
        self.assertTrue(snap["timed_out"])
        snap = gate.override(now=14.0)
        self.assertTrue(snap["passed"])
        self.assertTrue(snap["overridden"])
        self.assertEqual(snap["status"], "overridden")

    def test_min_valid_fraction(self) -> None:
        gate = SignalGate(min_valid_fraction=0.75, required_good_seconds=1.0)
        start = 50.0
        snap = gate.update(good_quality(channels=3), start)
        self.assertFalse(snap["passed"])
        snap = gate.update(good_quality(channels=3), start + 0.5)
        self.assertFalse(snap["passed"])
        snap = gate.update(good_quality(channels=3), start + 1.0)
        self.assertTrue(snap["passed"])
        self.assertEqual(snap["required_channels"], 3)

    def test_long_pause_does_not_count_as_clean_time(self) -> None:
        gate = SignalGate(required_good_seconds=5.0)
        gate.update(good_quality(), 1.0)
        snap = gate.update(good_quality(), 20.0)
        self.assertLessEqual(snap["good_seconds"], 1.0)
        self.assertFalse(snap["passed"])


if __name__ == "__main__":
    unittest.main()
