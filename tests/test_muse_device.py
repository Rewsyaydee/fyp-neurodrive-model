"""Tests for Muse device selection, discovery persistence, and muselsl command."""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from tools.muse_device import (
    MuseDevice,
    load_muse_device,
    resolve_muselsl_device,
    save_muse_device,
)
from tools.session_runner import StreamManager


class FakeProcess:
    def __init__(self) -> None:
        self.pid = 4242
        self.returncode = None

    def poll(self):
        return self.returncode

    def terminate(self) -> None:
        self.returncode = 0

    def wait(self, timeout=None) -> int:
        return 0


class MuseDeviceConfigTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.path = Path(self.temp.name) / "muse_device.json"

    def tearDown(self) -> None:
        self.temp.cleanup()

    def test_missing_or_corrupt_config_uses_auto_defaults(self) -> None:
        device = load_muse_device(self.path)
        self.assertEqual(device, MuseDevice(name="", address="", model="auto"))

        self.path.write_text("{not json", encoding="utf-8")
        self.assertEqual(load_muse_device(self.path).model, "auto")

    def test_saved_device_round_trips(self) -> None:
        saved = MuseDevice(name="MuseS-8F8F", address="00:55:DA:BB:8F:8F", model="auto")
        save_muse_device(saved, self.path)
        self.assertEqual(load_muse_device(self.path), saved)

    def test_environment_overrides_saved_device(self) -> None:
        save_muse_device(
            MuseDevice(name="Saved", address="AA:AA:AA:AA:AA:AA", model="legacy"),
            self.path,
        )
        device = resolve_muselsl_device(
            self.path,
            env={
                "NEURODRIVE_MUSE_NAME": "Override",
                "NEURODRIVE_MUSE_ADDRESS": "BB:BB:BB:BB:BB:BB",
                "NEURODRIVE_MUSELSL_MODEL": "auto",
            },
        )
        self.assertEqual(
            device,
            MuseDevice(name="Override", address="BB:BB:BB:BB:BB:BB", model="auto"),
        )

    def test_explicit_empty_address_allows_auto_discovery(self) -> None:
        save_muse_device(
            MuseDevice(name="Saved", address="AA:AA:AA:AA:AA:AA", model="auto"),
            self.path,
        )
        device = resolve_muselsl_device(self.path, env={"NEURODRIVE_MUSE_ADDRESS": ""})
        self.assertEqual(device.address, "")
        self.assertEqual(device.name, "Saved")

    def test_invalid_protocol_falls_back_to_auto(self) -> None:
        self.path.write_text('{"name": "MuseS-8F8F", "protocol": "bogus"}', encoding="utf-8")
        device = load_muse_device(self.path)
        self.assertEqual(device.model, "auto")


class MuselslCommandTests(unittest.TestCase):
    def test_command_uses_address_and_auto_model(self) -> None:
        from tools.start_muselsl import build_muselsl_command

        with patch("tools.start_muselsl.importlib.util.find_spec", return_value=object()):
            command = build_muselsl_command(
                MuseDevice(name="MuseS-8F8F", address="00:55:DA:BB:8F:8F", model="auto")
            )
        self.assertEqual(
            command,
            [
                sys.executable,
                "-m",
                "muselsl",
                "stream",
                "--address",
                "00:55:DA:BB:8F:8F",
                "--model",
                "auto",
                "--lsltime",
            ],
        )

    def test_command_can_use_name_or_scan(self) -> None:
        from tools.start_muselsl import build_muselsl_command

        with patch("tools.start_muselsl.importlib.util.find_spec", return_value=object()):
            by_name = build_muselsl_command(MuseDevice(name="MuseS-8F8F", address="", model="auto"))
            by_scan = build_muselsl_command(MuseDevice(name="", address="", model="auto"))
        self.assertIn("--name", by_name)
        self.assertIn("MuseS-8F8F", by_name)
        self.assertNotIn("--address", by_name)
        self.assertNotIn("--address", by_scan)
        self.assertNotIn("--name", by_scan)
        self.assertIn("--model", by_scan)
        self.assertEqual(by_scan[-1], "--lsltime")


class MuselslSupervisorTests(unittest.TestCase):
    def test_discovered_address_is_inserted_and_saved_via_callback(self) -> None:
        started = []
        saved = []

        def start_process(cmd, label):
            started.append(list(cmd))
            return FakeProcess()

        manager = StreamManager(
            ["python", "-m", "muselsl", "stream", "--model", "auto", "--lsltime"],
            "muselsl",
            address="",
            scan_enabled=True,
            auto_address=True,
            scanner=lambda timeout: [{"name": "MuseS-8F8F", "address": "00:55:DA:BB:8F:8F"}],
            status_path=None,
            reconnect_flag_path=None,
            start_process=start_process,
            on_address_selected=lambda address, name: saved.append((address, name)),
            clock=lambda: 0.0,
            log=lambda message: None,
        )
        manager.ensure({})
        self.assertEqual(manager.address, "00:55:DA:BB:8F:8F")
        self.assertEqual(saved, [("00:55:DA:BB:8F:8F", "MuseS-8F8F")])
        self.assertEqual(
            started[0],
            [
                "python",
                "-m",
                "muselsl",
                "stream",
                "--address",
                "00:55:DA:BB:8F:8F",
                "--model",
                "auto",
                "--lsltime",
            ],
        )

    def test_configured_address_does_not_trigger_save_callback(self) -> None:
        saved = []
        manager = StreamManager(
            ["python", "-m", "muselsl", "stream", "--model", "auto"],
            "muselsl",
            address="00:55:DA:BB:8F:8F",
            scan_enabled=True,
            auto_address=True,
            scanner=lambda timeout: [{"name": "MuseS-8F8F", "address": "00:55:DA:BB:8F:8F"}],
            status_path=None,
            reconnect_flag_path=None,
            start_process=lambda cmd, label: FakeProcess(),
            on_address_selected=lambda address, name: saved.append((address, name)),
            clock=lambda: 0.0,
            log=lambda message: None,
        )
        manager.ensure({})
        self.assertEqual(saved, [])


if __name__ == "__main__":
    unittest.main()
