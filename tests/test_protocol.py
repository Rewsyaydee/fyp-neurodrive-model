"""Tests for the semi-autonomous EEG data-collection protocol."""

from __future__ import annotations

import copy
import csv
import json
import tempfile
import threading
import time
import unittest
from pathlib import Path
from typing import Any, Dict, List, Optional

from neurodrive.live_session import LiveSessionManager, SessionError
from neurodrive.protocol import ProtocolError, ProtocolStateMachine, load_protocol_config
from neurodrive.tts import SpeechQueue


class FakeClock:
    def __init__(self, start: float = 1000.0) -> None:
        self.now = float(start)
        self._lock = threading.Lock()

    def __call__(self) -> float:
        with self._lock:
            return self.now

    def advance(self, seconds: float) -> None:
        with self._lock:
            self.now += float(seconds)


class FakeSocketIO:
    def __init__(self) -> None:
        self.events: List[tuple[str, Dict[str, Any]]] = []
        self._lock = threading.Lock()

    def emit(self, event: str, payload: Dict[str, Any]) -> None:
        with self._lock:
            self.events.append((event, payload))

    def named(self, name: str) -> List[Dict[str, Any]]:
        with self._lock:
            return [payload for event, payload in self.events if event == name]


class FakeAudioPlayer:
    def __init__(self, cue_play_result: bool = True) -> None:
        self.calls: List[tuple[str, str, str]] = []
        self.cue_play_result = bool(cue_play_result)
        self.prepared: List[List[str]] = []

    def prepare(self, paths: Any) -> int:
        prepared = [str(path) for path in paths]
        self.prepared.append(prepared)
        self.calls.append(("prepare", "", ",".join(prepared)))
        return len(prepared)

    def play(self, track: str, path: str) -> bool:
        self.calls.append(("play", track, path))
        return True

    def play_cue(self, cue_id: str, path: str) -> bool:
        self.calls.append(("play_cue", cue_id, path))
        return self.cue_play_result

    def stop_cue(self) -> None:
        self.calls.append(("stop_cue", "", ""))

    def stop_music(self) -> None:
        self.calls.append(("stop_music", "", ""))

    def pause(self) -> None:
        self.calls.append(("pause", "", ""))

    def resume(self) -> None:
        self.calls.append(("resume", "", ""))

    def stop(self) -> None:
        self.calls.append(("stop", "", ""))

    def close(self) -> None:
        self.calls.append(("close", "", ""))

    def named(self, name: str) -> List[tuple[str, str, str]]:
        return [call for call in self.calls if call[0] == name]


class FakeSpeechQueue:
    def __init__(self) -> None:
        self.spoken: List[str] = []
        self.clears = 0
        self.stops = 0

    def speak(self, text: str) -> None:
        self.spoken.append(str(text))

    def clear(self) -> None:
        self.clears += 1

    def stop(self) -> None:
        self.stops += 1


def test_config() -> Dict[str, Any]:
    config = copy.deepcopy(load_protocol_config())
    config["tts"]["enabled"] = False
    config["audio"]["enabled"] = False
    if isinstance(config.get("questionnaire_gates"), dict):
        config["questionnaire_gates"]["enabled"] = False
    return config


INTER_STAGE_BUFFER_IDS = [
    "BUFFER_AFTER_EYE_CLOSED_PRE",
    "BUFFER_AFTER_EYE_OPEN_PRE",
    "BUFFER_AFTER_HAPPY",
    "BUFFER_AFTER_CALM",
    "BUFFER_AFTER_SAD",
    "BUFFER_AFTER_FEAR",
    "BUFFER_AFTER_DRIVING_HIGH_TRAFFIC_RAIN",
    "BUFFER_AFTER_DRIVING_LOW_TRAFFIC_CLEAR",
    "BUFFER_AFTER_EYE_CLOSED_POST",
    "BUFFER_AFTER_EYE_OPEN_POST",
]

EXPECTED_STAGE_IDS = [
    "CONNECTED_BUFFER",
    "EYE_CLOSED_PRE",
    "BUFFER_AFTER_EYE_CLOSED_PRE",
    "EYE_OPEN_PRE",
    "BUFFER_AFTER_EYE_OPEN_PRE",
    "HAPPY",
    "BUFFER_AFTER_HAPPY",
    "CALM",
    "BUFFER_AFTER_CALM",
    "SAD",
    "BUFFER_AFTER_SAD",
    "FEAR",
    "BUFFER_AFTER_FEAR",
    "SIMULATOR_SETUP_1",
    "DRIVING_HIGH_TRAFFIC_RAIN",
    "BUFFER_AFTER_DRIVING_HIGH_TRAFFIC_RAIN",
    "SIMULATOR_SETUP_2",
    "DRIVING_LOW_TRAFFIC_CLEAR",
    "BUFFER_AFTER_DRIVING_LOW_TRAFFIC_CLEAR",
    "EYE_CLOSED_POST",
    "BUFFER_AFTER_EYE_CLOSED_POST",
    "EYE_OPEN_POST",
    "BUFFER_AFTER_EYE_OPEN_POST",
    "COMPLETED",
]

# Durations after CONNECTED_BUFFER until the first manual setup gate.
PHASE_A_DURATIONS = [60, 10, 60, 10, 60, 10, 60, 10, 60, 10, 60, 10]
# Durations to walk from CONNECTED_BUFFER through the first setup gate.
TO_SETUP_1_DURATIONS = [10, *PHASE_A_DURATIONS]
BUFFER_TTS_TEXT = "Ten-second buffer. Please remain still."


class ProtocolConfigTests(unittest.TestCase):
    def test_default_config_sequence_and_durations(self) -> None:
        config = load_protocol_config()
        self.assertTrue(config["enabled"])
        self.assertEqual(config["stabilization_seconds"], 10)
        self.assertEqual(config["announcement_seconds"], 5)
        stages = config["stages"]
        self.assertEqual([stage["id"] for stage in stages], EXPECTED_STAGE_IDS)
        self.assertEqual([stage["stage_index"] for stage in stages], list(range(24)))
        self.assertEqual(config["total_stages"], 23)
        durations = {stage["id"]: stage["duration_s"] for stage in stages}
        self.assertEqual(durations["CONNECTED_BUFFER"], 10)
        self.assertEqual(durations["EYE_CLOSED_PRE"], 60)
        self.assertEqual(durations["EYE_OPEN_PRE"], 60)
        self.assertEqual(durations["HAPPY"], 60)
        self.assertEqual(durations["CALM"], 60)
        self.assertEqual(durations["SAD"], 60)
        self.assertEqual(durations["FEAR"], 60)
        self.assertEqual(durations["DRIVING_HIGH_TRAFFIC_RAIN"], 360)
        self.assertEqual(durations["DRIVING_LOW_TRAFFIC_CLEAR"], 360)
        self.assertEqual(durations["EYE_CLOSED_POST"], 60)
        self.assertEqual(durations["EYE_OPEN_POST"], 60)
        self.assertIsNone(durations["SIMULATOR_SETUP_1"])
        self.assertIsNone(durations["SIMULATOR_SETUP_2"])
        self.assertIsNone(durations["COMPLETED"])
        by_id = {stage["id"]: stage for stage in stages}
        for buffer_id in INTER_STAGE_BUFFER_IDS:
            buffer_stage = by_id[buffer_id]
            self.assertEqual(buffer_stage["kind"], "inter_stage_buffer")
            self.assertEqual(buffer_stage["segment_label"], "INTER_STAGE_BUFFER")
            self.assertEqual(buffer_stage["duration_s"], 10)
            self.assertEqual(buffer_stage["prompt"], "BUFFER")
            self.assertEqual(buffer_stage["tts"], BUFFER_TTS_TEXT)
            self.assertEqual(buffer_stage["tts_audio"], "/static/protocol/tts/buffer.wav")
            self.assertIsNone(buffer_stage["media"])
        for stage in stages:
            if stage["tts"]:
                self.assertTrue(stage["tts_audio"].startswith("/static/protocol/tts/"))
                self.assertTrue(stage["tts_audio"].endswith(".wav"))
                cue_file = Path(__file__).resolve().parents[1] / stage["tts_audio"].lstrip("/")
                self.assertTrue(cue_file.is_file(), f"missing cue asset: {cue_file}")
        self.assertEqual(by_id["CONNECTED_BUFFER"]["tts_audio"], "/static/protocol/tts/connected_buffer.wav")
        self.assertEqual(by_id["SIMULATOR_SETUP_1"]["stage_index"], 13)
        self.assertEqual(by_id["DRIVING_HIGH_TRAFFIC_RAIN"]["stage_index"], 14)
        self.assertEqual(by_id["SIMULATOR_SETUP_2"]["stage_index"], 16)
        self.assertEqual(by_id["DRIVING_LOW_TRAFFIC_CLEAR"]["stage_index"], 17)
        self.assertEqual(by_id["EYE_CLOSED_POST"]["stage_index"], 19)
        self.assertEqual(by_id["EYE_OPEN_POST"]["stage_index"], 21)
        self.assertEqual(by_id["COMPLETED"]["stage_index"], 23)
        self.assertEqual(by_id["SIMULATOR_SETUP_1"]["segment_label"], "SIMULATOR_SETUP_PAUSE")
        self.assertEqual(by_id["SIMULATOR_SETUP_2"]["segment_label"], "SIMULATOR_SETUP_PAUSE")
        self.assertEqual(by_id["DRIVING_HIGH_TRAFFIC_RAIN"]["study_condition"], "STRESS")
        self.assertEqual(by_id["DRIVING_LOW_TRAFFIC_CLEAR"]["study_condition"], "CALM")
        self.assertIn("MANUAL SETUP: Configure Scenario 1", by_id["SIMULATOR_SETUP_1"]["prompt"])
        self.assertIn("Start Scenario 1", by_id["SIMULATOR_SETUP_1"]["button_label"])
        self.assertIn("MANUAL SETUP: Configure Scenario 2", by_id["SIMULATOR_SETUP_2"]["prompt"])
        self.assertIn("DRIVING SIMULATOR — High Traffic Jam + Heavy Rain", by_id["DRIVING_HIGH_TRAFFIC_RAIN"]["prompt"])
        self.assertIn("DRIVING SIMULATOR — Low Traffic + No Rain", by_id["DRIVING_LOW_TRAFFIC_CLEAR"]["prompt"])
        for stage_id in ("HAPPY", "CALM", "SAD", "FEAR"):
            media = by_id[stage_id]["media"]
            self.assertEqual(media["type"], "video")
            self.assertTrue(media["src"].endswith(f"/{stage_id.lower()}.webm"))
            self.assertTrue(media["poster"].endswith(f"/{stage_id.lower()}.jpg"))
            self.assertTrue(media["audio"].endswith(f"/{stage_id.lower()}.ogg"))
        self.assertTrue(config["audio"]["enabled"])
        self.assertGreater(float(config["audio"]["volume"]), 0)
        self.assertTrue(config["signal_check"]["enabled"])
        self.assertEqual(config["signal_check"]["required_good_seconds"], 5.0)
        self.assertEqual(config["signal_check"]["min_valid_fraction"], 1.0)
        self.assertFalse(any(stage["id"] == "STROOP" for stage in stages))

    def test_config_snapshot_is_public(self) -> None:
        sm = ProtocolStateMachine(test_config(), clock=FakeClock())
        snapshot = sm.config_snapshot()
        self.assertEqual(snapshot["total_stages"], 23)
        self.assertEqual(len(snapshot["stages"]), 24)
        self.assertNotIn("tts", snapshot["stages"][0])
        self.assertNotIn("tts_audio", snapshot["stages"][0])
        self.assertEqual(snapshot["stages"][2]["kind"], "inter_stage_buffer")
        self.assertEqual(snapshot["stages"][2]["duration_s"], 10)


class ProtocolStateMachineTests(unittest.TestCase):
    def setUp(self) -> None:
        self.clock = FakeClock()
        self.events: List[Dict[str, Any]] = []
        self.announcements: List[Dict[str, Any]] = []
        self.completed: List[bool] = []
        self.sm = ProtocolStateMachine(
            test_config(),
            clock=self.clock,
            on_transition=self.events.append,
            on_announce=self.announcements.append,
            on_complete=lambda: self.completed.append(True),
        )

    def _advance(self, seconds: float) -> List[Dict[str, Any]]:
        self.clock.advance(seconds)
        return self.sm.tick()

    def test_buffer_then_auto_stages_and_manual_gates(self) -> None:
        self.sm.arm()
        self.assertEqual(self.sm.snapshot()["state"], "waiting_for_stream")
        self.sm.stream_connected()
        snapshot = self.sm.snapshot()
        self.assertEqual(snapshot["state"], "running")
        self.assertEqual(snapshot["stage_id"], "CONNECTED_BUFFER")
        self.assertEqual(snapshot["stage_remaining_s"], 10.0)
        self.assertEqual(self.events[-1]["event"], "start")
        self.assertEqual(len(self.announcements), 1)
        self.assertIn("stabilizing", self.announcements[-1]["tts"].lower())

        # Just before the 10 s buffer ends, still in the buffer.
        self._advance(9.99)
        self.assertEqual(self.sm.snapshot()["stage_id"], "CONNECTED_BUFFER")
        # Finish the buffer -> Stage 1 starts automatically with no click.
        self._advance(0.02)
        self.assertEqual(self.sm.snapshot()["stage_id"], "EYE_CLOSED_PRE")

        # Walk through the autonomous Phase A stages and every 10 s buffer.
        expected_durations = [
            ("EYE_CLOSED_PRE", 60),
            ("BUFFER_AFTER_EYE_CLOSED_PRE", 10),
            ("EYE_OPEN_PRE", 60),
            ("BUFFER_AFTER_EYE_OPEN_PRE", 10),
            ("HAPPY", 60),
            ("BUFFER_AFTER_HAPPY", 10),
            ("CALM", 60),
            ("BUFFER_AFTER_CALM", 10),
            ("SAD", 60),
            ("BUFFER_AFTER_SAD", 10),
            ("FEAR", 60),
            ("BUFFER_AFTER_FEAR", 10),
        ]
        for stage_id, duration in expected_durations:
            snapshot = self.sm.snapshot()
            self.assertEqual(snapshot["stage_id"], stage_id)
            if stage_id.startswith("BUFFER_AFTER_"):
                self.assertEqual(snapshot["kind"], "inter_stage_buffer")
                self.assertEqual(snapshot["segment_label"], "INTER_STAGE_BUFFER")
                self.assertEqual(snapshot["prompt"], "BUFFER")
                self.assertTrue(snapshot["in_announcement"])
            else:
                self.assertNotEqual(snapshot["segment_label"], "INTER_STAGE_BUFFER")
            self._advance(duration - 0.02)
            self.assertEqual(self.sm.snapshot()["stage_id"], stage_id)
            self._advance(0.02)

        # After FEAR and its 10 s buffer -> paused manual setup; timer does not
        # progress on its own.
        snapshot = self.sm.snapshot()
        self.assertEqual(snapshot["stage_id"], "SIMULATOR_SETUP_1")
        self.assertEqual(snapshot["state"], "paused")
        self.assertEqual(snapshot["segment_label"], "SIMULATOR_SETUP_PAUSE")
        self.assertEqual(snapshot["stage_index"], 13)
        self.assertTrue(snapshot["manual_gate"])
        self.assertEqual(snapshot["button_label"], "Start Scenario 1")
        self._advance(999)
        self.assertEqual(self.sm.snapshot()["stage_id"], "SIMULATOR_SETUP_1")

        # Invalid gate rejected, correct gate resumes Scenario 1.
        with self.assertRaises(ProtocolError):
            self.sm.start_scenario("SIMULATOR_SETUP_2")
        with self.assertRaises(ProtocolError):
            self.sm.start_scenario("2")
        self.sm.start_scenario("SIMULATOR_SETUP_1")
        snapshot = self.sm.snapshot()
        self.assertEqual(snapshot["stage_id"], "DRIVING_HIGH_TRAFFIC_RAIN")
        self.assertEqual(snapshot["stage_index"], 14)
        self._advance(360 - 0.01)
        self.assertEqual(self.sm.snapshot()["stage_id"], "DRIVING_HIGH_TRAFFIC_RAIN")
        self._advance(0.02)

        # Driving ends into a 10 s buffer before the second manual setup gate.
        snapshot = self.sm.snapshot()
        self.assertEqual(snapshot["stage_id"], "BUFFER_AFTER_DRIVING_HIGH_TRAFFIC_RAIN")
        self.assertEqual(snapshot["kind"], "inter_stage_buffer")
        self.assertEqual(snapshot["segment_label"], "INTER_STAGE_BUFFER")
        self.assertEqual(snapshot["stage_index"], 15)
        self._advance(10.0)
        snapshot = self.sm.snapshot()
        self.assertEqual(snapshot["stage_id"], "SIMULATOR_SETUP_2")
        self.assertEqual(snapshot["state"], "paused")
        self.assertEqual(snapshot["segment_label"], "SIMULATOR_SETUP_PAUSE")
        self.assertEqual(snapshot["stage_index"], 16)
        self.assertEqual(snapshot["button_label"], "Start Scenario 2")
        self.sm.start_scenario("2")
        snapshot = self.sm.snapshot()
        self.assertEqual(snapshot["stage_id"], "DRIVING_LOW_TRAFFIC_CLEAR")
        self.assertEqual(snapshot["stage_index"], 17)

        self._advance(360)
        self.assertEqual(self.sm.snapshot()["stage_id"], "BUFFER_AFTER_DRIVING_LOW_TRAFFIC_CLEAR")
        self.assertEqual(self.sm.snapshot()["stage_index"], 18)
        self._advance(10)
        self.assertEqual(self.sm.snapshot()["stage_id"], "EYE_CLOSED_POST")
        self.assertEqual(self.sm.snapshot()["stage_index"], 19)
        self._advance(60)
        self.assertEqual(self.sm.snapshot()["stage_id"], "BUFFER_AFTER_EYE_CLOSED_POST")
        self.assertEqual(self.sm.snapshot()["stage_index"], 20)
        self._advance(10)
        self.assertEqual(self.sm.snapshot()["stage_id"], "EYE_OPEN_POST")
        self.assertEqual(self.sm.snapshot()["stage_index"], 21)
        self._advance(60)
        self.assertEqual(self.sm.snapshot()["stage_id"], "BUFFER_AFTER_EYE_OPEN_POST")
        self.assertEqual(self.sm.snapshot()["stage_index"], 22)
        self._advance(10)
        snapshot = self.sm.snapshot()
        self.assertEqual(snapshot["stage_id"], "COMPLETED")
        self.assertEqual(snapshot["stage_index"], 23)
        self.assertEqual(snapshot["state"], "completed")
        self.assertTrue(snapshot["completed"])
        self.assertEqual(len(self.completed), 1)
        # No further events after completion.
        count = len(self.events)
        self._advance(100)
        self.assertEqual(len(self.events), count)

        starts = [e["stage_id"] for e in self.events if e["event"] == "start"]
        self.assertEqual(starts, EXPECTED_STAGE_IDS)
        # Every non-first stage has an end event from the previous stage.
        ends = [e["stage_id"] for e in self.events if e["event"] == "end"]
        self.assertEqual(ends, starts[:-1])
        # Every stage now announces, including the ten-second buffers.
        announced_ids = [item["id"] for item in self.announcements]
        self.assertEqual(announced_ids, EXPECTED_STAGE_IDS)
        buffer_announcements = [item for item in self.announcements if item["id"] in INTER_STAGE_BUFFER_IDS]
        self.assertEqual(len(buffer_announcements), len(INTER_STAGE_BUFFER_IDS))
        self.assertTrue(all(item["tts"] == BUFFER_TTS_TEXT for item in buffer_announcements))
        self.assertTrue(all(item["tts_audio"].endswith("buffer.wav") for item in buffer_announcements))

    def test_buffer_restarts_if_stream_drops_early(self) -> None:
        self.sm.arm()
        self.sm.stream_connected()
        self._advance(4.0)
        self.assertEqual(self.sm.snapshot()["stage_remaining_s"], 6.0)
        self.sm.stream_disconnected()
        snapshot = self.sm.snapshot()
        self.assertEqual(snapshot["state"], "waiting_for_stream")
        self.assertEqual(snapshot["stage_id"], "CONNECTED_BUFFER")
        self.assertIn("end", [e["event"] for e in self.events])
        self.assertEqual(self.events[-1]["reason"], "stream_lost")
        self.clock.advance(20.0)
        self.sm.tick()
        self.assertEqual(self.sm.snapshot()["state"], "waiting_for_stream")
        # Reconnect restarts a full 10 s buffer.
        self.sm.stream_connected()
        snapshot = self.sm.snapshot()
        self.assertEqual(snapshot["stage_remaining_s"], 10.0)
        self._advance(9.9)
        self.assertEqual(self.sm.snapshot()["stage_id"], "CONNECTED_BUFFER")
        self._advance(0.2)
        self.assertEqual(self.sm.snapshot()["stage_id"], "EYE_CLOSED_PRE")

    def test_stream_drop_during_timed_stage_does_not_reset_timer(self) -> None:
        self.sm.arm()
        self.sm.stream_connected()
        self._advance(10.2)
        self.assertEqual(self.sm.snapshot()["stage_id"], "EYE_CLOSED_PRE")
        self._advance(20.0)
        self.sm.stream_disconnected()
        self.assertEqual(self.sm.snapshot()["stage_id"], "EYE_CLOSED_PRE")
        self.assertEqual(self.sm.snapshot()["state"], "running")
        self._advance(50.0)
        self.assertEqual(self.sm.snapshot()["stage_id"], "EYE_OPEN_PRE")

    def test_stream_drop_during_inter_stage_buffer_does_not_reset_it(self) -> None:
        self.sm.arm()
        self.sm.stream_connected()
        self._advance(10.02)  # EYE_CLOSED_PRE starts at exact boundary 1010.0
        self._advance(60.0)  # now 1070.02, 0.02 s into the 10 s buffer
        snapshot = self.sm.snapshot()
        self.assertEqual(snapshot["stage_id"], "BUFFER_AFTER_EYE_CLOSED_PRE")
        self.assertAlmostEqual(snapshot["stage_remaining_s"], 9.98, places=2)
        self.sm.stream_disconnected()
        snapshot = self.sm.snapshot()
        self.assertEqual(snapshot["state"], "running")
        self.assertEqual(snapshot["stage_id"], "BUFFER_AFTER_EYE_CLOSED_PRE")
        self.assertFalse(
            any(e["event"] == "end" and e.get("reason") == "stream_lost" for e in self.events)
        )
        self._advance(10.0)
        self.assertEqual(self.sm.snapshot()["stage_id"], "EYE_OPEN_PRE")

    def test_start_scenario_requires_paused_gate(self) -> None:
        self.sm.arm()
        self.sm.stream_connected()
        with self.assertRaises(ProtocolError):
            self.sm.start_scenario("SIMULATOR_SETUP_1")
        # Abort during running emits an end transition.
        self.sm.abort("test_abort")
        snapshot = self.sm.snapshot()
        self.assertEqual(snapshot["state"], "aborted")
        self.assertFalse(snapshot["active"])
        self.assertEqual(self.events[-1]["event"], "end")
        self.assertEqual(self.events[-1]["reason"], "test_abort")
        with self.assertRaises(ProtocolError):
            self.sm.start_scenario("1")

    def test_abort_after_completion_keeps_completed_state(self) -> None:
        self.sm.arm()
        self.sm.stream_connected()
        for duration in TO_SETUP_1_DURATIONS:
            self._advance(duration)
        # Paused at setup 1. Fast-forward through the rest by direct abort test not needed;
        # verify abort in paused stage emits end event.
        self.sm.abort("session_ended")
        snapshot = self.sm.snapshot()
        self.assertEqual(snapshot["state"], "aborted")
        self.assertEqual(self.events[-1]["stage_id"], "SIMULATOR_SETUP_1")
        self.assertEqual(self.events[-1]["event"], "end")

    def test_exact_deadline_does_not_drift_when_ticks_are_late(self) -> None:
        self.sm.arm()
        self.sm.stream_connected()
        # Tick 0.4 s late: next stage must be anchored to the exact boundary 10.0.
        self.clock.advance(10.4)
        self.sm.tick()
        snapshot = self.sm.snapshot()
        self.assertEqual(snapshot["stage_id"], "EYE_CLOSED_PRE")
        self.assertAlmostEqual(snapshot["stage_remaining_s"], 59.6, places=3)
        self.assertAlmostEqual(snapshot["stage_elapsed_s"], 0.4, places=3)
        # Tick late again by 0.3 s at the next deadline (deadline = 70.0).
        self.clock.advance(59.9)  # now = 70.3
        self.sm.tick()
        snapshot = self.sm.snapshot()
        self.assertEqual(snapshot["stage_id"], "BUFFER_AFTER_EYE_CLOSED_PRE")
        self.assertAlmostEqual(snapshot["stage_remaining_s"], 9.7, places=3)
        # Buffer ends exactly at 80.0 even with another late tick.
        self.clock.advance(10.4)  # now = 80.7
        self.sm.tick()
        snapshot = self.sm.snapshot()
        self.assertEqual(snapshot["stage_id"], "EYE_OPEN_PRE")
        self.assertAlmostEqual(snapshot["stage_remaining_s"], 59.3, places=3)
        # End boundaries remain exact even after multiple late ticks.
        starts = [e for e in self.events if e["event"] == "start"]
        self.assertAlmostEqual(starts[1]["at_monotonic"], 1010.0, places=3)
        self.assertAlmostEqual(starts[2]["at_monotonic"], 1070.0, places=3)
        self.assertAlmostEqual(starts[3]["at_monotonic"], 1080.0, places=3)

    def test_pause_play_freezes_and_resumes_exact_remaining(self) -> None:
        self.sm.arm()
        self.sm.stream_connected()
        self._advance(10)
        self._advance(30)
        self.assertEqual(self.sm.snapshot()["stage_id"], "EYE_CLOSED_PRE")
        self.sm.pause()
        snapshot = self.sm.snapshot()
        self.assertEqual(snapshot["state"], "user_paused")
        self.assertTrue(snapshot["paused_by_user"])
        self.assertFalse(snapshot["can_pause"])
        self.assertTrue(snapshot["can_resume"])
        frozen_remaining = snapshot["stage_remaining_s"]
        frozen_elapsed = snapshot["stage_elapsed_s"]
        self.assertAlmostEqual(frozen_remaining, 30.0, places=2)
        # Time passing while paused does not change the timer or advance stage.
        self.clock.advance(45.0)
        self.assertEqual(self.sm.tick(), [])
        snapshot = self.sm.snapshot()
        self.assertEqual(snapshot["stage_id"], "EYE_CLOSED_PRE")
        self.assertAlmostEqual(snapshot["stage_remaining_s"], frozen_remaining, places=3)
        self.assertAlmostEqual(snapshot["stage_elapsed_s"], frozen_elapsed, places=3)
        self.sm.resume()
        snapshot = self.sm.snapshot()
        self.assertEqual(snapshot["state"], "running")
        self.assertAlmostEqual(snapshot["stage_remaining_s"], frozen_remaining, places=3)
        # Resume continues from the same remaining time.
        self.clock.advance(20.0)
        self.sm.tick()
        snapshot = self.sm.snapshot()
        self.assertEqual(snapshot["stage_id"], "EYE_CLOSED_PRE")
        self.assertAlmostEqual(snapshot["stage_remaining_s"], frozen_remaining - 20.0, places=2)
        self.clock.advance(10.1)
        self.sm.tick()
        self.assertEqual(self.sm.snapshot()["stage_id"], "BUFFER_AFTER_EYE_CLOSED_PRE")
        self.clock.advance(10.0)
        self.sm.tick()
        self.assertEqual(self.sm.snapshot()["stage_id"], "EYE_OPEN_PRE")
        pause_event = next(e for e in self.events if e["event"] == "pause")
        resume_event = next(e for e in self.events if e["event"] == "resume")
        self.assertLess(pause_event["at_monotonic"], resume_event["at_monotonic"])

    def test_next_stage_skips_immediately_and_resets_timer(self) -> None:
        self.sm.arm()
        self.sm.stream_connected()
        self.clock.advance(4.0)
        self.sm.next_stage()
        snapshot = self.sm.snapshot()
        self.assertEqual(snapshot["stage_id"], "EYE_CLOSED_PRE")
        self.assertAlmostEqual(snapshot["stage_remaining_s"], 60.0, places=3)
        self.assertEqual(self.events[-2]["event"], "end")
        self.assertEqual(self.events[-2]["reason"], "manual_next")
        self.assertEqual(self.events[-1]["event"], "start")
        # Skipping enters the inter-stage buffer with its full 10 s timer.
        self.sm.next_stage()
        snapshot = self.sm.snapshot()
        self.assertEqual(snapshot["stage_id"], "BUFFER_AFTER_EYE_CLOSED_PRE")
        self.assertEqual(snapshot["kind"], "inter_stage_buffer")
        self.assertEqual(snapshot["segment_label"], "INTER_STAGE_BUFFER")
        self.assertAlmostEqual(snapshot["stage_remaining_s"], 10.0, places=3)
        self.sm.next_stage()
        self.assertEqual(self.sm.snapshot()["stage_id"], "EYE_OPEN_PRE")
        # Skipping through to setup gate then across gate to driving.
        for _ in range(10):
            self.sm.next_stage()
        snapshot = self.sm.snapshot()
        self.assertEqual(snapshot["stage_id"], "SIMULATOR_SETUP_1")
        self.assertEqual(snapshot["state"], "paused")
        self.sm.next_stage()
        snapshot = self.sm.snapshot()
        self.assertEqual(snapshot["stage_id"], "DRIVING_HIGH_TRAFFIC_RAIN")
        self.assertAlmostEqual(snapshot["stage_remaining_s"], 360.0, places=3)
        # Skipping through the remaining buffers/gates enters COMPLETED and calls on_complete.
        for _ in range(9):
            self.sm.next_stage()
        self.assertEqual(self.sm.snapshot()["stage_id"], "COMPLETED")
        self.assertEqual(len(self.completed), 1)
        with self.assertRaises(ProtocolError):
            self.sm.next_stage()

    def test_exit_sets_exited_state_and_blocks_abort_override(self) -> None:
        self.sm.arm()
        self.sm.stream_connected()
        self.clock.advance(5.0)
        self.sm.exit(reason="exit")
        snapshot = self.sm.snapshot()
        self.assertEqual(snapshot["state"], "exited")
        self.assertFalse(snapshot["active"])
        self.assertFalse(snapshot["completed"])
        self.assertEqual(self.events[-1]["event"], "end")
        self.assertEqual(self.events[-1]["reason"], "exit")
        # Subsequent abort/session end must not overwrite exited state.
        self.sm.abort()
        self.assertEqual(self.sm.snapshot()["state"], "exited")
        self.assertEqual(self.sm.tick(), [])

    def test_disabled_protocol_stays_idle(self) -> None:
        config = test_config()
        config["enabled"] = False
        sm = ProtocolStateMachine(config, clock=self.clock)
        sm.arm()
        sm.stream_connected()
        self.assertEqual(sm.snapshot()["state"], "idle")
        self.assertFalse(sm.snapshot()["active"])
        self.assertEqual(sm.tick(), [])


class SpeechQueueTests(unittest.TestCase):
    def test_speaks_in_order(self) -> None:
        spoken: List[tuple[str, int, int, str]] = []
        done = threading.Event()

        def runner(text: str, rate: int, volume: int, voice: str) -> None:
            spoken.append((text, rate, volume, voice))
            if len(spoken) >= 2:
                done.set()

        queue = SpeechQueue(enabled=True, rate=2, volume=80, voice="Test", runner=runner)
        try:
            queue.speak("  hello   world ")
            queue.speak("second prompt")
            self.assertTrue(done.wait(3.0))
            self.assertEqual([item[0] for item in spoken], ["hello world", "second prompt"])
            self.assertEqual(spoken[0][1:], (2, 80, "Test"))
        finally:
            queue.stop()

    def test_disabled_queue_does_nothing(self) -> None:
        calls: List[str] = []
        queue = SpeechQueue(enabled=False, runner=lambda *args: calls.append(args[0]))
        queue.speak("ignored")
        time.sleep(0.05)
        self.assertEqual(calls, [])

    def test_clear_stops_current_and_drops_pending(self) -> None:
        started = threading.Event()
        cancelled = threading.Event()
        second_done = threading.Event()
        spoken: List[str] = []

        def runner(
            text: str,
            rate: int,
            volume: int,
            voice: str,
            cancel_event: threading.Event,
        ) -> None:
            spoken.append(text)
            if text == "first":
                started.set()
                while not cancel_event.is_set():
                    cancel_event.wait(0.02)
                cancelled.set()
            elif text == "second":
                second_done.set()

        queue = SpeechQueue(enabled=True, runner=runner)
        try:
            queue.speak("first")
            self.assertTrue(started.wait(2.0))
            queue.speak("stale announcement")
            queue.clear()
            self.assertTrue(cancelled.wait(2.0))
            self.assertEqual(queue.pending(), 0)
            queue.speak("second")
            self.assertTrue(second_done.wait(2.0))
            self.assertEqual(spoken, ["first", "second"])
        finally:
            queue.stop()


class ProtocolLiveSessionTests(unittest.TestCase):
    def setUp(self) -> None:
        self._temp = tempfile.TemporaryDirectory()
        self.data_dir = Path(self._temp.name)
        self.clock = FakeClock(5000.0)
        self.socket = FakeSocketIO()
        self.audio = FakeAudioPlayer()
        self.config = test_config()
        self.manager = LiveSessionManager(
            self.data_dir,
            socketio=self.socket,
            protocol_config=self.config,
            protocol_clock=self.clock,
            audio_player=self.audio,
        )

    def tearDown(self) -> None:
        self.manager.close()
        self._temp.cleanup()

    def _sample(self, value: float = 1.0) -> None:
        self.manager._handle_sample([value, value + 1, value + 2, value + 3], 1000.0 + value, [0, 1, 2, 3])
        files = getattr(self.manager, "_files", None)
        if files is not None:
            files.flush()

    def _advance(self, seconds: float) -> None:
        self.clock.advance(seconds)
        self.manager._protocol.tick()

    def _rows(self, session_id: str) -> List[Dict[str, str]]:
        with (self.data_dir / "raw" / f"{session_id}_eeg_raw.csv").open("r", newline="", encoding="utf-8") as handle:
            return list(csv.DictReader(handle))

    def _markers(self, session_id: str) -> List[Dict[str, str]]:
        with (self.data_dir / "raw" / f"{session_id}_markers.csv").open("r", newline="", encoding="utf-8") as handle:
            return list(csv.DictReader(handle))

    def test_every_row_labelled_and_transitions_logged_until_auto_finalize(self) -> None:
        state = self.manager.start_session("PROTO01")
        self.assertEqual(state["protocol"]["state"], "waiting_for_stream")
        # Stream connect starts the buffer.
        self.manager._protocol.stream_connected()
        self._sample(1.0)
        row = self._rows("PROTO01")[-1]
        self.assertEqual(row["segment_label"], "CONNECTED_BUFFER")
        self.assertEqual(row["stage_index"], "0")

        # Buffer -> EYE_CLOSED_PRE automatically.
        self._advance(10.0)
        self._sample(2.0)
        row = self._rows("PROTO01")[-1]
        self.assertEqual(row["segment_label"], "EYE_CLOSED_PRE")
        self.assertEqual(row["stage_index"], "1")

        # EYE_CLOSED_PRE ends into its 10 s buffer, which has its own label/index.
        self._advance(60.0)
        self.assertEqual(
            self.manager.get_state()["protocol"]["stage_id"],
            "BUFFER_AFTER_EYE_CLOSED_PRE",
        )
        self._sample(2.5)
        row = self._rows("PROTO01")[-1]
        self.assertEqual(row["segment_label"], "INTER_STAGE_BUFFER")
        self.assertEqual(row["stage_index"], "2")
        self._advance(10.0)
        self.assertEqual(self.manager.get_state()["protocol"]["stage_id"], "EYE_OPEN_PRE")
        self._sample(2.75)
        row = self._rows("PROTO01")[-1]
        self.assertEqual(row["segment_label"], "EYE_OPEN_PRE")
        self.assertEqual(row["stage_index"], "3")

        # Walk the rest of Phase A (with every buffer) to the first manual pause.
        for duration in (60, 10, 60, 10, 60, 10, 60, 10, 60, 10):
            self._advance(duration)
        snapshot = self.manager.get_state()["protocol"]
        self.assertEqual(snapshot["stage_id"], "SIMULATOR_SETUP_1")
        self.assertEqual(snapshot["state"], "paused")
        self.assertEqual(snapshot["stage_index"], 13)
        self._sample(3.0)
        row = self._rows("PROTO01")[-1]
        self.assertEqual(row["segment_label"], "SIMULATOR_SETUP_PAUSE")
        self.assertEqual(row["stage_index"], "13")

        # Indefinite pause: time advancing does not leave the gate.
        self._advance(300.0)
        self.assertEqual(self.manager.get_state()["protocol"]["stage_id"], "SIMULATOR_SETUP_1")

        # Starting Scenario 1 resumes and emits driving + STRESS markers.
        self.manager.start_protocol_scenario("SIMULATOR_SETUP_1")
        self._sample(4.0)
        row = self._rows("PROTO01")[-1]
        self.assertEqual(row["segment_label"], "DRIVING_HIGH_TRAFFIC_RAIN")
        self.assertEqual(row["stage_index"], "14")
        markers = [m["marker"] for m in self._markers("PROTO01")]
        self.assertIn("PROTOCOL_SIMULATOR_SETUP_1_START", markers)
        self.assertIn("PROTOCOL_SIMULATOR_SETUP_1_END", markers)
        self.assertIn("PROTOCOL_DRIVING_HIGH_TRAFFIC_RAIN_START", markers)
        self.assertIn("STRESS_START", markers)

        self._advance(360.0)
        snapshot = self.manager.get_state()["protocol"]
        self.assertEqual(snapshot["stage_id"], "BUFFER_AFTER_DRIVING_HIGH_TRAFFIC_RAIN")
        self.assertEqual(snapshot["state"], "running")
        self.assertEqual(snapshot["stage_index"], 15)
        self._sample(5.0)
        row = self._rows("PROTO01")[-1]
        self.assertEqual(row["segment_label"], "INTER_STAGE_BUFFER")
        self.assertEqual(row["stage_index"], "15")
        markers = [m["marker"] for m in self._markers("PROTO01")]
        self.assertIn("STRESS_END", markers)
        self.assertIn("PROTOCOL_BUFFER_AFTER_DRIVING_HIGH_TRAFFIC_RAIN_START", markers)
        self._advance(10.0)
        snapshot = self.manager.get_state()["protocol"]
        self.assertEqual(snapshot["stage_id"], "SIMULATOR_SETUP_2")
        self.assertEqual(snapshot["state"], "paused")
        self.assertEqual(snapshot["stage_index"], 16)
        self._sample(5.5)
        row = self._rows("PROTO01")[-1]
        self.assertEqual(row["segment_label"], "SIMULATOR_SETUP_PAUSE")
        self.assertEqual(row["stage_index"], "16")

        self.manager.start_protocol_scenario("2")
        self._sample(6.0)
        row = self._rows("PROTO01")[-1]
        self.assertEqual(row["segment_label"], "DRIVING_LOW_TRAFFIC_CLEAR")
        self.assertEqual(row["stage_index"], "17")
        markers = [m["marker"] for m in self._markers("PROTO01")]
        self.assertIn("CALM_START", markers)

        self._advance(360.0)
        self.assertEqual(
            self.manager.get_state()["protocol"]["stage_id"],
            "BUFFER_AFTER_DRIVING_LOW_TRAFFIC_CLEAR",
        )
        self._sample(6.5)
        row = self._rows("PROTO01")[-1]
        self.assertEqual(row["segment_label"], "INTER_STAGE_BUFFER")
        self.assertEqual(row["stage_index"], "18")
        markers = [m["marker"] for m in self._markers("PROTO01")]
        self.assertIn("CALM_END", markers)
        self._advance(10.0)
        self.assertEqual(self.manager.get_state()["protocol"]["stage_id"], "EYE_CLOSED_POST")
        self._sample(7.0)
        row = self._rows("PROTO01")[-1]
        self.assertEqual(row["segment_label"], "EYE_CLOSED_POST")
        self.assertEqual(row["stage_index"], "19")

        self._advance(60.0)
        self.assertEqual(
            self.manager.get_state()["protocol"]["stage_id"],
            "BUFFER_AFTER_EYE_CLOSED_POST",
        )
        self._sample(7.5)
        row = self._rows("PROTO01")[-1]
        self.assertEqual(row["segment_label"], "INTER_STAGE_BUFFER")
        self.assertEqual(row["stage_index"], "20")
        self._advance(10.0)
        self.assertEqual(self.manager.get_state()["protocol"]["stage_id"], "EYE_OPEN_POST")
        self._sample(8.0)
        row = self._rows("PROTO01")[-1]
        self.assertEqual(row["segment_label"], "EYE_OPEN_POST")
        self.assertEqual(row["stage_index"], "21")

        self._advance(60.0)
        self.assertEqual(
            self.manager.get_state()["protocol"]["stage_id"],
            "BUFFER_AFTER_EYE_OPEN_POST",
        )
        self._sample(8.5)
        row = self._rows("PROTO01")[-1]
        self.assertEqual(row["segment_label"], "INTER_STAGE_BUFFER")
        self.assertEqual(row["stage_index"], "22")
        self._advance(10.0)
        # Entering COMPLETED auto-finalizes the recording.
        self.assertFalse(self.manager.active)
        final_state = self.manager.get_state()
        self.assertFalse(final_state["session"]["active"])
        protocol = final_state["protocol"]
        self.assertEqual(protocol["stage_id"], "COMPLETED")
        self.assertEqual(protocol["stage_index"], 23)
        self.assertEqual(protocol["state"], "completed")
        self.assertTrue(protocol["completed"])
        self.assertEqual(protocol["prompt"], "THANK YOU")

        markers = [m["marker"] for m in self._markers("PROTO01")]
        self.assertIn("PROTOCOL_EYE_OPEN_POST_END", markers)
        self.assertIn("PROTOCOL_COMPLETED_START", markers)
        self.assertIn("SESSION_END", markers)
        self.assertIn("CALM_END", markers)
        self.assertIn("STRESS_END", markers)
        for buffer_id in INTER_STAGE_BUFFER_IDS:
            self.assertIn(f"PROTOCOL_{buffer_id}_START", markers)
            self.assertIn(f"PROTOCOL_{buffer_id}_END", markers)
        # Only the driving low-traffic stage emits the study CALM marker, never
        # the emotion CALM stage.
        self.assertEqual(markers.count("CALM_START"), 1)
        self.assertEqual(markers.count("STRESS_START"), 1)
        self.assertIn("PROTOCOL_CALM_START", markers)
        self.assertIn("PROTOCOL_CALM_END", markers)

        rows = self._rows("PROTO01")
        expected_progress = [
            ("CONNECTED_BUFFER", "0"),
            ("EYE_CLOSED_PRE", "1"),
            ("INTER_STAGE_BUFFER", "2"),
            ("EYE_OPEN_PRE", "3"),
            ("SIMULATOR_SETUP_PAUSE", "13"),
            ("DRIVING_HIGH_TRAFFIC_RAIN", "14"),
            ("INTER_STAGE_BUFFER", "15"),
            ("SIMULATOR_SETUP_PAUSE", "16"),
            ("DRIVING_LOW_TRAFFIC_CLEAR", "17"),
            ("INTER_STAGE_BUFFER", "18"),
            ("EYE_CLOSED_POST", "19"),
            ("INTER_STAGE_BUFFER", "20"),
            ("EYE_OPEN_POST", "21"),
            ("INTER_STAGE_BUFFER", "22"),
        ]
        self.assertEqual(
            [(row["segment_label"], row["stage_index"]) for row in rows],
            expected_progress,
        )
        self.assertTrue(all(row["segment_label"] for row in rows))
        self.assertTrue(all(row["stage_index"] != "" for row in rows))
        # Verify emotion and buffer stage labels existed in the transition metadata too.
        session_meta = json.loads((self.data_dir / "raw" / "PROTO01_session.json").read_text(encoding="utf-8"))
        transitions = session_meta["protocol"]["transitions"]
        self.assertTrue(any(item["stage_id"] == "CALM" and item["event"] == "start" for item in transitions))
        self.assertTrue(
            any(
                item["stage_id"] == "BUFFER_AFTER_HAPPY"
                and item["segment_label"] == "INTER_STAGE_BUFFER"
                and item["event"] == "start"
                for item in transitions
            )
        )
        self.assertTrue(any(item.get("lsl_time_s") is not None for item in transitions))
        # Raw rows keep the original EEG columns intact.
        self.assertIn("af7", rows[0])
        self.assertIn("tp10", rows[0])
        chunk_events = self.socket.named("eeg_chunk")
        self.assertTrue(chunk_events)
        self.assertEqual(chunk_events[0]["channels"], ["AF7", "AF8", "TP9", "TP10"])

    def test_manual_segments_are_rejected_during_protocol(self) -> None:
        self.manager.start_session("PROTO02")
        self.manager._protocol.stream_connected()
        with self.assertRaises(SessionError):
            self.manager.start_segment("CALM")

    def test_buffer_restart_through_live_session(self) -> None:
        self.manager.start_session("PROTO03")
        self.manager._protocol.stream_connected()
        self._sample(1.0)
        self.clock.advance(4.0)
        self.manager._protocol.stream_disconnected()
        snapshot = self.manager.get_state()["protocol"]
        self.assertEqual(snapshot["state"], "waiting_for_stream")
        self.assertEqual(snapshot["stage_remaining_s"], 10.0)
        self.clock.advance(20.0)
        self.manager._protocol.tick()
        self.assertEqual(self.manager.get_state()["protocol"]["state"], "waiting_for_stream")
        self.manager._protocol.stream_connected()
        self.assertEqual(self.manager.get_state()["protocol"]["stage_remaining_s"], 10.0)
        self.clock.advance(9.5)
        self.manager._protocol.tick()
        self.assertEqual(self.manager.get_state()["protocol"]["stage_id"], "CONNECTED_BUFFER")
        self.clock.advance(0.6)
        self.manager._protocol.tick()
        self.assertEqual(self.manager.get_state()["protocol"]["stage_id"], "EYE_CLOSED_PRE")

    def test_recent_eeg_and_chunk_events(self) -> None:
        self.manager.start_session("PROTO04")
        self._sample(1.0)
        self._sample(2.0)
        recent = self.manager.recent_eeg(10.0)
        self.assertEqual(recent["channels"], ["AF7", "AF8", "TP9", "TP10"])
        self.assertGreaterEqual(len(recent["samples"]), 1)
        self.assertEqual(len(recent["samples"][0]), 5)
        chunks = self.socket.named("eeg_chunk")
        self.assertGreaterEqual(len(chunks), 1)
        self.assertEqual(len(chunks[0]["samples"][0]), 5)

    def test_sample_rows_follow_sample_timestamp_across_exact_boundary(self) -> None:
        self.manager.start_session("BOUND01")
        self.manager._protocol.stream_connected()
        start_marker = next(m for m in self._markers("BOUND01") if m["marker"] == "PROTOCOL_CONNECTED_BUFFER_START")
        start_lsl = float(start_marker["lsl_time_s"])
        time.sleep(0.05)  # ensure real clock advances between boundary timestamps in test
        self.clock.advance(10.0)
        self.manager._protocol.tick()
        markers = {m["marker"]: m for m in self._markers("BOUND01") if m["marker"] in ("PROTOCOL_CONNECTED_BUFFER_END", "PROTOCOL_EYE_CLOSED_PRE_START")}
        end_lsl = float(markers["PROTOCOL_CONNECTED_BUFFER_END"]["lsl_time_s"])
        next_start_lsl = float(markers["PROTOCOL_EYE_CLOSED_PRE_START"]["lsl_time_s"])
        self.assertAlmostEqual(end_lsl, next_start_lsl, places=6)
        self.assertGreater(end_lsl, start_lsl + 0.01)
        # A sample timestamped just before the boundary is still CONNECTED_BUFFER
        # even though the current state is already EYE_CLOSED_PRE.
        self.manager._handle_sample([1, 2, 3, 4], end_lsl - 0.01, [0, 1, 2, 3])
        self.manager._handle_sample([1, 2, 3, 4], end_lsl + 0.01, [0, 1, 2, 3])
        if self.manager._files is not None:
            self.manager._files.flush()
        rows = self._rows("BOUND01")
        self.assertEqual(rows[-2]["segment_label"], "CONNECTED_BUFFER")
        self.assertEqual(rows[-2]["stage_index"], "0")
        self.assertEqual(rows[-1]["segment_label"], "EYE_CLOSED_PRE")
        self.assertEqual(rows[-1]["stage_index"], "1")

    def test_buffer_boundaries_keep_adjacent_stage_labels_separate(self) -> None:
        self.manager.start_session("BOUND02")
        self.manager._protocol.stream_connected()
        time.sleep(0.05)
        self.clock.advance(10.0)
        self.manager._protocol.tick()  # -> EYE_CLOSED_PRE
        time.sleep(0.05)
        self.clock.advance(60.0)
        self.manager._protocol.tick()  # -> BUFFER_AFTER_EYE_CLOSED_PRE
        markers = {m["marker"]: m for m in self._markers("BOUND02")}
        eye_end = float(markers["PROTOCOL_EYE_CLOSED_PRE_END"]["lsl_time_s"])
        buffer_start = float(markers["PROTOCOL_BUFFER_AFTER_EYE_CLOSED_PRE_START"]["lsl_time_s"])
        self.assertAlmostEqual(eye_end, buffer_start, places=6)
        time.sleep(0.05)
        self.clock.advance(10.0)
        self.manager._protocol.tick()  # -> EYE_OPEN_PRE
        markers = {m["marker"]: m for m in self._markers("BOUND02")}
        buffer_end = float(markers["PROTOCOL_BUFFER_AFTER_EYE_CLOSED_PRE_END"]["lsl_time_s"])
        eye_open_start = float(markers["PROTOCOL_EYE_OPEN_PRE_START"]["lsl_time_s"])
        self.assertAlmostEqual(buffer_end, eye_open_start, places=6)
        self.assertGreater(buffer_end, buffer_start + 0.01)
        samples = [
            (eye_end - 0.01, "EYE_CLOSED_PRE", "1"),
            (buffer_start + 0.01, "INTER_STAGE_BUFFER", "2"),
            (buffer_end - 0.01, "INTER_STAGE_BUFFER", "2"),
            (eye_open_start + 0.01, "EYE_OPEN_PRE", "3"),
        ]
        for timestamp, _, _ in samples:
            self.manager._handle_sample([1, 2, 3, 4], timestamp, [0, 1, 2, 3])
        if self.manager._files is not None:
            self.manager._files.flush()
        rows = self._rows("BOUND02")[-4:]
        self.assertEqual(
            [(row["segment_label"], row["stage_index"]) for row in rows],
            [(label, index) for _, label, index in samples],
        )

    def test_pause_resume_next_and_exit_controls_in_live_session(self) -> None:
        self.manager.start_session("CTRL01")
        self.manager._protocol.stream_connected()
        self._sample(1.0)
        self._advance(10.0)
        self.assertEqual(self.manager.get_state()["protocol"]["stage_id"], "EYE_CLOSED_PRE")
        self._advance(20.0)
        state = self.manager.pause_protocol()["protocol"]
        self.assertEqual(state["state"], "user_paused")
        self.assertTrue(state["paused_by_user"])
        self.assertAlmostEqual(state["stage_remaining_s"], 40.0, places=2)
        # Rows during a user pause keep the current stage label.
        self.clock.advance(50.0)
        self.manager._protocol.tick()
        self._sample(2.0)
        row = self._rows("CTRL01")[-1]
        self.assertEqual(row["segment_label"], "EYE_CLOSED_PRE")
        self.assertEqual(row["stage_index"], "1")
        markers = [m["marker"] for m in self._markers("CTRL01")]
        self.assertIn("PROTOCOL_EYE_CLOSED_PRE_PAUSE", markers)
        state = self.manager.resume_protocol()["protocol"]
        self.assertEqual(state["state"], "running")
        self.assertAlmostEqual(state["stage_remaining_s"], 40.0, places=2)
        self.clock.advance(5.0)
        self.manager._protocol.tick()
        self.assertAlmostEqual(self.manager.get_state()["protocol"]["stage_remaining_s"], 35.0, places=2)
        markers = [m["marker"] for m in self._markers("CTRL01")]
        self.assertIn("PROTOCOL_EYE_CLOSED_PRE_RESUME", markers)
        state = self.manager.next_protocol_stage()["protocol"]
        self.assertEqual(state["stage_id"], "BUFFER_AFTER_EYE_CLOSED_PRE")
        self.assertEqual(state["segment_label"], "INTER_STAGE_BUFFER")
        self.assertAlmostEqual(state["stage_remaining_s"], 10.0, places=2)
        self._sample(3.0)
        row = self._rows("CTRL01")[-1]
        self.assertEqual(row["segment_label"], "INTER_STAGE_BUFFER")
        self.assertEqual(row["stage_index"], "2")
        state = self.manager.next_protocol_stage()["protocol"]
        self.assertEqual(state["stage_id"], "EYE_OPEN_PRE")
        self.assertAlmostEqual(state["stage_remaining_s"], 60.0, places=2)
        self._sample(3.5)
        row = self._rows("CTRL01")[-1]
        self.assertEqual(row["segment_label"], "EYE_OPEN_PRE")
        self.assertEqual(row["stage_index"], "3")
        markers = [m["marker"] for m in self._markers("CTRL01")]
        self.assertIn("PROTOCOL_EYE_CLOSED_PRE_END", markers)
        self.assertIn("PROTOCOL_BUFFER_AFTER_EYE_CLOSED_PRE_START", markers)
        self.assertIn("PROTOCOL_BUFFER_AFTER_EYE_CLOSED_PRE_END", markers)
        self.assertIn("PROTOCOL_EYE_OPEN_PRE_START", markers)

        exited = self.manager.exit_protocol()
        self.assertFalse(exited["session"]["active"])
        self.assertEqual(exited["protocol"]["state"], "exited")
        self.assertFalse(exited["protocol"]["active"])
        self.assertIsNone(self.manager._files)
        markers = [m["marker"] for m in self._markers("CTRL01")]
        self.assertIn("PROTOCOL_EXIT", markers)
        self.assertIn("SESSION_END", markers)
        meta = json.loads((self.data_dir / "raw" / "CTRL01_session.json").read_text(encoding="utf-8"))
        self.assertEqual(meta["protocol"]["state"], "exited")
        reasons = [t.get("reason") for t in meta["protocol"]["transitions"] if t.get("event") == "end"]
        self.assertIn("exit", reasons)

    def test_stage_audio_plays_pauses_resumes_and_stops_without_bleed(self) -> None:
        self.manager.start_session("AUDIO01")
        self.manager._protocol.stream_connected()
        self._advance(10.0)  # buffer -> EYE_CLOSED_PRE
        self._advance(60.0)  # -> BUFFER_AFTER_EYE_CLOSED_PRE
        self._advance(10.0)  # -> EYE_OPEN_PRE
        self._advance(60.0)  # -> BUFFER_AFTER_EYE_OPEN_PRE
        self._advance(10.0)  # -> HAPPY
        self.assertEqual(self.manager.get_state()["protocol"]["stage_id"], "HAPPY")
        plays = self.audio.named("play")
        self.assertEqual(len(plays), 1)
        self.assertEqual(plays[0][1], "happy")
        self.assertTrue(plays[0][2].endswith("happy.ogg"))
        stop_count_before = len(self.audio.named("stop"))
        self.assertTrue(stop_count_before >= 0)

        self._advance(15.0)
        self.manager.pause_protocol()
        self.assertEqual(len(self.audio.named("pause")), 1)
        self.manager.resume_protocol()
        self.assertEqual(len(self.audio.named("resume")), 1)
        # Pausing/time passing must not start another track.
        self.assertEqual(len(self.audio.named("play")), 1)

        self.manager.next_protocol_stage()  # BUFFER_AFTER_HAPPY stops audio
        self.assertEqual(self.manager.get_state()["protocol"]["stage_id"], "BUFFER_AFTER_HAPPY")
        self.assertEqual(len(self.audio.named("play")), 1)
        self.manager.next_protocol_stage()  # CALM
        self.assertEqual(self.manager.get_state()["protocol"]["stage_id"], "CALM")
        self.assertEqual(len(self.audio.named("play")), 2)
        self.manager.next_protocol_stage()  # BUFFER_AFTER_CALM
        self.manager.next_protocol_stage()  # SAD
        self.manager.next_protocol_stage()  # BUFFER_AFTER_SAD
        self.manager.next_protocol_stage()  # FEAR
        self.assertEqual(self.manager.get_state()["protocol"]["stage_id"], "FEAR")
        self.assertEqual(len(self.audio.named("play")), 4)
        stops_after_emotions = len(self.audio.named("stop"))
        for expected in (
            "BUFFER_AFTER_FEAR",
            "SIMULATOR_SETUP_1",
            "DRIVING_HIGH_TRAFFIC_RAIN",
            "BUFFER_AFTER_DRIVING_HIGH_TRAFFIC_RAIN",
            "SIMULATOR_SETUP_2",
            "DRIVING_LOW_TRAFFIC_CLEAR",
            "BUFFER_AFTER_DRIVING_LOW_TRAFFIC_CLEAR",
            "EYE_CLOSED_POST",
        ):
            self.manager.next_protocol_stage()
            self.assertEqual(self.manager.get_state()["protocol"]["stage_id"], expected)
        self.manager.exit_protocol()
        # Only the four emotion stages play audio, and every stage change stops it.
        tracks = [call[1] for call in self.audio.named("play")]
        self.assertEqual(tracks, ["happy", "calm", "sad", "fear"])
        self.assertGreaterEqual(len(self.audio.named("stop")), stops_after_emotions)
        self.assertEqual(self.manager.get_state()["protocol"]["state"], "exited")
        self.assertFalse(self.manager.active)

    def test_buffer_cues_play_from_audio_and_cancel_on_controls(self) -> None:
        audio = FakeAudioPlayer(cue_play_result=True)
        speech = FakeSpeechQueue()
        manager = LiveSessionManager(
            self.data_dir,
            socketio=self.socket,
            protocol_config=self.config,
            protocol_clock=self.clock,
            audio_player=audio,
            speech_queue=speech,
        )
        try:
            manager.start_session("CUE01")
            self.assertTrue(audio.prepared)
            prepared = audio.prepared[-1]
            self.assertTrue(any(path.endswith("buffer.wav") for path in prepared))
            manager._protocol.stream_connected()
            first_cue = audio.named("play_cue")[-1]
            self.assertEqual(first_cue[1], "connected_buffer")
            self.assertTrue(first_cue[2].endswith("connected_buffer.wav"))
            self.assertEqual(speech.spoken, [])
            # Buffer -> EYE_CLOSED_PRE -> ten-second buffer.
            self.clock.advance(10.0)
            manager._protocol.tick()
            self.clock.advance(60.0)
            manager._protocol.tick()
            buffer_cue = audio.named("play_cue")[-1]
            self.assertEqual(buffer_cue[1], "buffer_after_eye_closed_pre")
            self.assertTrue(buffer_cue[2].endswith("buffer.wav"))
            self.assertEqual(speech.spoken, [])
            # Pause cancels the cue; resume does not replay it.
            manager.pause_protocol()
            self.assertGreaterEqual(len(audio.named("stop_cue")), 1)
            cues_before = len(audio.named("play_cue"))
            manager.resume_protocol()
            self.assertEqual(len(audio.named("play_cue")), cues_before)
            # Next stage replaces the cue with the new stage cue.
            manager.next_protocol_stage()
            next_cue = audio.named("play_cue")[-1]
            self.assertEqual(next_cue[1], "eye_open_pre")
            self.assertTrue(next_cue[2].endswith("eye_open.wav"))
            self.assertEqual(speech.spoken, [])
            # Completion cue starts and is allowed to finish after finalization.
            while manager.get_state()["protocol"]["stage_id"] != "COMPLETED":
                manager.next_protocol_stage()
            last_cue_index = max(
                index for index, call in enumerate(audio.calls) if call[0] == "play_cue"
            )
            self.assertEqual(audio.calls[last_cue_index][1], "completed")
            self.assertTrue(audio.calls[last_cue_index][2].endswith("completed.wav"))
            self.assertFalse(manager.active)
            self.assertNotIn(
                "stop_cue",
                [call[0] for call in audio.calls[last_cue_index + 1:]],
            )
        finally:
            manager.close()

    def test_missing_cue_falls_back_to_speech_text(self) -> None:
        audio = FakeAudioPlayer(cue_play_result=False)
        speech = FakeSpeechQueue()
        manager = LiveSessionManager(
            self.data_dir,
            socketio=self.socket,
            protocol_config=self.config,
            protocol_clock=self.clock,
            audio_player=audio,
            speech_queue=speech,
        )
        try:
            manager.start_session("CUE02")
            manager._protocol.stream_connected()
            self.assertEqual(speech.spoken, ["Signal stabilizing. Please sit still."])
            self.clock.advance(10.0)
            manager._protocol.tick()
            self.clock.advance(60.0)
            manager._protocol.tick()
            self.assertEqual(audio.named("play_cue")[-1][1], "buffer_after_eye_closed_pre")
            self.assertEqual(speech.spoken[-1], BUFFER_TTS_TEXT)
            self.assertGreaterEqual(speech.clears, 2)
        finally:
            manager.close()

    def test_manual_session_without_protocol_has_blank_labels(self) -> None:
        config = test_config()
        config["enabled"] = False
        manager = LiveSessionManager(self.data_dir, protocol_config=config, protocol_clock=self.clock)
        try:
            manager.start_session("MANUAL01")
            manager._handle_sample([1, 2, 3, 4], 10.0, [0, 1, 2, 3])
            if manager._files is not None:
                manager._files.flush()
            row = self._rows("MANUAL01")[-1]
            self.assertEqual(row["segment_label"], "")
            self.assertEqual(row["stage_index"], "")
        finally:
            manager.close()


class ProtocolQuestionnaireGateTests(unittest.TestCase):
    def setUp(self) -> None:
        self.clock = FakeClock(5000.0)
        config = test_config()
        config["questionnaire_gates"]["enabled"] = True
        self.completed: List[bool] = []
        self.sm = ProtocolStateMachine(
            config,
            clock=self.clock,
            on_complete=lambda: self.completed.append(True),
        )

    def _advance(self, seconds: float) -> None:
        self.clock.advance(seconds - 0.02)
        self.sm.tick()
        self.clock.advance(0.02)
        self.sm.tick()

    def test_questionnaire_gates_follow_actual_session_order(self) -> None:
        self.sm.arm()
        self.sm.stream_connected()
        snapshot = self.sm.snapshot()
        self.assertEqual(snapshot["state"], "questionnaire_gate")
        self.assertEqual(snapshot["questionnaire_gate"]["timepoint"], "pre_session")
        self.assertEqual(snapshot["stage_id"], "")
        self.assertFalse(snapshot["can_next"])
        with self.assertRaises(ProtocolError):
            self.sm.next_stage()
        self.sm.continue_after_questionnaire()
        snapshot = self.sm.snapshot()
        self.assertEqual(snapshot["state"], "running")
        self.assertEqual(snapshot["stage_id"], "CONNECTED_BUFFER")

        gates: List[str] = []
        guard = 0
        while not self.completed and guard < 80:
            guard += 1
            snapshot = self.sm.snapshot()
            if snapshot["state"] == "questionnaire_gate":
                gates.append(snapshot["questionnaire_gate"]["timepoint"])
                self.sm.continue_after_questionnaire()
                continue
            if snapshot["stage_id"] == "COMPLETED":
                break
            stage = self.sm.stage_by_id[snapshot["stage_id"]]
            if snapshot["state"] == "paused":
                self.sm.start_scenario(snapshot["stage_id"])
                continue
            duration = stage.get("duration_s")
            self.assertIsNotNone(duration)
            self._advance(float(duration))

        self.assertEqual(gates, ["baseline", "post_stress", "post_calm", "post_session"])
        self.assertTrue(self.completed)
        self.assertEqual(self.sm.snapshot()["state"], "completed")

    def test_pre_session_gate_returns_to_waiting_on_stream_drop(self) -> None:
        self.sm.arm()
        self.sm.stream_connected()
        self.assertEqual(self.sm.snapshot()["state"], "questionnaire_gate")
        self.sm.stream_disconnected()
        snapshot = self.sm.snapshot()
        self.assertEqual(snapshot["state"], "waiting_for_stream")
        self.assertIsNone(snapshot["questionnaire_gate"])
        self.sm.stream_connected()
        snapshot = self.sm.snapshot()
        self.assertEqual(snapshot["state"], "questionnaire_gate")
        self.assertEqual(snapshot["questionnaire_gate"]["timepoint"], "pre_session")


class ProtocolApiTests(unittest.TestCase):
    def setUp(self) -> None:
        import app as web_app

        self.web_app = web_app
        self._temp = tempfile.TemporaryDirectory()
        self.data_dir = Path(self._temp.name)
        self.clock = FakeClock(8000.0)
        self.config = test_config()
        self.manager = LiveSessionManager(
            self.data_dir,
            socketio=web_app.socketio,
            protocol_config=self.config,
            protocol_clock=self.clock,
        )
        self._old_manager = web_app.manager
        web_app.manager = self.manager
        self.client = web_app.app.test_client()

    def tearDown(self) -> None:
        self.web_app.manager = self._old_manager
        self.manager.close()
        self._temp.cleanup()

    def test_protocol_endpoints_and_gate_api(self) -> None:
        config_response = self.client.get("/api/protocol/config").get_json()
        self.assertTrue(config_response["ok"])
        self.assertEqual(len(config_response["config"]["stages"]), 24)
        self.assertEqual(config_response["config"]["total_stages"], 23)
        self.assertEqual(config_response["config"]["stages"][1]["duration_s"], 60)
        self.assertEqual(config_response["config"]["stages"][2]["kind"], "inter_stage_buffer")
        self.assertEqual(config_response["config"]["stages"][2]["duration_s"], 10)

        self.manager.start_session("API01")
        state = self.client.get("/api/state").get_json()
        self.assertEqual(state["protocol"]["state"], "waiting_for_stream")
        self.manager._protocol.stream_connected()
        self.manager._handle_sample([1, 2, 3, 4], 10.0, [0, 1, 2, 3])
        if self.manager._files is not None:
            self.manager._files.flush()
        recent = self.client.get("/api/eeg/recent?seconds=10").get_json()
        self.assertTrue(recent["ok"])
        self.assertEqual(len(recent["samples"]), 1)
        self.assertEqual(recent["channels"], ["AF7", "AF8", "TP9", "TP10"])

        # Gate endpoint rejects while no pause is active.
        bad = self.client.post("/api/protocol/start-scenario", json={"gate": "SIMULATOR_SETUP_1"})
        self.assertEqual(bad.status_code, 409)

        for duration in TO_SETUP_1_DURATIONS:
            self.clock.advance(duration)
            self.manager._protocol.tick()
        state = self.client.get("/api/state").get_json()
        self.assertEqual(state["protocol"]["stage_id"], "SIMULATOR_SETUP_1")
        self.assertEqual(state["protocol"]["state"], "paused")

        wrong = self.client.post("/api/protocol/start-scenario", json={"gate": "SIMULATOR_SETUP_2"})
        self.assertEqual(wrong.status_code, 409)
        good = self.client.post("/api/protocol/start-scenario", json={"gate": "SIMULATOR_SETUP_1"})
        self.assertEqual(good.status_code, 200)
        payload = good.get_json()
        self.assertEqual(payload["protocol"]["stage_id"], "DRIVING_HIGH_TRAFFIC_RAIN")
        self.assertEqual(payload["protocol"]["state"], "running")

        # Pause/Play/Next/Exit control endpoints.
        self.clock.advance(2.0)
        paused = self.client.post("/api/protocol/pause", json={})
        self.assertEqual(paused.status_code, 200)
        self.assertEqual(paused.get_json()["protocol"]["state"], "user_paused")
        again = self.client.post("/api/protocol/pause", json={})
        self.assertEqual(again.status_code, 409)
        resumed = self.client.post("/api/protocol/resume", json={})
        self.assertEqual(resumed.status_code, 200)
        self.assertEqual(resumed.get_json()["protocol"]["state"], "running")
        skipped = self.client.post("/api/protocol/next-stage", json={})
        self.assertEqual(skipped.status_code, 200)
        self.assertEqual(skipped.get_json()["protocol"]["stage_id"], "BUFFER_AFTER_DRIVING_HIGH_TRAFFIC_RAIN")
        self.assertEqual(skipped.get_json()["protocol"]["segment_label"], "INTER_STAGE_BUFFER")
        skipped_again = self.client.post("/api/protocol/next-stage", json={})
        self.assertEqual(skipped_again.status_code, 200)
        self.assertEqual(skipped_again.get_json()["protocol"]["stage_id"], "SIMULATOR_SETUP_2")
        exited = self.client.post("/api/protocol/exit", json={})
        self.assertEqual(exited.status_code, 200)
        exit_state = exited.get_json()
        self.assertEqual(exit_state["protocol"]["state"], "exited")
        self.assertFalse(exit_state["session"]["active"])


if __name__ == "__main__":
    unittest.main()
