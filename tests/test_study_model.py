"""Tests for the pre-registered study model pipeline and dataset export helpers."""

from __future__ import annotations

import csv
import json
import math
import tempfile
import unittest
from pathlib import Path

import numpy as np
import pandas as pd

from analysis.build_features import build_session_features
from analysis.export_study_dataset import _condition_summary, _driving_rows_for_condition
from analysis.manipulation_check import run_manipulation_check
from analysis.train_study_model import (
    binary_metrics,
    cluster_bootstrap_balanced_accuracy,
    evaluate_exclusions,
    fit_predict_loso,
    load_config,
    train_study_model,
)


def _synthetic_dataset(participants=4, epochs=310, seed=7):
    config = load_config()
    features = config["features"]
    rng = np.random.RandomState(seed)
    rows = []
    for p_index in range(participants):
        alias = f"P{p_index + 1:02d}"
        offset = rng.normal(0, 0.4, len(features))
        order = "CALM_STRESS" if p_index % 2 == 0 else "STRESS_CALM"
        for condition in ("CALM", "STRESS"):
            for epoch in range(epochs):
                values = rng.normal(0, 0.6, len(features)) + offset
                if condition == "STRESS":
                    values[features.index("af7_theta_rel")] += 0.9
                    values[features.index("af7_tbr")] += 1.1
                    values[features.index("faa")] += 0.7
                    values[features.index("af7_alpha_rel")] -= 0.7
                    label3 = "STRESS_MODERATE" if epoch < 60 else "STRESS_HIGH"
                else:
                    label3 = "CALM"
                artifact = epoch % 97 == 0
                row = {
                    "participant_alias": alias,
                    "condition_order": order,
                    "segment_id": f"{alias}-{condition}",
                    "condition": condition,
                    "label_2class": condition,
                    "label_3class": label3,
                    "epoch_index": epoch,
                    "epoch_start_lsl_s": epoch,
                    "epoch_end_lsl_s": epoch + 2,
                    "epoch_length_s": 2,
                    "segment_start_lsl_s": 0,
                    "segment_end_lsl_s": epochs + 10,
                    "valid_channel_count": 4,
                    "bad_channels": "" if not artifact else "AF7",
                    "artifact_flag": str(artifact),
                    "quality_score": 100.0 if not artifact else 40.0,
                }
                for name, value in zip(features, values):
                    row[name] = float(value)
                rows.append(row)
    return pd.DataFrame(rows)


class StudyModelTests(unittest.TestCase):
    def test_binary_metrics(self):
        metrics = binary_metrics(np.array([0, 0, 1, 1]), np.array([0.1, 0.2, 0.8, 0.9]))
        self.assertAlmostEqual(metrics["balanced_accuracy"], 1.0)
        self.assertAlmostEqual(metrics["auroc"], 1.0)
        self.assertEqual(metrics["confusion_matrix"], [[2, 0], [0, 2]])
        self.assertAlmostEqual(metrics["sensitivity"], 1.0)

    def test_cluster_bootstrap(self):
        y = np.array([0, 0, 1, 1] * 4)
        prob = np.array([0.05, 0.1, 0.9, 0.95] * 4)
        groups = np.array(["A"] * 4 + ["B"] * 4 + ["C"] * 4 + ["D"] * 4)
        result = cluster_bootstrap_balanced_accuracy(y, prob, groups, 30, 42)
        self.assertEqual(result["n_valid"], 30)
        self.assertLessEqual(result["ci_low"], result["ci_high"])
        self.assertGreater(result["ci_low"], 0.9)

    def test_exclusions_require_70pct_and_5min(self):
        rows = []
        for alias, valid_count in (("P01", 310), ("P02", 100)):
            for condition in ("CALM", "STRESS"):
                for index in range(320):
                    rows.append(
                        {
                            "participant_alias": alias,
                            "condition": condition,
                            "valid": index < valid_count,
                            "condition_order": "CALM_STRESS",
                        }
                    )
        df = pd.DataFrame(rows)
        result = evaluate_exclusions(df, load_config())
        self.assertEqual(result["eligible"], ["P01"])
        self.assertTrue(result["below_minimum_sample"])

    def test_loso_does_not_learn_participant_specific_signal(self):
        # Each participant has their own sign for feature 0; a model trained on
        # other participants cannot know the held-out participant's sign. A
        # leakage-prone row-wise split would score much higher than chance here.
        rng = np.random.RandomState(3)
        n_participants, n_epochs, n_features = 12, 20, 4
        X, y, groups = [], [], []
        for p_index in range(n_participants):
            sign = 1.0 if p_index % 2 == 0 else -1.0
            offset = p_index * 10.0
            for epoch in range(n_epochs):
                label = 1 if epoch % 2 == 0 else 0
                features = rng.normal(0, 1.0, n_features)
                features[0] = offset
                features[1] = (5.0 if label == 1 else -5.0) * sign
                X.append(features)
                y.append(label)
                groups.append(f"P{p_index + 1:02d}")
        X = np.asarray(X)
        y = np.asarray(y)
        groups = np.asarray(groups)
        oof, chosen, folds = fit_predict_loso(
            X, y, groups, c_grid=[0.1, 1.0], inner_splits=3, seed=1, multiclass=False, classes=[0, 1]
        )
        self.assertEqual(len(oof), len(y))
        self.assertEqual(len(folds), n_participants)
        self.assertEqual(set(folds[0].keys()), {"held_out", "n_train", "n_test", "n_train_groups", "chosen_c"})
        accuracy = float(np.mean((oof >= 0.5).astype(int) == y))
        # Balanced accuracy should be near chance, definitely not near 1.
        self.assertLess(accuracy, 0.75)

    def test_manipulation_check(self):
        rows = []
        for index in range(6):
            alias = f"P{index + 1:02d}"
            order = "CALM_STRESS" if index % 2 == 0 else "STRESS_CALM"
            rows.append(
                {
                    "participant_alias": alias,
                    "condition_order": order,
                    "timepoint": "post_calm",
                    "stai6_raw": 10 + index * 0.2,
                    "sam_arousal": 4 + index * 0.1,
                    "sam_valence": 7 - index * 0.1,
                    "nasa_tlx_mean": 30,
                    "stress_rating": 2,
                    "demand_vs_normal": 2,
                }
            )
            rows.append(
                {
                    "participant_alias": alias,
                    "condition_order": order,
                    "timepoint": "post_stress",
                    "stai6_raw": 17 + index * 0.2,
                    "sam_arousal": 8 + index * 0.1,
                    "sam_valence": 3 - index * 0.1,
                    "nasa_tlx_mean": 65,
                    "stress_rating": 8,
                    "demand_vs_normal": 4,
                }
            )
        result = run_manipulation_check(rows)
        self.assertTrue(result["interpretation"]["manipulation_supported"])
        self.assertTrue(result["primary"]["stai6_raw"]["direction_ok"])
        self.assertTrue(result["primary"]["sam_valence"]["direction_ok"])
        self.assertLess(result["primary"]["stai6_raw"]["p_fdr"], 0.05)
        self.assertEqual(result["n_participants"], 6)

    def test_build_features_with_labels_and_three_class(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            raw_path = tmp / "S01_eeg_raw.csv"
            fs = 128.0
            duration = 110.0
            times = np.arange(0, duration, 1.0 / fs)
            rng = np.random.RandomState(5)
            signals = []
            for _ in range(4):
                signals.append(10.0 * np.sin(2 * math.pi * 10 * times) + 2.0 * np.sin(2 * math.pi * 4 * times) + rng.normal(0, 0.3, len(times)))
            with raw_path.open("w", newline="", encoding="utf-8") as handle:
                writer = csv.writer(handle)
                writer.writerow(["sample_index", "lsl_time_s", "host_time_iso", "af7", "af8", "tp9", "tp10"])
                for i, t in enumerate(times):
                    writer.writerow([i, f"{t:.6f}", "2026-01-01T00:00:00"] + [f"{ch[i]:.6f}" for ch in signals])
            labels = {
                "segments": [
                    {"id": "calm", "start_lsl_s": 0.0, "end_lsl_s": 40.0, "condition": "CALM"},
                    {"id": "stress", "start_lsl_s": 40.0, "end_lsl_s": 110.0, "condition": "STRESS"},
                ]
            }
            output = tmp / "S01_features.csv"
            stats = build_session_features(
                "S01", raw_path, output, labels=labels, trim=5.0, window=2.0, step=1.0
            )
            self.assertGreater(stats["rows_written"], 50)
            table = pd.read_csv(output)
            self.assertIn("label_2class", table.columns)
            self.assertIn("label_3class", table.columns)
            self.assertEqual(set(table["label_2class"]), {"CALM", "STRESS"})
            self.assertEqual(set(table["label_3class"]), {"CALM", "STRESS_MODERATE", "STRESS_HIGH"})
            self.assertEqual(len([c for c in table.columns if c.endswith("_rel")]), 20)
            self.assertIn("faa", table.columns)

    def test_small_training_run_end_to_end(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            df = _synthetic_dataset(participants=4, epochs=310)
            df.to_csv(tmp / "dataset.csv", index=False)
            config = load_config()
            config["primary"]["c_grid"] = [0.1, 1.0]
            config["three_class"]["c_grid"] = [0.1, 1.0]
            config["primary"]["inner_splits"] = 3
            metrics = train_study_model(
                dataset_path=tmp / "dataset.csv",
                out_dir=tmp / "out",
                config=config,
                questionnaire_path=None,
                driving_path=None,
                permutations=2,
                bootstrap=5,
                run_permutation=True,
                run_rf=False,
                n_jobs=1,
            )
            self.assertEqual(metrics["dataset"]["n_participants_primary"], 4)
            self.assertTrue(metrics["dataset"]["below_minimum_sample"])
            self.assertGreater(metrics["primary"]["metrics"]["balanced_accuracy"], 0.6)
            self.assertIsNotNone(metrics["primary"]["bootstrap_ci"]["ci_low"])
            self.assertEqual(metrics["primary"]["permutation"]["n_perm"], 2)
            self.assertTrue((tmp / "out" / "metrics.json").exists())
            self.assertTrue((tmp / "out" / "oof_predictions.csv").exists())
            self.assertTrue((tmp / "out" / "fig_confusion_matrix.png").exists())
            self.assertTrue((tmp / "out" / "model_primary.pkl").exists())
            self.assertIn("three_class", metrics)
            self.assertIn("personalisation", metrics)

    def test_export_helpers(self):
        rows = [{"artifact_flag": "False"}] * 310 + [{"artifact_flag": "True"}] * 2
        summary = _condition_summary(rows, 1.0)
        self.assertEqual(summary["valid_epochs"], 310)
        self.assertTrue(summary["passes_quality"])
        short = _condition_summary([{"artifact_flag": "False"}] * 100, 1.0)
        self.assertFalse(short["passes_quality"])

        telemetry = [
            {"timestamp_lsl_s": 1.0, "steering_raw": 0.3, "throttle_pct": 50.0, "brake_pct": 0.0},
            {"timestamp_lsl_s": 1.02, "steering_raw": -0.3, "throttle_pct": 60.0, "brake_pct": 0.0},
            {"timestamp_lsl_s": 1.04, "steering_raw": 0.3, "throttle_pct": 40.0, "brake_pct": 50.0},
        ]
        events = [
            {"timestamp_lsl_s": 1.03, "event_type": "HARD_BRAKE"},
            {"timestamp_lsl_s": 1.03, "event_type": "HARD_BRAKE"},
            {"timestamp_lsl_s": 99.0, "event_type": "HARD_BRAKE"},
        ]
        segments = [{"start_lsl_s": 0.0, "end_lsl_s": 2.0}]
        metrics = _driving_rows_for_condition(telemetry, events, segments)
        self.assertEqual(metrics["duration_s"], 2.0)
        self.assertEqual(metrics["telemetry_rows"], 3)
        self.assertEqual(metrics["hard_brake_count"], 2)
        self.assertEqual(metrics["steering_reversal_rate_per_min"], 60.0)


if __name__ == "__main__":
    unittest.main()
