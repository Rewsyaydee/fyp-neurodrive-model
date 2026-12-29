"""Tests for the pooled 4-channel emotion/anxiety classifier helpers."""

from __future__ import annotations

import unittest
from pathlib import Path
import sys

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from analysis import emotion_classifier_study as emo  # noqa: E402
from analysis import mfcc_study as base  # noqa: E402
from analysis import mfcc_study_4ch as m4  # noqa: E402
from analysis import wavelet_study as wavelet  # noqa: E402


class EmotionClassifierStudyTests(unittest.TestCase):
    def setUp(self) -> None:
        rng = np.random.default_rng(7)
        self.epochs = rng.normal(scale=10.0, size=(2, 4, int(base.WINDOW_S * base.FS))).astype(np.float64)

    def test_label_mapping_matches_anxiety_definition(self) -> None:
        self.assertEqual(base.EMOTION_LABELS["HAPPY"], 1)
        self.assertEqual(base.EMOTION_LABELS["CALM"], 1)
        self.assertEqual(base.EMOTION_LABELS["FEAR"], -1)
        self.assertEqual(base.EMOTION_LABELS["SAD"], -1)

    def test_4ch_qeeg_feature_dimensions_match_names(self) -> None:
        for variant in emo.QEEG_VARIANTS:
            X = emo.extract_qeeg_features_4(self.epochs, variant)
            names = emo.qeeg_feature_names_4(variant)
            self.assertEqual(X.shape, (2, len(names)), msg=variant)
            self.assertTrue(np.all(np.isfinite(X)), msg=variant)
            self.assertEqual(len(set(names)), len(names), msg=f"duplicate feature names: {variant}")

    def test_4ch_mfcc_feature_dimensions_match_names(self) -> None:
        for cfg in base.MFCC_VARIANTS:
            X = m4.extract_mfcc_features_4(self.epochs, cfg)
            names = m4.mfcc_feature_names_4(cfg)
            self.assertEqual(X.shape, (2, len(names)), msg=cfg.name)
            self.assertTrue(np.all(np.isfinite(X)), msg=cfg.name)

    def test_4ch_wavelet_dwt_feature_dimensions_match_names(self) -> None:
        for cfg in wavelet.WAVELET_VARIANTS:
            if cfg.method != "dwt":
                continue
            X = emo.extract_wavelet_features_4(self.epochs, cfg)
            names = emo.wavelet_feature_names_4(cfg)
            self.assertEqual(X.shape, (2, len(names)), msg=cfg.name)
            self.assertTrue(np.all(np.isfinite(X)), msg=cfg.name)

    def test_4ch_fusion_feature_dimensions_match_names(self) -> None:
        for cfg in emo.FUSION_VARIANTS:
            X = emo.extract_fusion_features_4(self.epochs, cfg)
            names = emo.fusion_feature_names_4(cfg)
            self.assertEqual(X.shape, (2, len(names)), msg=cfg.name)
            self.assertTrue(np.all(np.isfinite(X)), msg=cfg.name)

    def test_combine_4_preserves_domain_and_participant(self) -> None:
        meta_a = pd.DataFrame({"session": ["A", "A"], "participant": ["A", "A"],
                               "domain": ["local", "local"], "label": [1, -1]})
        meta_b = pd.DataFrame({"session": ["EXT01"], "participant": ["EXT01"],
                               "domain": ["external"], "label": [-1]})
        cov_a = pd.DataFrame({"session": ["A"], "valid_epochs": [2]})
        cov_b = pd.DataFrame({"session": ["EXT01"], "valid_epochs": [1]})
        a = emo.EmotionData4(epochs=np.ones((2, 4, 512), dtype=np.float32), meta=meta_a, coverage=cov_a)
        b = emo.EmotionData4(epochs=np.zeros((1, 4, 512), dtype=np.float32), meta=meta_b, coverage=cov_b)
        combined = emo.combine_4([a, b])
        self.assertEqual(combined.epochs.shape, (3, 4, 512))
        self.assertEqual(combined.meta["participant"].tolist(), ["A", "A", "EXT01"])
        self.assertEqual(set(combined.meta["domain"]), {"local", "external"})
        self.assertEqual(len(combined.coverage), 2)

    def test_empty_external_selection_returns_well_formed_empty_dataset(self) -> None:
        empty = emo.build_external_emotion_4([])
        self.assertEqual(empty.epochs.shape, (0, 4, int(base.WINDOW_S * base.FS)))
        self.assertEqual(len(empty.meta), 0)
        self.assertEqual(len(empty.coverage), 0)


if __name__ == "__main__":
    unittest.main()
