"""Focused tests for the AF8+TP9 matched qEEG band-power comparison."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from analysis import mfcc_study as base  # noqa: E402
from analysis import qeeg_study as study  # noqa: E402


class QeegStudyTests(unittest.TestCase):
    def test_feature_variants_shapes_match_names(self) -> None:
        rng = np.random.default_rng(1)
        epochs = rng.normal(0.0, 5.0, size=(3, 2, 512)).astype(np.float32)
        for cfg in study.QEEG_VARIANTS:
            feats = study.extract_qeeg_features(epochs, cfg)
            self.assertEqual(feats.shape, (3, len(study.qeeg_feature_names(cfg))))
            self.assertTrue(np.isfinite(feats).all())
        self.assertEqual(len(study.qeeg_feature_names(study.QEEG_VARIANTS[0])), 10)
        self.assertEqual(len(study.qeeg_feature_names(study.QEEG_VARIANTS[1])), 14)

    def test_matches_shared_mfcc_bandpower_baseline(self) -> None:
        rng = np.random.default_rng(2)
        epochs = rng.normal(0.0, 5.0, size=(5, 2, 512)).astype(np.float32)
        ours = study._base_bandpower_features(epochs)
        shared = base.bandpower_diagnostic_features(epochs)
        np.testing.assert_allclose(ours, shared)

    def test_candidate_cv_is_sorted_and_finite(self) -> None:
        rng = np.random.default_rng(3)
        groups = np.array([0] * 6 + [1] * 6)
        y = np.array([1, -1] * 6)
        feats = {"x": rng.normal(size=(12, 4))}
        # Reuse the production CV helper with a small synthetic variant set.
        candidates = [("LR_C0.1", dict(base.build_candidates())["LR_C0.1"])]
        original = study.QEEG_VARIANTS
        try:
            study.QEEG_VARIANTS = (study.QeegVariant("x"),)
            table = study.qeeg_candidate_cv(feats, y, groups, candidates)
        finally:
            study.QEEG_VARIANTS = original
        self.assertEqual(len(table), 1)
        self.assertTrue(np.isfinite(table["cv_accuracy"]).all())
        self.assertGreaterEqual(table["cv_balanced_accuracy"].iloc[0], 0.0)
        self.assertLessEqual(table["cv_balanced_accuracy"].iloc[0], 1.0)

    def test_complete_questionnaire_includes_new_sessions(self) -> None:
        for sid in ("aliya", "dhina", "irdhina", "nadia"):
            self.assertIn(sid, base.COMPLETE_QUESTIONNAIRE)


if __name__ == "__main__":
    unittest.main()
