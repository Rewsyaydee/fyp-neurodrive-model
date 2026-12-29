"""Tests for the continuous dashboard session engine.

These tests use a temporary data directory and disable the optional LSL
dependency, so they run without a Muse headset.
"""

from __future__ import annotations

import csv
import io
import json
import tempfile
import time
import unittest
import zipfile
from collections import deque
from pathlib import Path

import numpy as np

import neurodrive.live_session as live
from neurodrive.live_session import LiveSessionManager, SessionError
from neurodrive.protocol import ProtocolError, load_protocol_config


class FakeClock:
    def __init__(self, start: float = 1000.0) -> None:
        self.now = float(start)

    def __call__(self) -> float:
        return self.now

    def advance(self, seconds: float) -> None:
        self.now += float(seconds)


class LiveSessionTests(unittest.TestCase):
    def setUp(self) -> None:
        self._old_pylsl = live.pylsl
        live.pylsl = None
        self._old_discovery = live.DISCOVERY_TIMEOUT_SECONDS
        live.DISCOVERY_TIMEOUT_SECONDS = 0.1
        self._temp = tempfile.TemporaryDirectory()
        self.data_dir = Path(self._temp.name)
        protocol_config = load_protocol_config()
        protocol_config["questionnaire_gates"]["enabled"] = False
        self.manager = LiveSessionManager(self.data_dir, protocol_config=protocol_config)

    def tearDown(self) -> None:
        self.manager.close()
        live.pylsl = self._old_pylsl
        live.DISCOVERY_TIMEOUT_SECONDS = self._old_discovery
        self._temp.cleanup()

    def test_start_and_end_session_creates_files(self) -> None:
        state = self.manager.start_session("FRIEND01", participant="Friend")
        self.assertTrue(state["session"]["active"])
        raw = self.data_dir / "raw" / "FRIEND01_eeg_raw.csv"
        markers = self.data_dir / "raw" / "FRIEND01_markers.csv"
        metadata = self.data_dir / "raw" / "FRIEND01_session.json"
        self.assertTrue(raw.exists())
        self.assertTrue(markers.exists())
        self.assertTrue(metadata.exists())
        self.assertEqual(state["counts"]["markers"], 1)

        ended = self.manager.end_session()
        self.assertFalse(ended["session"]["active"])
        self.assertTrue(ended["session"]["ended_at"])
        with markers.open("r", encoding="utf-8") as handle:
            rows = list(csv.DictReader(handle))
        self.assertEqual(rows[0]["marker"], "SESSION_START")
        self.assertEqual(rows[-1]["marker"], "SESSION_END")

    def test_segment_start_and_end_write_markers(self) -> None:
        self.manager.start_session("FRIEND02")
        self.manager.start_segment("CALM", label="Calm drive")
        self.manager.end_segment()
        state = self.manager.end_session()
        self.assertEqual(len(state["segments"]), 1)
        self.assertEqual(state["segments"][0]["condition"], "CALM")
        with (self.data_dir / "raw" / "FRIEND02_markers.csv").open("r", encoding="utf-8") as handle:
            markers = [row["marker"] for row in csv.DictReader(handle)]
        self.assertIn("CALM_START", markers)
        self.assertIn("CALM_END", markers)
        self.assertIn("SESSION_END", markers)

    def test_duplicate_session_name_is_rejected(self) -> None:
        self.manager.start_session("FRIEND03")
        with self.assertRaises(SessionError):
            self.manager.start_session("FRIEND03")
        self.manager.end_session()

    def test_end_session_works_without_a_stream(self) -> None:
        self.manager.start_session("FRIEND04")
        state = self.manager.end_session()
        self.assertFalse(state["session"]["active"])
        self.assertEqual(state["stream"]["status"], "idle")
        self.assertTrue((self.data_dir / "raw" / "FRIEND04_session.json").exists())

    def test_raw_sample_is_written(self) -> None:
        self.manager.start_session("FRIEND05")
        self.manager._handle_sample([1.0, 2.0, 3.0, 4.0], 123.456, [0, 1, 2, 3])
        self.manager.end_session()
        with (self.data_dir / "raw" / "FRIEND05_eeg_raw.csv").open("r", encoding="utf-8") as handle:
            rows = list(csv.DictReader(handle))
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["af7"], "1.000000")
        self.assertEqual(rows[0]["tp10"], "4.000000")

    def test_metadata_lists_session(self) -> None:
        self.manager.start_session("FRIEND06", display_name="Friend six")
        self.manager.end_session()
        sessions = self.manager.list_sessions()
        self.assertEqual(len(sessions), 1)
        self.assertEqual(sessions[0]["session_id"], "FRIEND06")
        self.assertEqual(sessions[0]["display_name"], "Friend six")
        metadata = self.manager.get_session_metadata("FRIEND06")
        self.assertEqual(metadata["session"]["id"], "FRIEND06")
        self.assertEqual(metadata["schema_version"], live.SCHEMA_VERSION)

    def test_session_zip_contains_only_that_session(self) -> None:
        self.manager.start_session("FRIEND08")
        self.manager.end_session()
        content, filename = self.manager.build_session_zip("FRIEND08")
        self.assertEqual(filename, "FRIEND08_neurodrive.zip")
        with zipfile.ZipFile(io.BytesIO(content)) as archive:
            names = set(archive.namelist())
        self.assertEqual(
            names,
            {
                "FRIEND08_eeg_raw.csv",
                "FRIEND08_features.csv",
                "FRIEND08_markers.csv",
                "FRIEND08_session.json",
            },
        )

    def test_marker_requires_active_session(self) -> None:
        with self.assertRaises(SessionError):
            self.manager.start_segment("CALM")

    def test_shutdown_callback_runs_after_save(self) -> None:
        called = []
        self.manager.set_shutdown_callback(lambda: called.append(True))
        self.manager.start_session("FRIEND07")
        self.manager.shutdown()
        self.assertEqual(called, [True])
        self.assertFalse(self.manager.active)

    def _fill_clean_epoch(self, manager: LiveSessionManager, noisy: bool = False) -> None:
        fs = 256.0
        count = int(fs * 2.0)
        t = np.arange(count) / fs
        channels = [
            10.0 * np.sin(2.0 * np.pi * 10.0 * t + phase)
            for phase in (0.0, 0.5, 1.0, 1.5)
        ]
        if noisy:
            channels[0] = 300.0 * np.sin(2.0 * np.pi * 10.0 * t)
        with manager._lock:
            manager._sample_rate = fs
            manager._buffer = [deque(values.tolist(), maxlen=count) for values in channels]
            manager._last_sample_lsl = 1000.0
        manager._update_features()

    def test_live_feature_row_records_clean_and_artifact_fields(self) -> None:
        self.manager.start_session("CLEAN01")
        self._fill_clean_epoch(self.manager, noisy=False)
        self.manager.end_session()
        with (self.data_dir / "raw" / "CLEAN01_features.csv").open("r", encoding="utf-8") as handle:
            rows = list(csv.DictReader(handle))
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["artifact_flag"], "0")
        self.assertEqual(rows[0]["valid_channel_count"], "4")
        self.assertEqual(rows[0]["bad_channels"], "")
        self.assertGreaterEqual(float(rows[0]["signal_quality"]), 90.0)
        self.assertEqual(rows[0]["anxiety_reliable"], "1")
        self.assertEqual(rows[0]["clean_channel_count"], "4")

        self.manager.start_session("NOISY01")
        self._fill_clean_epoch(self.manager, noisy=True)
        self.manager.end_session()
        with (self.data_dir / "raw" / "NOISY01_features.csv").open("r", encoding="utf-8") as handle:
            rows = list(csv.DictReader(handle))
        self.assertEqual(rows[0]["artifact_flag"], "1")
        self.assertEqual(rows[0]["valid_channel_count"], "3")
        self.assertIn("AF7", rows[0]["bad_channels"])
        self.assertIn("amplitude", rows[0]["bad_reasons"])
        self.assertEqual(rows[0]["clean_channel_count"], "3")
        self.assertEqual(rows[0]["anxiety_reliable"], "1")
        self.assertIn("clean-channel median", rows[0]["anxiety_method"])

    def test_live_payload_reports_clipped_mains_diagnostics(self) -> None:
        self.manager.start_session("MAINS01")
        fs = 256.0
        count = int(fs * 2.0)
        t = np.arange(count) / fs
        clipped = np.clip(1500.0 * np.sin(2.0 * np.pi * 50.0 * t), -1000.0, 999.5)
        with self.manager._lock:
            self.manager._sample_rate = fs
            self.manager._buffer = [deque(clipped.tolist(), maxlen=count) for _ in range(4)]
            self.manager._last_sample_lsl = 1000.0
        self.manager._update_features()
        payload = self.manager._latest_payload
        self.assertEqual(payload["signal_issue"], "mains_clipping")
        self.assertEqual(payload["signal_diagnostics"]["line_noise_hz"], 50.0)
        self.assertIn("AF7", payload["signal_diagnostics"]["clipped_channels"])
        self.assertIn("clipping", payload["signal_hint"])
        self.assertEqual(payload["bad_channels"], "AF7;AF8;TP9;TP10")

    def test_athena_legacy_profile_skips_preflight_and_accepts_three_of_four(self) -> None:
        protocol_config = load_protocol_config()
        protocol_config["questionnaire_gates"]["enabled"] = False
        athena = LiveSessionManager(
            self.data_dir,
            protocol_config=protocol_config,
            signal_profile="athena_legacy",
        )
        try:
            state = athena.start_session("ATHENA01")
            self.assertEqual(state["signal_profile"], "athena_legacy")
            self.assertEqual(state["signal_check"]["status"], "disabled")
            self.assertTrue(state["signal_check"]["passed"])
            self._fill_clean_epoch(athena, noisy=True)
            payload = athena._latest_payload
            self.assertEqual(payload["signal_profile"], "athena_legacy")
            self.assertTrue(payload["signal_usable"])
            self.assertEqual(payload["bad_channels"], "AF7")
            athena.end_session()
        finally:
            athena.close()
        meta = json.loads((self.data_dir / "raw" / "ATHENA01_session.json").read_text(encoding="utf-8"))
        self.assertEqual(meta["signal_profile"], "athena_legacy")

    def test_default_profile_stays_strict(self) -> None:
        state = self.manager.start_session("STRICT01")
        self.assertEqual(state["signal_profile"], "strict")
        self.assertEqual(state["signal_check"]["status"], "checking")
        self.assertFalse(state["signal_check"]["passed"])
        self._fill_clean_epoch(self.manager, noisy=True)
        payload = self.manager._latest_payload
        self.assertEqual(payload["signal_profile"], "strict")
        self.assertFalse(payload["signal_usable"])
        self.manager.end_session()

    def test_recent_eeg_filtered_is_display_only(self) -> None:
        self.manager.start_session("FILTER01")
        fs = 256.0
        with self.manager._lock:
            self.manager._sample_rate = fs
            self.manager._eeg_recent.clear()
            for index in range(512):
                timestamp = 1000.0 + index / fs
                values = [
                    1000.0 + 20.0 * np.sin(2.0 * np.pi * 10.0 * (index / fs) + phase)
                    for phase in (0.0, 0.5, 1.0, 1.5)
                ]
                self.manager._eeg_recent.append((timestamp, values))
        raw = self.manager.recent_eeg(10.0, filtered=False)
        filtered = self.manager.recent_eeg(10.0, filtered=True)
        self.assertFalse(raw["filtered"])
        self.assertTrue(filtered["filtered"])
        self.assertEqual(len(filtered["samples"]), 512)
        raw_mean = float(np.mean([row[1] for row in raw["samples"][50:-50]]))
        filtered_mean = float(np.mean([row[1] for row in filtered["samples"][50:-50]]))
        self.assertGreater(raw_mean, 900.0)
        self.assertLess(abs(filtered_mean), 2.0)

    def test_merge_missing_segments_preserves_existing(self) -> None:
        existing = [{"id": "draft-1", "start_lsl_s": 0.0, "end_lsl_s": 360.0, "condition": "STRESS", "source": "auto"}]
        draft = [
            {"id": "draft-1", "start_lsl_s": 0.0, "end_lsl_s": 360.0, "condition": "STRESS", "source": "auto"},
            {"id": "draft-2", "start_lsl_s": 420.0, "end_lsl_s": 780.0, "condition": "CALM", "source": "auto"},
        ]
        changed = LiveSessionManager._merge_missing_segments(existing, draft)
        self.assertTrue(changed)
        self.assertEqual([item["condition"] for item in existing], ["STRESS", "CALM"])
        self.assertEqual(len(existing), 2)

    def test_end_session_writes_label_draft_without_overwriting(self) -> None:
        self.manager.start_session("DRAFT01")
        self.manager.start_segment("CALM")
        self.manager.end_segment()
        with self.manager._lock:
            self.manager._segments[-1]["ended_lsl"] = (
                float(self.manager._segments[-1]["started_lsl"]) + 60.0
            )
        self.manager.end_session()
        draft_path = self.data_dir / "labels" / "DRAFT01.json"
        self.assertTrue(draft_path.exists())
        draft = json.loads(draft_path.read_text(encoding="utf-8"))
        self.assertEqual(draft["schema_version"], 1)
        self.assertEqual(draft["questionnaires"], {})
        self.assertEqual([seg["condition"] for seg in draft["segments"]], ["CALM"])
        self.assertIn("Auto-draft", draft["notes"])

        existing = self.data_dir / "labels" / "DRAFT02.json"
        existing.parent.mkdir(parents=True, exist_ok=True)
        existing.write_text('{"manual": true}', encoding="utf-8")
        self.manager.start_session("DRAFT02")
        self.manager.start_segment("CALM")
        self.manager.end_segment()
        with self.manager._lock:
            self.manager._segments[-1]["ended_lsl"] = (
                float(self.manager._segments[-1]["started_lsl"]) + 60.0
            )
        self.manager.end_session()
        self.assertEqual(existing.read_text(encoding="utf-8"), '{"manual": true}')

    def test_override_signal_check_starts_protocol_and_logs_marker(self) -> None:
        self.manager.start_session("OVERRIDE01")
        time.sleep(0.05)
        with self.manager._lock:
            self.manager._stream_connected = True
            self.manager._stream_status = "connected"
            self.manager._signal_gate_pending = True
        state = self.manager.override_signal_check()
        self.assertTrue(state["signal_check"]["overridden"])
        self.assertTrue(state["signal_check"]["passed"])
        self.assertEqual(state["protocol"]["state"], "running")
        self.assertEqual(state["protocol"]["stage_id"], "CONNECTED_BUFFER")
        with (self.data_dir / "raw" / "OVERRIDE01_markers.csv").open("r", encoding="utf-8") as handle:
            markers = [row["marker"] for row in csv.DictReader(handle)]
        self.assertIn("SIGNAL_CHECK_OVERRIDE", markers)
        self.assertIn("PROTOCOL_CONNECTED_BUFFER_START", markers)

    def test_clean_signal_auto_passes_gate_and_starts_protocol(self) -> None:
        self.manager.start_session("GATE01")
        time.sleep(0.05)
        with self.manager._lock:
            self.manager._stream_connected = True
            self.manager._stream_status = "connected"
            self.manager._signal_gate_pending = True
            self.manager._signal_gate.reset(time.monotonic())
            self.manager._signal_gate.good_seconds = 4.8
            self.manager._signal_gate.last_update_at = time.monotonic() - 0.3
        self._fill_clean_epoch(self.manager, noisy=False)
        state = self.manager.get_state()
        self.assertTrue(state["signal_check"]["passed"])
        self.assertEqual(state["signal_check"]["status"], "ready")
        self.assertEqual(state["protocol"]["state"], "running")
        self.assertEqual(state["protocol"]["stage_id"], "CONNECTED_BUFFER")
        with (self.data_dir / "raw" / "GATE01_markers.csv").open("r", encoding="utf-8") as handle:
            markers = [row["marker"] for row in csv.DictReader(handle)]
        self.assertIn("SIGNAL_CHECK_PASSED", markers)
        self.assertIn("PROTOCOL_CONNECTED_BUFFER_START", markers)

    def test_live_questionnaire_gate_save_and_skip_records_metadata(self) -> None:
        protocol_config = load_protocol_config()
        protocol_config["questionnaire_gates"]["enabled"] = True
        clock = FakeClock(3000.0)
        manager = LiveSessionManager(
            self.data_dir / "qdata",
            protocol_config=protocol_config,
            protocol_clock=clock,
        )
        answers = {
            "pre_session_form": {
                "age": 25,
                "licence_years": 3,
                "drive_frequency": "Daily",
                "sim_experience": "None",
                "motion_sickness": "Mild",
                "health_change": "No",
                "discomfort": "No",
                "consent_ack": "Yes",
            }
        }
        try:
            manager.start_session("Q01")
            with manager._lock:
                manager._stream_connected = True
                manager._stream_status = "connected"
            manager._protocol.stream_connected()
            state = manager.get_state()
            self.assertEqual(state["protocol"]["state"], "questionnaire_gate")
            self.assertEqual(state["protocol"]["questionnaire_gate"]["timepoint"], "pre_session")
            # Incomplete submission is rejected and does not advance.
            with self.assertRaises(ProtocolError):
                manager.save_questionnaire("pre_session", {"pre_session_form": {"age": 25}})
            self.assertEqual(manager.get_state()["protocol"]["state"], "questionnaire_gate")
            # Valid save writes labels + metadata and enters CONNECTED_BUFFER.
            state = manager.save_questionnaire("pre_session", answers)
            self.assertEqual(state["protocol"]["state"], "running")
            self.assertEqual(state["protocol"]["stage_id"], "CONNECTED_BUFFER")
            labels = json.loads((self.data_dir / "qdata" / "labels" / "Q01.json").read_text(encoding="utf-8"))
            self.assertEqual(labels["questionnaires"]["pre_session"], answers)
            meta = labels["questionnaire_meta"]["pre_session"]
            self.assertEqual(meta["status"], "complete")
            self.assertEqual(meta["source"], "live_gate")
            self.assertTrue(meta["administered_at_iso"])
            with (self.data_dir / "qdata" / "raw" / "Q01_markers.csv").open("r", encoding="utf-8") as handle:
                markers = [row["marker"] for row in csv.DictReader(handle)]
            self.assertIn("QUESTIONNAIRE_PRE_SESSION_SAVED", markers)
            # Skip requires a reason; with a reason it logs skipped metadata.
            with manager._lock:
                manager._protocol._state = "questionnaire_gate"  # simulate a due gate for test
                manager._protocol._gate = {"timepoint": "baseline", "next_stage_id": "HAPPY", "opened_at_monotonic": clock()}
                manager._protocol._gate_pending_pos = 0
            with self.assertRaises(ProtocolError):
                manager.save_questionnaire("baseline", {}, skip_reason="")
            state = manager.save_questionnaire("baseline", {}, skip_reason="time_pressure")
            self.assertEqual(state["protocol"]["state"], "running")
            labels = json.loads((self.data_dir / "qdata" / "labels" / "Q01.json").read_text(encoding="utf-8"))
            skipped = labels["questionnaire_meta"]["baseline"]
            self.assertEqual(skipped["status"], "skipped")
            self.assertEqual(skipped["skip_reason"], "time_pressure")
            with (self.data_dir / "qdata" / "raw" / "Q01_markers.csv").open("r", encoding="utf-8") as handle:
                markers = [row["marker"] for row in csv.DictReader(handle)]
            self.assertIn("QUESTIONNAIRE_BASELINE_SKIPPED", markers)
        finally:
            manager.close()


if __name__ == "__main__":
    unittest.main()
