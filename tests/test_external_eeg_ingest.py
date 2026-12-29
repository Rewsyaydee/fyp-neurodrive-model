"""Tests for the anonymised external EEG ingestion/audit helpers."""

from __future__ import annotations

import unittest
from pathlib import Path
import sys

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from analysis import external_eeg_ingest as ingest  # noqa: E402


class ExternalIngestTests(unittest.TestCase):
    def test_stage_filename_normalisation(self) -> None:
        self.assertEqual(
            ingest.parse_stage_filename("Adi new_Emotion_Sad1.csv"),
            ("Adi new", "emotion_sad"),
        )
        self.assertEqual(
            ingest.parse_stage_filename("EXT01_Attention_NumStroop.csv"),
            ("EXT01", "attention_numstroop"),
        )
        self.assertEqual(
            ingest.parse_stage_filename("EXT01_EC_Post.csv"),
            ("EXT01", "ec_post"),
        )

    def test_isolated_timestamp_glitch_is_repaired(self) -> None:
        ts = np.arange(10000) / 256.0
        ts[5000] += 1000000.0
        result = ingest.evaluate_timing(ts)
        self.assertTrue(result["ok"])
        self.assertTrue(result["repaired_timestamps"])
        self.assertAlmostEqual(result["duration_s"], 9999 / 256.0, places=1)

    def test_many_timestamp_gaps_are_rejected(self) -> None:
        ts = np.arange(2000) / 256.0
        ts[::10] += 3.0  # many large backward/forward jumps
        result = ingest.evaluate_timing(ts)
        self.assertFalse(result["ok"])

    def test_low_sampling_rate_is_rejected(self) -> None:
        ts = np.arange(1000) / 100.0
        result = ingest.evaluate_timing(ts)
        self.assertFalse(result["ok"])
        self.assertIn("sampling rate", result["reason"])


if __name__ == "__main__":
    unittest.main()
