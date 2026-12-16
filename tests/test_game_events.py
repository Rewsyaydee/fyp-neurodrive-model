"""Tests for the driving-event detector used by the game event bridge."""

from __future__ import annotations

import csv
import tempfile
import unittest
from pathlib import Path

from tools.game_event_bridge import (
    ControlWriter,
    EventDetector,
    WheelSample,
    _normalise_pedal,
)

DETECTOR_CONFIG = {
    "hard_brake_pct": 85,
    "hard_brake_release_pct": 40,
    "hard_brake_hold_ms": 150,
    "steer_min_abs": 0.35,
    "steer_neutral_abs": 0.15,
    "steer_reversal_window_ms": 1200,
    "throttle_high_pct": 55,
    "throttle_drop_points": 40,
    "throttle_drop_window_ms": 300,
}
COOLDOWNS = {"hard_brake": 1500, "steer_reversal": 1000, "throttle_drop": 1500}

RATE_HZ = 50.0
STEP = 1.0 / RATE_HZ


def sample(
    t: float,
    steer: float = 0.0,
    throttle: float = 40.0,
    brake: float = 0.0,
) -> WheelSample:
    return WheelSample(
        monotonic=t,
        steer_raw=steer,
        steer_deg=steer * 450.0,
        throttle_raw=throttle / 100.0 * 2.0 - 1.0,
        throttle_pct=throttle,
        brake_raw=brake / 100.0 * 2.0 - 1.0,
        brake_pct=brake,
    )


def run(detector: EventDetector, duration: float, **kwargs) -> list:
    events = []
    steps = int(duration * RATE_HZ)
    for index in range(steps):
        events.extend(detector.feed(sample(index * STEP, **kwargs)))
    return events


class EventDetectorTests(unittest.TestCase):
    def setUp(self) -> None:
        self.detector = EventDetector(DETECTOR_CONFIG, COOLDOWNS)

    def test_normalise_pedal_auto_range(self) -> None:
        self.assertAlmostEqual(_normalise_pedal(-1.0, False), 0.0)
        self.assertAlmostEqual(_normalise_pedal(1.0, False), 100.0)
        self.assertAlmostEqual(_normalise_pedal(-1.0, True), 100.0)

    def test_hard_brake_requires_hold_time(self) -> None:
        # 100 ms is shorter than the 150 ms hold requirement.
        short = EventDetector(DETECTOR_CONFIG, COOLDOWNS)
        events = run(short, 0.1, brake=95.0)
        self.assertEqual(events, [])

        events = run(self.detector, 1.0, brake=95.0)
        self.assertEqual([event.name for event in events], ["HARD_BRAKE"])
        self.assertIn("brake=95%", events[0].note)

    def test_hard_brake_does_not_repeat_while_held(self) -> None:
        events = run(self.detector, 5.0, brake=95.0)
        self.assertEqual(len(events), 1)

    def test_hard_brake_rearms_after_release_and_cooldown(self) -> None:
        t = 0.0
        events = []
        for _ in range(int(0.3 * RATE_HZ)):
            events.extend(self.detector.feed(sample(t, brake=95.0)))
            t += STEP
        for _ in range(int(2.0 * RATE_HZ)):
            events.extend(self.detector.feed(sample(t, brake=5.0)))
            t += STEP
        for _ in range(int(0.3 * RATE_HZ)):
            events.extend(self.detector.feed(sample(t, brake=95.0)))
            t += STEP
        self.assertEqual(
            [event.name for event in events], ["HARD_BRAKE", "HARD_BRAKE"]
        )

    def test_steer_reversal_requires_crossing_neutral(self) -> None:
        # Build: 0.3 s right, 0.1 s neutral, 0.3 s left.
        t = 0.0
        events = []
        for _ in range(int(0.3 * RATE_HZ)):
            events.extend(self.detector.feed(sample(t, steer=0.5)))
            t += STEP
        for _ in range(int(0.1 * RATE_HZ)):
            events.extend(self.detector.feed(sample(t, steer=0.0)))
            t += STEP
        for _ in range(int(0.3 * RATE_HZ)):
            events.extend(self.detector.feed(sample(t, steer=-0.5)))
            t += STEP
        self.assertEqual([event.name for event in events], ["STEER_REVERSAL"])

    def test_steer_reversal_ignored_without_neutral(self) -> None:
        t = 0.0
        events = []
        for _ in range(int(0.3 * RATE_HZ)):
            events.extend(self.detector.feed(sample(t, steer=0.5)))
            t += STEP
        for _ in range(int(0.3 * RATE_HZ)):
            events.extend(self.detector.feed(sample(t, steer=-0.5)))
            t += STEP
        self.assertEqual(events, [])

    def test_steer_reversal_cooldown_blocks_spam(self) -> None:
        t = 0.0
        events = []
        sequence = [0.5, -0.5, 0.5]
        for side in sequence:
            for _ in range(int(0.2 * RATE_HZ)):
                events.extend(self.detector.feed(sample(t, steer=side)))
                t += STEP
            for _ in range(int(0.05 * RATE_HZ)):
                events.extend(self.detector.feed(sample(t, steer=0.0)))
                t += STEP
        self.assertEqual(len(events), 1)

    def test_throttle_drop(self) -> None:
        t = 0.0
        events = []
        for _ in range(int(0.4 * RATE_HZ)):
            events.extend(self.detector.feed(sample(t, throttle=90.0)))
            t += STEP
        for _ in range(int(0.2 * RATE_HZ)):
            events.extend(self.detector.feed(sample(t, throttle=30.0)))
            t += STEP
        self.assertEqual([event.name for event in events], ["THROTTLE_DROP"])

    def test_steady_inputs_do_not_trigger(self) -> None:
        events = run(self.detector, 3.0, steer=0.1, throttle=30.0, brake=10.0)
        self.assertEqual(events, [])


class ControlWriterTests(unittest.TestCase):
    def test_writes_continuous_telemetry(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            writer = ControlWriter(Path(tmp), flush_interval_s=0.2)
            writer.ensure_session("P01_S01")
            sample = WheelSample(
                monotonic=1.0,
                steer_raw=0.25,
                steer_deg=112.5,
                throttle_raw=0.5,
                throttle_pct=75.0,
                brake_raw=-0.5,
                brake_pct=25.0,
                clutch_raw=0.0,
                clutch_pct=50.0,
                buttons="3",
            )
            writer.write(sample, "P01_S01", "G29")
            writer.close()
            path = Path(tmp) / "P01_S01_telemetry.csv"
            with path.open("r", encoding="utf-8", newline="") as handle:
                rows = list(csv.DictReader(handle))
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["session_id"], "P01_S01")
        self.assertEqual(rows[0]["source"], "G29")
        self.assertEqual(rows[0]["steering_deg_est"], "112.500")
        self.assertEqual(rows[0]["throttle_pct"], "75.000")
        self.assertEqual(rows[0]["brake_pct"], "25.000")
        self.assertEqual(rows[0]["clutch_pct"], "50.000")
        self.assertEqual(rows[0]["buttons"], "3")


if __name__ == "__main__":
    unittest.main()
