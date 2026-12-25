"""Focused tests for the AF8+TP9 MFCC study pipeline."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from analysis import mfcc_study as study  # noqa: E402


class MfccStudyTests(unittest.TestCase):
    def test_locked_label_mapping(self) -> None:
        self.assertEqual(study.EMOTION_LABELS, {"HAPPY": 1, "CALM": 1, "FEAR": -1, "SAD": -1})
        self.assertEqual(study.DRIVING_LABELS, {"CALM": 1, "STRESS": -1})
        self.assertEqual(study.CHANNELS, ("AF8", "TP9"))

    def test_valence_score_mapping(self) -> None:
        scores = study.score_to_valence(np.array([0.0, 0.5, 1.0, 0.25, 0.75]))
        np.testing.assert_allclose(scores, [-1.0, 0.0, 1.0, -0.5, 0.5])
        self.assertTrue(np.all(scores >= -1.0) and np.all(scores <= 1.0))
        # Above 0 = positive, below 0 = anxiety, 0 = neutral boundary.
        self.assertGreater(scores[2], 0)
        self.assertLess(scores[0], 0)
        self.assertEqual(scores[1], 0.0)

    def test_mfcc_features_shape_finite_and_deterministic(self) -> None:
        rng = np.random.default_rng(0)
        epochs = rng.normal(0.0, 5.0, size=(4, 2, 512)).astype(np.float32)
        cfg = study.MFCC_VARIANTS[0]
        feats = study.extract_mfcc_features(epochs, cfg)
        self.assertEqual(feats.shape, (4, len(study.mfcc_feature_names(cfg))))
        self.assertTrue(np.isfinite(feats).all())
        feats2 = study.extract_mfcc_features(epochs, cfg)
        np.testing.assert_allclose(feats, feats2)
        # Replacing one channel with a different signal must change features.
        # (Scaling a whole channel by a constant only shifts c0, so use different content.)
        changed = epochs.copy()
        changed[:, 0, :] = rng.normal(0.0, 8.0, size=(epochs.shape[0], epochs.shape[2]))
        self.assertFalse(np.allclose(feats, study.extract_mfcc_features(changed, cfg)))

    def test_artifact_rejection_clean_vs_rail_and_flat(self) -> None:
        t = np.arange(512) / study.FS
        clean = np.vstack([500.0 + 10.0 * np.sin(2 * np.pi * 10.0 * t),
                           500.0 + 10.0 * np.sin(2 * np.pi * 10.0 * t + 0.5)])
        filt = study.filter_two_channels(clean, study.FS)
        self.assertEqual(study.epoch_quality_reasons(clean, filt), [])

        rail = clean.copy()
        rail[0, 0:40] = study.ARTIFACT_RAIL_VALUE  # >5% rail => rejected
        filt_rail = study.filter_two_channels(rail, study.FS)
        self.assertTrue(any("rail" in r for r in study.epoch_quality_reasons(rail, filt_rail)))

        flat = clean.copy()
        flat[1, :] = 500.0
        filt_flat = study.filter_two_channels(flat, study.FS)
        self.assertTrue(any("TP9" in r for r in study.epoch_quality_reasons(flat, filt_flat)))

    def test_candidates_and_variants_exist(self) -> None:
        candidates = dict(study.build_candidates())
        self.assertIn("LR_C0.1", candidates)
        self.assertIn("RBF_SVM_C1", candidates)
        self.assertIn("ExtraTrees300", candidates)
        self.assertGreaterEqual(len(study.MFCC_VARIANTS), 4)
        for cfg in study.MFCC_VARIANTS:
            self.assertEqual(len(study.mfcc_feature_names(cfg)),
                             2 * (2 if cfg.stats == "meanstd" else 1) * cfg.n_mfcc)


if __name__ == "__main__":
    unittest.main()
