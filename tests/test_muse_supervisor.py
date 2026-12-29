"""Tests for the Muse / OpenMuse connection supervisor."""

from __future__ import annotations

import json
import os
import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Dict, List, Optional
from unittest.mock import patch

from tools.session_runner import StreamManager


class FakeProcess:
    def __init__(self, pid: int = 1000) -> None:
        self.pid = pid
        self.returncode: Optional[int] = None
        self.terminated = False

    def poll(self) -> Optional[int]:
        return self.returncode

    def terminate(self) -> None:
        self.terminated = True
        if self.returncode is None:
            self.returncode = 0

    def wait(self, timeout: Optional[float] = None) -> int:
        return int(self.returncode or 0)

    def kill(self) -> None:
        self.returncode = -9


class FakeClock:
    def __init__(self) -> None:
        self.now = 100.0

    def __call__(self) -> float:
        return self.now

    def advance(self, seconds: float) -> None:
        self.now += seconds


class SupervisorTestCase(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.status_path = self.root / "muse_status.json"
        self.flag_path = self.root / "muse_reconnect.flag"
        self.clock = FakeClock()
        self.logs: List[str] = []
        self.started: List[List[str]] = []
        self.processes: List[FakeProcess] = []

    def tearDown(self) -> None:
        self.temp.cleanup()

    def make_manager(
        self,
        *,
        scanner: Any = None,
        scan_enabled: bool = False,
        auto_address: bool = False,
        address: str = "00:55:DA:BB:C4:8E",
        fail_starts: int = 0,
        **overrides: Any,
    ) -> StreamManager:
        command = [
            "OpenMuse",
            "stream",
            "--address",
            address,
            "--sensors",
            "EEG",
        ]

        def start_process(cmd: List[str], label: str) -> Optional[FakeProcess]:
            if len(self.started) < fail_starts:
                self.started.append(list(cmd))
                return None
            process = FakeProcess(pid=2000 + len(self.started))
            self.started.append(list(cmd))
            self.processes.append(process)
            return process

        options: Dict[str, Any] = {
            "address": address,
            "scan_enabled": scan_enabled,
            "auto_address": auto_address,
            "scanner": scanner,
            "scan_timeout_s": 0.1,
            "scan_retry_s": 3.0,
            "connect_timeout_s": 10.0,
            "stale_timeout_s": 4.0,
            "stable_connection_s": 5.0,
            "restart_delays_s": (1.0, 2.0, 4.0),
            "status_path": self.status_path,
            "reconnect_flag_path": self.flag_path,
            "start_process": start_process,
            "clock": self.clock,
            "log": self.logs.append,
        }
        options.update(overrides)
        return StreamManager(command, "OpenMuse", **options)

    def read_status(self) -> Dict[str, Any]:
        return json.loads(self.status_path.read_text(encoding="utf-8"))

    # ------------------------------------------------------------------
    # Scanning and address selection
    # ------------------------------------------------------------------
    def test_scan_disabled_spawns_configured_address_immediately(self) -> None:
        manager = self.make_manager(address="00:55:DA:BB:C4:8E")
        manager.ensure({})
        self.assertEqual(len(self.started), 1)
        self.assertEqual(self.started[0][3], "00:55:DA:BB:C4:8E")
        self.assertEqual(manager.state, "connecting")
        self.assertEqual(manager.attempt, 1)
        self.assertEqual(self.read_status()["state"], "connecting")

    def test_no_headset_waits_then_spawns_when_found(self) -> None:
        results: List[Any] = [[], [{"name": "MuseS-ABCD", "address": "AA:BB:CC:DD:EE:01"}]]
        calls: List[float] = []

        def scanner(timeout: float) -> Any:
            calls.append(timeout)
            return results[min(len(calls) - 1, len(results) - 1)]

        manager = self.make_manager(
            scanner=scanner,
            scan_enabled=True,
            auto_address=True,
            address="00:11:22:33:44:55",
        )
        manager.ensure({})
        self.assertEqual(len(calls), 1)
        self.assertEqual(len(self.started), 0)
        self.assertEqual(manager.state, "waiting_for_headset")
        self.assertIn("No Muse headset found", manager.last_error)
        self.assertEqual(self.read_status()["state"], "waiting_for_headset")

        # Retry deadline has not passed yet: no second scan.
        self.clock.advance(1.0)
        manager.ensure({})
        self.assertEqual(len(calls), 1)

        # Retry finds a headset; auto-address switches to the discovered MAC.
        self.clock.advance(2.5)
        manager.ensure({})
        self.assertEqual(len(calls), 2)
        self.assertEqual(len(self.started), 1)
        self.assertEqual(manager.address, "AA:BB:CC:DD:EE:01")
        self.assertEqual(self.started[0][3], "AA:BB:CC:DD:EE:01")
        self.assertIn("using discovered Muse", " ".join(self.logs))
        self.assertEqual(manager.state, "connecting")

    def test_configured_not_found_without_auto_keeps_waiting(self) -> None:
        manager = self.make_manager(
            scanner=lambda timeout: [{"name": "Muse", "address": "AA:BB:CC:DD:EE:01"}],
            scan_enabled=True,
            auto_address=False,
            address="00:11:22:33:44:55",
        )
        manager.ensure({})
        self.assertEqual(len(self.started), 0)
        self.assertEqual(manager.state, "waiting_for_headset")
        self.assertIn("not found", manager.last_error)
        self.assertIn("AA:BB:CC:DD:EE:01", manager.last_error)

    def test_configured_found_is_preferred_over_other_devices(self) -> None:
        manager = self.make_manager(
            scanner=lambda timeout: [
                {"name": "Other", "address": "AA:BB:CC:DD:EE:01"},
                {"name": "Mine", "address": "00:11:22:33:44:55"},
            ],
            scan_enabled=True,
            auto_address=True,
            address="00:11:22:33:44:55",
        )
        manager.ensure({})
        self.assertEqual(len(self.started), 1)
        self.assertEqual(self.started[0][3], "00:11:22:33:44:55")

    def test_scan_error_falls_back_to_configured_address(self) -> None:
        def broken_scanner(timeout: float) -> Any:
            raise RuntimeError("Bluetooth adapter is off")

        manager = self.make_manager(scanner=broken_scanner, scan_enabled=True)
        manager.ensure({})
        self.assertEqual(len(self.started), 1)
        self.assertEqual(self.started[0][3], "00:55:DA:BB:C4:8E")
        self.assertTrue(any("scan unavailable" in line for line in self.logs))
        self.assertEqual(manager.state, "connecting")

    def test_start_failure_schedules_retry(self) -> None:
        manager = self.make_manager(fail_starts=1)
        manager.ensure({})
        self.assertEqual(manager.process, None)
        self.assertEqual(manager.state, "reconnecting")
        self.assertEqual(manager.attempt, 1)
        self.assertIn("Could not start", manager.last_error)
        self.clock.advance(1.1)
        manager.ensure({})
        self.assertEqual(len(self.started), 2)
        self.assertIsNotNone(manager.process)
        self.assertEqual(manager.state, "connecting")
        self.assertEqual(manager.attempt, 2)

    # ------------------------------------------------------------------
    # Streaming, drops and stalls
    # ------------------------------------------------------------------
    def test_connected_stream_reports_streaming_and_resets_attempt(self) -> None:
        manager = self.make_manager()
        manager.ensure({})
        manager.ensure({"connected": True, "last_sample_age_s": 0.2})
        self.assertEqual(manager.state, "streaming")
        self.assertEqual(manager.last_error, "")
        self.assertEqual(manager.attempt, 1)
        status = self.read_status()
        self.assertEqual(status["state"], "streaming")
        self.assertEqual(status["label"], "OpenMuse")
        self.assertEqual(status["drops"], 0)
        self.assertTrue(status["process_alive"])
        self.assertIn("updated_at", status)

        # After a stable connection the retry counter resets.
        self.clock.advance(5.0)
        manager.ensure({"connected": True, "last_sample_age_s": 0.1})
        self.assertEqual(manager.attempt, 0)

    def test_process_exit_after_drop_restarts_with_backoff(self) -> None:
        manager = self.make_manager()
        manager.ensure({})
        manager.ensure({"connected": True})
        first = manager.process
        assert first is not None
        self.clock.advance(2.0)
        first.returncode = 0
        manager.ensure({"connected": False})
        self.assertEqual(manager.drops, 1)
        self.assertEqual(manager.state, "reconnecting")
        self.assertIsNone(manager.process)
        self.assertIn("dropped", manager.last_error)
        self.assertEqual(len(self.started), 1)

        # First restart delay is 1 s.
        self.clock.advance(0.5)
        manager.ensure({"connected": False})
        self.assertEqual(len(self.started), 1)
        self.clock.advance(0.6)
        manager.ensure({"connected": False})
        self.assertEqual(len(self.started), 2)
        second = manager.process
        assert second is not None
        self.assertEqual(manager.attempt, 2)

        # Second failure backoff grows to 2 s (never connected in between).
        second.returncode = 3
        manager.ensure({"connected": False})
        self.assertEqual(manager.drops, 1)
        self.assertIn("code 3", manager.last_error)
        self.clock.advance(1.5)
        manager.ensure({"connected": False})
        self.assertEqual(len(self.started), 2)
        self.clock.advance(0.6)
        manager.ensure({"connected": False})
        self.assertEqual(len(self.started), 3)
        self.assertEqual(manager.attempt, 3)

    def test_stalled_connection_restarts_after_stale_timeout(self) -> None:
        manager = self.make_manager()
        manager.ensure({})
        manager.ensure({"connected": True, "last_sample_age_s": 0.0})
        first = manager.process
        assert first is not None

        # Connection lost but process still alive: wait for a possible recovery.
        manager.ensure({"connected": False, "last_sample_age_s": 5.5, "detail": "no samples"})
        self.assertEqual(manager.state, "reconnecting")
        self.assertFalse(first.terminated)
        self.assertEqual(manager.drops, 0)

        self.clock.advance(3.5)
        manager.ensure({"connected": False, "last_sample_age_s": 9.0, "detail": "no samples"})
        self.assertFalse(first.terminated)

        self.clock.advance(0.6)
        manager.ensure({"connected": False, "last_sample_age_s": 9.6, "detail": "no samples"})
        self.assertTrue(first.terminated)
        self.assertIsNone(manager.process)
        self.assertEqual(manager.drops, 1)
        self.assertEqual(manager.state, "reconnecting")

        self.clock.advance(1.1)
        manager.ensure({"connected": False})
        self.assertEqual(len(self.started), 2)
        self.assertIsNotNone(manager.process)

    def test_connection_recovers_before_stale_timeout(self) -> None:
        manager = self.make_manager()
        manager.ensure({})
        manager.ensure({"connected": True})
        first = manager.process
        assert first is not None
        manager.ensure({"connected": False, "last_sample_age_s": 4.0})
        self.clock.advance(2.0)
        manager.ensure({"connected": True, "last_sample_age_s": 0.1})
        self.assertEqual(manager.state, "streaming")
        self.assertFalse(first.terminated)
        self.assertEqual(manager.drops, 0)
        self.clock.advance(5.0)
        manager.ensure({"connected": False, "last_sample_age_s": 4.0})
        self.clock.advance(3.0)
        manager.ensure({"connected": False, "last_sample_age_s": 7.0})
        # Stale timer restarted after recovery, so still not terminated.
        self.assertFalse(first.terminated)

    def test_connect_timeout_restarts_hung_process(self) -> None:
        manager = self.make_manager(connect_timeout_s=10.0)
        manager.ensure({})
        first = manager.process
        assert first is not None
        self.clock.advance(9.0)
        manager.ensure({"connected": False})
        self.assertFalse(first.terminated)
        self.clock.advance(1.5)
        manager.ensure({"connected": False})
        self.assertTrue(first.terminated)
        self.assertIsNone(manager.process)
        self.assertEqual(manager.state, "reconnecting")
        self.assertEqual(manager.drops, 0)
        self.assertIn("within 10 s", manager.last_error)

        self.clock.advance(1.1)
        manager.ensure({"connected": False})
        self.assertEqual(len(self.started), 2)

    def test_reconnect_flag_restarts_process(self) -> None:
        manager = self.make_manager()
        manager.ensure({})
        manager.ensure({"connected": True})
        first = manager.process
        assert first is not None
        self.flag_path.write_text("manual", encoding="utf-8")

        manager.ensure({"connected": True})
        self.assertTrue(first.terminated)
        self.assertIsNone(manager.process)
        self.assertFalse(self.flag_path.exists())
        self.assertEqual(manager.state, "reconnecting")
        self.assertEqual(manager.last_error, "Reconnect requested")
        self.assertEqual(manager.drops, 0)
        self.assertEqual(manager.attempt, 0)

        self.clock.advance(0.2)
        manager.ensure({"connected": False})
        self.assertEqual(len(self.started), 2)
        self.assertEqual(manager.attempt, 1)

    def test_stop_writes_stopped_status(self) -> None:
        manager = self.make_manager()
        manager.ensure({})
        process = manager.process
        assert process is not None
        manager.stop()
        self.assertTrue(process.terminated)
        self.assertEqual(manager.state, "stopped")
        status = self.read_status()
        self.assertEqual(status["state"], "stopped")
        self.assertFalse(status["process_alive"])

    def test_health_heartbeat_keeps_status_fresh(self) -> None:
        manager = self.make_manager()
        manager.ensure({})
        manager.ensure({"connected": True, "last_sample_age_s": 0.3})
        before = self.status_path.stat().st_mtime_ns
        self.clock.advance(1.5)
        manager.ensure({"connected": True, "last_sample_age_s": 0.4})
        after = self.status_path.stat().st_mtime_ns
        self.assertGreater(after, before)
        self.assertEqual(self.read_status()["last_sample_age_s"], 0.4)


class AppMuseRouteTests(unittest.TestCase):
    def setUp(self) -> None:
        import app as web_app

        self.web_app = web_app
        self.temp = tempfile.TemporaryDirectory()
        root = Path(self.temp.name)
        self._old = (
            web_app.MUSE_METADATA_DIR,
            web_app.MUSE_STATUS_PATH,
            web_app.MUSE_RECONNECT_FLAG,
        )
        web_app.MUSE_METADATA_DIR = root
        web_app.MUSE_STATUS_PATH = root / "muse_status.json"
        web_app.MUSE_RECONNECT_FLAG = root / "muse_reconnect.flag"
        self.client = web_app.app.test_client()

    def tearDown(self) -> None:
        (
            self.web_app.MUSE_METADATA_DIR,
            self.web_app.MUSE_STATUS_PATH,
            self.web_app.MUSE_RECONNECT_FLAG,
        ) = self._old
        self.temp.cleanup()

    def _write_status(self, state: str, updated: datetime) -> None:
        self.web_app.MUSE_STATUS_PATH.write_text(
            json.dumps({
                "state": state,
                "updated_at": updated.isoformat(timespec="seconds"),
                "attempt": 2,
                "drops": 1,
                "last_error": "test",
            }),
            encoding="utf-8",
        )

    def test_missing_status_is_unavailable(self) -> None:
        response = self.client.get("/api/muse/status")
        self.assertEqual(response.status_code, 200)
        data = response.get_json()
        self.assertTrue(data["ok"])
        self.assertFalse(data["available"])
        self.assertIsNone(data["status"])

    def test_fresh_streaming_status_is_available(self) -> None:
        self._write_status("streaming", datetime.now())
        data = self.client.get("/api/muse/status").get_json()
        self.assertTrue(data["available"])
        self.assertEqual(data["status"]["state"], "streaming")

    def test_stale_status_is_hidden(self) -> None:
        self._write_status("streaming", datetime.now() - timedelta(seconds=60))
        data = self.client.get("/api/muse/status").get_json()
        self.assertFalse(data["available"])

    def test_stopped_status_is_hidden(self) -> None:
        self._write_status("stopped", datetime.now())
        data = self.client.get("/api/muse/status").get_json()
        self.assertFalse(data["available"])

    def test_reconnect_endpoint_writes_flag(self) -> None:
        response = self.client.post("/api/muse/reconnect", json={})
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.get_json()["ok"])
        self.assertTrue(self.web_app.MUSE_RECONNECT_FLAG.exists())


class StartStreamConfigTests(unittest.TestCase):
    def test_parse_sensors_defaults_to_eeg(self) -> None:
        from tools.start_stream import parse_sensors

        self.assertEqual(parse_sensors(""), ["EEG"])
        self.assertEqual(parse_sensors("bogus"), ["EEG"])
        self.assertEqual(parse_sensors("EEG"), ["EEG"])
        self.assertEqual(parse_sensors("EEG, accgyro"), ["EEG", "ACCGYRO"])

    def test_athena_launcher_selects_legacy_signal_profile(self) -> None:
        from tools import start_stream

        old = os.environ.pop("NEURODRIVE_SIGNAL_PROFILE", None)
        try:
            with patch.object(start_stream, "find_openmuse", return_value="OpenMuse"), patch.object(
                start_stream, "run", return_value=0
            ):
                self.assertEqual(start_stream.main(), 0)
            self.assertEqual(os.environ.get("NEURODRIVE_SIGNAL_PROFILE"), "athena_legacy")
        finally:
            if old is None:
                os.environ.pop("NEURODRIVE_SIGNAL_PROFILE", None)
            else:
                os.environ["NEURODRIVE_SIGNAL_PROFILE"] = old

    def test_env_flag(self) -> None:
        from tools.start_stream import env_flag
        import os

        old = os.environ.get("NEURODRIVE_TEST_FLAG")
        try:
            os.environ.pop("NEURODRIVE_TEST_FLAG", None)
            self.assertTrue(env_flag("NEURODRIVE_TEST_FLAG", True))
            os.environ["NEURODRIVE_TEST_FLAG"] = "0"
            self.assertFalse(env_flag("NEURODRIVE_TEST_FLAG", True))
            os.environ["NEURODRIVE_TEST_FLAG"] = "yes"
            self.assertTrue(env_flag("NEURODRIVE_TEST_FLAG", False))
        finally:
            if old is None:
                os.environ.pop("NEURODRIVE_TEST_FLAG", None)
            else:
                os.environ["NEURODRIVE_TEST_FLAG"] = old


if __name__ == "__main__":
    unittest.main()
