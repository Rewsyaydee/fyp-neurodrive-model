"""Tests for device-specific signal collection profiles (Muse 2 vs Athena)."""

from __future__ import annotations

import unittest

from neurodrive import session_catalog as sc
from neurodrive.signal_profile import (
    ATHENA_LEGACY_PROFILE,
    STRICT_PROFILE,
    allows_three_of_four,
    is_athena_stream_name,
    normalize_profile,
    signal_profile_from_meta,
)


class SignalProfileTests(unittest.TestCase):
    def test_normalization(self) -> None:
        self.assertEqual(normalize_profile("athena_legacy"), ATHENA_LEGACY_PROFILE)
        self.assertEqual(normalize_profile("muse_s_athena"), ATHENA_LEGACY_PROFILE)
        self.assertEqual(normalize_profile("strict"), STRICT_PROFILE)
        self.assertEqual(normalize_profile(""), STRICT_PROFILE)
        self.assertTrue(allows_three_of_four(ATHENA_LEGACY_PROFILE))
        self.assertFalse(allows_three_of_four(STRICT_PROFILE))

    def test_existing_sessions_infer_profile_from_stream_name(self) -> None:
        athena_meta = {"stream": {"name": "Muse-EEG (00:55:DA:BB:C4:8E)"}}
        muse2_meta = {"stream": {"name": "Muse"}}
        self.assertEqual(signal_profile_from_meta(athena_meta), ATHENA_LEGACY_PROFILE)
        self.assertEqual(signal_profile_from_meta(muse2_meta), STRICT_PROFILE)
        explicit = {"signal_profile": "strict", "stream": {"name": "Muse-EEG (AA)"}}
        self.assertEqual(signal_profile_from_meta(explicit), STRICT_PROFILE)
        self.assertTrue(is_athena_stream_name("Muse-EEG (00:55:DA:BB:C4:8E)"))
        self.assertFalse(is_athena_stream_name("Muse"))

    def test_feature_validity_three_of_four_when_relaxed(self) -> None:
        three_clean = {
            "valid_channel_count": 3.0,
            "artifact_flag": 1.0,
            "bad_channels": "AF7",
            "signal_quality": 75.0,
            "artifact_known": True,
        }
        two_clean = {
            "valid_channel_count": 2.0,
            "artifact_flag": 1.0,
            "bad_channels": "AF7;TP10",
            "signal_quality": 50.0,
            "artifact_known": True,
        }
        self.assertTrue(sc._feature_is_valid(three_clean, allow_three_of_four=True))
        self.assertFalse(sc._feature_is_valid(three_clean, allow_three_of_four=False))
        self.assertFalse(sc._feature_is_valid(two_clean, allow_three_of_four=True))
        relaxed_quality = sc._feature_quality([three_clean] * 10, allow_three_of_four=True)
        strict_quality = sc._feature_quality([three_clean] * 10, allow_three_of_four=False)
        self.assertEqual(relaxed_quality["valid_pct"], 100.0)
        self.assertEqual(strict_quality["valid_pct"], 0.0)


if __name__ == "__main__":
    unittest.main()
