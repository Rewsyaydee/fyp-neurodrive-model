"""Unit tests for the NeuroDrive feature and artifact pipeline.

Run from the project root:
    python -m unittest discover -s tests -v
"""

from __future__ import annotations

import math
import unittest

import numpy as np

from neurodrive.artifacts import ArtifactConfig, detect_bad_channels, epoch_quality
from neurodrive.features import (
    BANDS,
    CHANNELS,
    FeatureConfig,
    FeatureExtractor,
    apply_filters,
    band_power,
    compute_psd,
    extract_epoch_features,
)


FS = 256.0
SECONDS = 2.0
SAMPLES = int(FS * SECONDS)
TIME = np.arange(SAMPLES) / FS


def sine(amplitude: float, frequency: float, phase: float = 0.0) -> np.ndarray:
    return amplitude * np.sin(2.0 * math.pi * frequency * TIME + phase)


def make_epoch(
    alpha_amplitude: float = 20.0,
    beta_amplitude: float = 5.0,
    theta_amplitude: float = 8.0,
) -> np.ndarray:
    base = (
        sine(alpha_amplitude, 10.0)
        + sine(beta_amplitude, 20.0)
        + sine(theta_amplitude, 6.0)
    )
    return np.vstack([base.copy() for _ in CHANNELS])


class FeatureTests(unittest.TestCase):
    def test_alpha_dominates_for_10hz_signal(self) -> None:
        epoch = make_epoch(alpha_amplitude=30.0, beta_amplitude=2.0, theta_amplitude=2.0)
        features = extract_epoch_features(epoch, FS)
        for channel in ("af7", "af8", "tp9", "tp10"):
            relative = {band: features[f"{channel}_{band}_rel"] for band in BANDS}
            self.assertEqual(
                max(relative, key=relative.get),
                "alpha",
                msg=f"alpha was not dominant for {channel}: {relative}",
            )

    def test_tbr_and_faa_are_finite(self) -> None:
        epoch = make_epoch()
        features = extract_epoch_features(epoch, FS)
        for name in ("af7_tbr", "af8_tbr", "faa", "frontal_alpha"):
            self.assertTrue(math.isfinite(features[name]), name)

    def test_faa_sign_follows_right_alpha(self) -> None:
        epoch = make_epoch()
        # Give AF8 more alpha than AF7. FAA = ln(AF8) - ln(AF7) should be > 0.
        epoch[1] = epoch[1] * 2.0
        features = extract_epoch_features(epoch, FS)
        self.assertGreater(features["faa"], 0.0)

    def test_feature_vector_matches_names(self) -> None:
        extractor = FeatureExtractor()
        vector = extractor.transform(make_epoch(), FS)
        self.assertEqual(len(vector), len(extractor.feature_names))
        self.assertTrue(np.all(np.isfinite(vector)))
        self.assertEqual(len(vector), len(set(extractor.feature_names)))

    def test_primary_feature_vector_has_29_features(self) -> None:
        extractor = FeatureExtractor()
        vector = extractor.transform_primary(make_epoch(), FS)
        self.assertEqual(len(vector), 29)
        self.assertEqual(len(extractor.primary_names), 29)
        self.assertTrue(np.all(np.isfinite(vector)))

    def test_band_power_increases_with_amplitude(self) -> None:
        freqs, psd_small = compute_psd(make_epoch(alpha_amplitude=5.0), FS)
        _, psd_large = compute_psd(make_epoch(alpha_amplitude=25.0), FS)
        power_small = band_power(freqs, psd_small, *BANDS["alpha"]).mean()
        power_large = band_power(freqs, psd_large, *BANDS["alpha"]).mean()
        self.assertGreater(power_large, power_small * 5.0)

    def test_filter_reduces_out_of_band_tone(self) -> None:
        # 60 Hz is outside the 1-45 Hz passband and should be strongly reduced.
        high = np.vstack([sine(20.0, 60.0) for _ in CHANNELS])
        filtered = apply_filters(high, FS, FeatureConfig(notch_hz=50.0))
        before = float(np.std(high))
        after = float(np.std(filtered))
        self.assertLess(after, before * 0.25)


class ArtifactTests(unittest.TestCase):
    def test_flat_channel_is_bad(self) -> None:
        epoch = make_epoch()
        epoch[0] = 0.0
        bad = detect_bad_channels(epoch, CHANNELS, ArtifactConfig())
        self.assertIn("AF7", bad)

    def test_rail_channel_is_bad(self) -> None:
        epoch = make_epoch()
        epoch[2] = 1450.0
        bad = detect_bad_channels(epoch, CHANNELS, ArtifactConfig())
        self.assertIn("TP9", bad)

    def test_large_amplitude_is_bad(self) -> None:
        epoch = make_epoch()
        epoch[3] = sine(500.0, 10.0)
        bad = detect_bad_channels(epoch, CHANNELS, ArtifactConfig())
        self.assertIn("TP10", bad)

    def test_quality_record(self) -> None:
        epoch = make_epoch()
        record = epoch_quality(epoch, CHANNELS, ArtifactConfig())
        self.assertIn("quality_score", record)
        self.assertIn("bad_channels", record)
        self.assertEqual(record["bad_channel_count"], 0)
        self.assertTrue(record["usable"])

    def test_raw_rail_is_caught_even_when_filtered_epoch_is_clean(self) -> None:
        filtered = make_epoch()
        raw = make_epoch()
        raw[0] = 1450.0
        record = epoch_quality(filtered, CHANNELS, ArtifactConfig(), raw_epoch=raw)
        self.assertIn("AF7", record["bad_channels"])
        self.assertIn("rail", record["channel_reasons"]["AF7"])
        self.assertEqual(record["artifact_flag"], 1)
        self.assertFalse(record["usable"])

    def test_amplitude_check_uses_filtered_epoch(self) -> None:
        raw = make_epoch() + 725.0  # OpenMuse unipolar offset
        filtered = make_epoch()
        filtered[3] = sine(500.0, 10.0)
        record = epoch_quality(filtered, CHANNELS, ArtifactConfig(), raw_epoch=raw)
        self.assertIn("TP10", record["bad_channels"])
        self.assertIn("amplitude", record["channel_reasons"]["TP10"])
        self.assertEqual(record["channel_reasons"].get("AF7", []), [])

    def test_usable_min_channels_supports_three_of_four_profile(self) -> None:
        epoch = make_epoch()
        epoch[0] = sine(500.0, 10.0)
        strict = epoch_quality(epoch, CHANNELS, ArtifactConfig())
        relaxed = epoch_quality(epoch, CHANNELS, ArtifactConfig(), usable_min_channels=3)
        self.assertEqual(strict["valid_channel_count"], 3)
        self.assertFalse(strict["usable"])
        self.assertTrue(relaxed["usable"])
        self.assertEqual(relaxed["bad_channels"], ["AF7"])


if __name__ == "__main__":
    unittest.main()
