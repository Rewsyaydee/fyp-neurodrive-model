"""Tests for raw-signal mains/clipping diagnostics."""

from __future__ import annotations

import unittest

import numpy as np

from neurodrive.signal_health import analyze_signal_diagnostics, detect_raw_encoding


FS = 256.0
T = np.arange(512) / FS


def clean_centered() -> np.ndarray:
    return np.vstack(
        [
            10.0 * np.sin(2.0 * np.pi * 10.0 * T + phase)
            + 5.0 * np.sin(2.0 * np.pi * 20.0 * T)
            for phase in (0.0, 0.5, 1.0, 1.5)
        ]
    )


class SignalHealthTests(unittest.TestCase):
    def test_clean_centered_eeg_is_ok(self) -> None:
        result = analyze_signal_diagnostics(clean_centered(), FS)
        self.assertEqual(result["encoding"], "centered")
        self.assertEqual(result["issue"], "ok")
        self.assertEqual(result["clipped_channels"], [])
        self.assertIsNone(result["line_noise_hz"])
        self.assertEqual(result["hint"], "")

    def test_clipped_50hz_is_flagged_as_mains_clipping(self) -> None:
        wave = np.clip(1500.0 * np.sin(2.0 * np.pi * 50.0 * T), -1000.0, 999.5)
        result = analyze_signal_diagnostics(np.vstack([wave] * 4), FS)
        self.assertEqual(result["encoding"], "centered")
        self.assertEqual(result["issue"], "mains_clipping")
        self.assertEqual(result["line_noise_hz"], 50.0)
        self.assertEqual(result["clipped_channels"], ["AF7", "AF8", "TP9", "TP10"])
        self.assertGreater(result["clip_fraction"], 0.4)
        self.assertIn("clipping", result["hint"])
        self.assertIn("battery", result["hint"])

    def test_unipolar_openmuse_clean_epoch_is_ok(self) -> None:
        raw = clean_centered() + 725.0
        result = analyze_signal_diagnostics(raw, FS)
        self.assertEqual(result["encoding"], "unipolar")
        self.assertEqual(result["issue"], "ok")
        self.assertEqual(result["clipped_channels"], [])

    def test_unipolar_mains_without_clipping_is_mains(self) -> None:
        wave = 725.0 + 60.0 * np.sin(2.0 * np.pi * 50.0 * T)
        result = analyze_signal_diagnostics(np.vstack([wave] * 4), FS)
        self.assertEqual(result["encoding"], "unipolar")
        self.assertEqual(result["issue"], "mains")
        self.assertEqual(result["line_noise_hz"], 50.0)
        self.assertEqual(result["clipped_channels"], [])

    def test_unipolar_rail_is_clipping(self) -> None:
        raw = clean_centered() + 725.0
        raw[0, 0:40] = 1450.0
        result = analyze_signal_diagnostics(raw, FS)
        self.assertEqual(result["encoding"], "unipolar")
        self.assertIn("AF7", result["clipped_channels"])
        self.assertIn(result["issue"], {"clipping", "mains_clipping"})

    def test_encoding_detection(self) -> None:
        self.assertEqual(detect_raw_encoding(clean_centered()), "centered")
        self.assertEqual(detect_raw_encoding(clean_centered() + 725.0), "unipolar")


if __name__ == "__main__":
    unittest.main()
