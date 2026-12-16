"""Tests for the continuous dashboard session engine.

These tests use a temporary data directory and disable the optional LSL
dependency, so they run without a Muse headset.
"""

from __future__ import annotations

import csv
import io
import json
import tempfile
import unittest
import zipfile
from pathlib import Path

import neurodrive.live_session as live
from neurodrive.live_session import LiveSessionManager, SessionError


class LiveSessionTests(unittest.TestCase):
    def setUp(self) -> None:
        self._old_pylsl = live.pylsl
        live.pylsl = None
        self._old_discovery = live.DISCOVERY_TIMEOUT_SECONDS
        live.DISCOVERY_TIMEOUT_SECONDS = 0.1
        self._temp = tempfile.TemporaryDirectory()
        self.data_dir = Path(self._temp.name)
        self.manager = LiveSessionManager(self.data_dir)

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


if __name__ == "__main__":
    unittest.main()
