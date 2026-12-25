"""Focused tests for the AF8+TP9 wavelet emotion-to-driving study."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from analysis import wavelet_study as ws  # noqa: E402


class WaveletStudyTests(unittest.TestCase):
    def test_locked_label_mapping_matches_mfcc_study(self) -> None:
        self.assertEqual(ws.base.EMOTION_LABELS, {"HAPPY": 1, "CALM": 1, "FEAR": -1, "SAD": -1})
        self.assertEqual(ws.base.DRIVING_LABELS, {"CALM": 1, "STRESS": -1})
        self.assertEqual(ws.CHANNELS, ("AF8", "TP9"))

    def test_dwt_features_shape_finite_and_deterministic(self) -> None:
        rng = np.random.default_rng(1)
        epochs = rng.normal(0, 5, size=(5, 2, 512)).astype(np.float32)
        for cfg in [c for c in ws.WAVELET_VARIANTS if c.method == "dwt"]:
            X = ws.extract_wavelet_features(epochs, cfg)
            self.assertEqual(X.shape, (5, len(ws.wavelet_feature_names(cfg))))
            self.assertTrue(np.isfinite(X).all())
            np.testing.assert_allclose(X, ws.extract_wavelet_features(epochs, cfg))
            changed = epochs.copy()
            changed[:, 0, :] = rng.normal(0, 8, size=(5, 512))
            self.assertFalse(np.allclose(X, ws.extract_wavelet_features(changed, cfg)))

    def test_cwt_features_shape_finite_and_deterministic(self) -> None:
        rng = np.random.default_rng(2)
        epochs = rng.normal(0, 5, size=(4, 2, 512)).astype(np.float32)
        for cfg in [c for c in ws.WAVELET_VARIANTS if c.method == "cwt"]:
            X = ws.extract_wavelet_features(epochs, cfg)
            self.assertEqual(X.shape, (4, len(ws.wavelet_feature_names(cfg))))
            self.assertTrue(np.isfinite(X).all())
            np.testing.assert_allclose(X, ws.extract_wavelet_features(epochs, cfg), rtol=1e-6, atol=1e-8)

    def test_wavelet_families_and_feature_names(self) -> None:
        self.assertTrue(any(c.method == "dwt" for c in ws.WAVELET_VARIANTS))
        self.assertTrue(any(c.method == "cwt" for c in ws.WAVELET_VARIANTS))
        for cfg in ws.WAVELET_VARIANTS:
            names = ws.wavelet_feature_names(cfg)
            self.assertEqual(len(names), len(set(names)))
            if cfg.method == "dwt":
                self.assertEqual(len(names),
                                 2 * (cfg.level + 1 + (cfg.level + 1 if cfg.feature_set == "full" else 0)
                                      + (1 if cfg.feature_set in ("entropy", "full") else 0)))
            else:
                self.assertEqual(len(names), 2 * (9 + (4 if cfg.include_std else 0)))

    def test_valence_score_mapping(self) -> None:
        scores = ws.base.score_to_valence(np.array([0.0, 0.25, 0.5, 0.75, 1.0]))
        np.testing.assert_allclose(scores, [-1.0, -0.5, 0.0, 0.5, 1.0])
        self.assertTrue(np.all(scores >= -1.0) and np.all(scores <= 1.0))


if __name__ == "__main__":
    unittest.main()
