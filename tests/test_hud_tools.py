"""Tests for the HUD overlay config, hotkeys and HTTP helper."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from tools.hud_client import http_json
from tools.hud_overlay import (
    DEFAULT_CONFIG,
    MOD_ALT,
    MOD_CONTROL,
    MOD_NOREPEAT,
    load_config,
    parse_hotkey,
)


class HotkeyTests(unittest.TestCase):
    def test_ctrl_alt_digit(self) -> None:
        mods, vk = parse_hotkey("ctrl+alt+1")
        self.assertEqual(mods, MOD_CONTROL | MOD_ALT | MOD_NOREPEAT)
        self.assertEqual(vk, ord("1"))

    def test_letter_and_function_key(self) -> None:
        self.assertEqual(parse_hotkey("ctrl+alt+s"), (MOD_CONTROL | MOD_ALT | MOD_NOREPEAT, ord("S")))
        self.assertEqual(parse_hotkey("F8"), (MOD_NOREPEAT, 0x77))

    def test_invalid_hotkeys(self) -> None:
        self.assertIsNone(parse_hotkey(""))
        self.assertIsNone(parse_hotkey("ctrl+alt"))
        self.assertIsNone(parse_hotkey("ctrl+bogus"))


class ConfigTests(unittest.TestCase):
    def test_partial_config_keeps_defaults(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "hud.json"
            path.write_text(
                json.dumps({"opacity": 0.5, "modes": {"participant": {"width": 300}}}),
                encoding="utf-8",
            )
            config = load_config(path)
        self.assertEqual(config["opacity"], 0.5)
        self.assertEqual(config["modes"]["participant"]["width"], 300)
        self.assertEqual(
            config["modes"]["participant"]["height"],
            DEFAULT_CONFIG["modes"]["participant"]["height"],
        )
        self.assertEqual(config["hotkeys"]["segment"], "ctrl+alt+s")


class HttpClientTests(unittest.TestCase):
    def test_connection_failure_is_reported(self) -> None:
        status, body = http_json("http://127.0.0.1:59999/api/state", timeout=0.5)
        self.assertEqual(status, 0)
        self.assertIn("error", body)


if __name__ == "__main__":
    unittest.main()
