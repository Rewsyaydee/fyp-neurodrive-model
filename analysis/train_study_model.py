#!/usr/bin/env python3
"""Pre-registered NeuroDrive study model (study/09_analysis_plan.md).

Primary analysis
----------------
2-class CALM vs STRESS driving, L2 logistic regression with balanced class
weights, 29 pre-specified EEG features, leave-one-subject-out (LOSO) outer CV
and inner GroupKFold tuning of C. Participant-level cluster bootstrap CI and a
block-swap permutation test (rerunning the complete pipeline) are reported.

Secondary analyses
------------------
- 3-class demand model: CALM / STRESS_MODERATE / STRESS_HIGH (multinomial).
- Personalisation: first 30% of each condition as calibration, test on 70%.
- Random forest sensitivity analysis.
- Pre-registered sensitivity checks (trim 60 s, per-participant standardisation,
  high SSQ exclusion, order-stratified).
- H5 driving correlations using G29-based metrics (exploratory).
- H1 manipulation check (imported from analysis.manipulation_check).

Usage:
    python analysis/train_study_model.py
    python analysis/train_study_model.py --permutations 200 --no-rf
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import platform
import subprocess
import sys
import time
import warnings
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import joblib  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from joblib import Parallel, delayed  # noqa: E402
from sklearn.ensemble import RandomForestClassifier  # noqa: E402
from sklearn.impute import SimpleImputer  # noqa: E402
from sklearn.linear_model import LogisticRegression  # noqa: E402
from sklearn.metrics import (  # noqa: E402
    accuracy_score,
    balanced_accuracy_score,
    brier_score_loss,
    confusion_matrix,
    f1_score,
    precision_score,
    recall_score,
    roc_auc_score,
    roc_curve,
)
from sklearn.model_selection import GridSearchCV, GroupKFold, LeaveOneGroupOut  # noqa: E402
from sklearn.pipeline import Pipeline  # noqa: E402
from sklearn.preprocessing import StandardScaler  # noqa: E402

import matplotlib  # noqa: E402

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from analysis.manipulation_check import (  # noqa: E402
    manipulation_markdown,
    read_questionnaires,
    run_manipulation_check,
)

try:
    from scipy import stats as scipy_stats
except Exception:  # pragma: no cover
    scipy_stats = None

warnings.filterwarnings("ignore", category=FutureWarning)
warnings.filterwarnings("ignore", category=UserWarning)

DEFAULT_CONFIG_PATH = ROOT / "config" / "study_model.json"
PRIMARY_COLUMNS = [
    "participant_alias",
    "condition_order",
    "segment_id",
    "condition",
    "label_2class",
    "label_3class",
    "epoch_start_lsl_s",
    "epoch_end_lsl_s",
    "segment_start_lsl_s",
    "segment_end_lsl_s",
    "artifact_flag",
]


# ----------------------------------------------------------------------
# Config / IO helpers
# ----------------------------------------------------------------------
def load_config(path: Path = DEFAULT_CONFIG_PATH) -> Dict[str, Any]:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def _resolve(path: str | Path) -> Path:
    p = Path(path)
    return p if p.is_absolute() else (ROOT / p)


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _git_commit() -> str:
    try:
        output = subprocess.check_output(
            ["git", "rev-parse", "HEAD"], cwd=str(ROOT), stderr=subprocess.DEVNULL
        )
        return output.decode().strip()
    except Exception:
        return ""


def _package_versions() -> Dict[str, str]:
    import sklearn

    versions = {
        "python": platform.python_version(),
        "numpy": np.__version__,
        "pandas": pd.__version__,
        "scikit-learn": sklearn.__version__,
    }
    try:
        import scipy

        versions["scipy"] = scipy.__version__
    except Exception:
        pass
    return versions


def _json_default(value: Any) -> Any:
    if isinstance(value, (np.integer,)):
        return int(value)
    if isinstance(value, (np.floating,)):
        return float(value)
    if isinstance(value, (np.bool_,)):
        return bool(value)
    if isinstance(value, np.ndarray):
        return value.tolist()
    raise TypeError(f"Cannot serialise {type(value)}")


def _write_json(path: Path, data: Any) -> None:
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False, default=_json_default), encoding="utf-8")


# ----------------------------------------------------------------------
# Data preparation
# ----------------------------------------------------------------------
def prepare_dataframe(dataset_path: Path, config: Dict[str, Any]) -> pd.DataFrame:
    if not dataset_path.exists():
        raise FileNotFoundError(f"dataset not found: {dataset_path}")
    df = pd.read_csv(dataset_path)
    df.columns = [str(column).strip() for column in df.columns]
    missing = [column for column in PRIMARY_COLUMNS if column not in df.columns]
    features = list(config["features"])
    missing += [column for column in features if column not in df.columns]
    if missing:
        raise ValueError("dataset is missing required columns: " + ", ".join(sorted(set(missing))))

    for column in (
        "participant_alias",
        "condition_order",
        "segment_id",
        "condition",
        "label_2class",
        "label_3class",
    ):
        df[column] = df[column].fillna("").astype(str).str.strip()
    df["label_2class"] = df["label_2class"].str.upper()
    df["label_3class"] = df["label_3class"].str.upper()
    df["condition"] = df["condition"].str.upper()
    df["condition_order"] = df["condition_order"].str.upper()
    df["participant_alias"] = df["participant_alias"].replace("", "UNKNOWN")
    artifact = df["artifact_flag"].astype(str).str.strip().str.lower()
    df["valid"] = ~artifact.isin(["true", "1", "yes", "1.0"])
    for column in (
        "epoch_start_lsl_s",
        "epoch_end_lsl_s",
        "segment_start_lsl_s",
        "segment_end_lsl_s",
    ):
        df[column] = pd.to_numeric(df[column], errors="coerce")
    for column in features:
        df[column] = pd.to_numeric(df[column], errors="coerce")
        df[column] = df[column].replace([np.inf, -np.inf], np.nan)
    return df


def evaluate_exclusions(df: pd.DataFrame, config: Dict[str, Any]) -> Dict[str, Any]:
    rules = config.get("exclusions", {})
    min_pct = float(rules.get("min_valid_epoch_pct", 70.0))
    min_seconds = float(rules.get("min_condition_seconds", 300.0))
    step = float(rules.get("epoch_step_s", 1.0))
    min_participants = int(rules.get("min_primary_participants", 12))
    participants: List[Dict[str, Any]] = []
    eligible: List[str] = []
    for alias in sorted(df["participant_alias"].unique()):
        part = df[df["participant_alias"] == alias]
        conditions: Dict[str, Any] = {}
        for condition in ("CALM", "STRESS"):
            sub = part[part["condition"] == condition]
            total = int(len(sub))
            valid = int(sub["valid"].sum())
            pct = (valid / total * 100.0) if total else 0.0
            seconds = valid * step
            ok = bool(total > 0 and pct >= min_pct and seconds >= min_seconds)
            conditions[condition] = {
                "epochs": total,
                "valid_epochs": valid,
                "valid_pct": round(pct, 1),
                "valid_seconds": round(seconds, 1),
                "passes": ok,
            }
        primary_ok = bool(conditions["CALM"]["passes"] and conditions["STRESS"]["passes"])
        if primary_ok:
            eligible.append(alias)
        participants.append(
            {
                "participant_alias": alias,
                "condition_order": str(part["condition_order"].iloc[0]) if len(part) else "",
                "conditions": conditions,
                "primary_eligible": primary_ok,
            }
        )
    return {
        "min_valid_epoch_pct": min_pct,
        "min_condition_seconds": min_seconds,
        "min_primary_participants": min_participants,
        "n_participants_total": len(participants),
        "n_primary_eligible": len(eligible),
        "below_minimum_sample": len(eligible) < min_participants,
        "eligible": eligible,
        "participants": participants,
    }


def primary_frame(df: pd.DataFrame, eligible: Sequence[str], positive: str, negative: str) -> pd.DataFrame:
    frame = df[
        df["participant_alias"].isin(eligible)
        & df["valid"]
        & df["condition"].isin([positive, negative])
        & df["label_2class"].isin([positive, negative])
    ].copy()
    frame = frame.reset_index(drop=True)
    return frame


# ----------------------------------------------------------------------
# Models
# ----------------------------------------------------------------------
def make_logistic_pipeline(C: float, seed: int, multiclass: bool = False) -> Pipeline:
    classifier = LogisticRegression(
        C=float(C),
        class_weight="balanced",
        solver="lbfgs" if multiclass else "liblinear",
        max_iter=5000,
        random_state=seed,
    )
    return Pipeline(
        [
            ("impute", SimpleImputer(strategy="median", keep_empty_features=True)),
            ("scale", StandardScaler()),
            ("clf", classifier),
        ]
    )


def _classes_of(estimator: Pipeline) -> List[Any]:
    return list(estimator.named_steps["clf"].classes_)


def fit_predict_loso(
    X: np.ndarray,
    y: np.ndarray,
    groups: np.ndarray,
    c_grid: Sequence[float],
    inner_splits: int,
    seed: int,
    multiclass: bool = False,
    classes: Optional[Sequence[Any]] = None,
    threshold: float = 0.5,
) -> Tuple[np.ndarray, Dict[str, float], List[Dict[str, Any]]]:
    """Leave-one-group-out predictions with inner GroupKFold tuning of C."""
    y = np.asarray(y)
    unique_groups = list(dict.fromkeys(groups.tolist()))
    if len(unique_groups) < 2:
        raise ValueError("LOSO requires at least two participant groups")
    if multiclass:
        class_list = list(classes) if classes is not None else sorted(set(y.tolist()))
        class_index = {label: index for index, label in enumerate(class_list)}
        oof = np.zeros((len(y), len(class_list)), dtype=float)
        scoring = "f1_macro"
    else:
        class_list = [0, 1]
        class_index = {0: 0, 1: 1}
        oof = np.zeros(len(y), dtype=float)
        scoring = "balanced_accuracy"

    chosen: Dict[str, float] = {}
    folds: List[Dict[str, Any]] = []
    for held_out in unique_groups:
        test_mask = groups == held_out
        train_mask = ~test_mask
        train_groups = groups[train_mask]
        n_train_groups = len(dict.fromkeys(train_groups.tolist()))
        c_values = [float(c) for c in c_grid]
        best_c = float(c_values[len(c_values) // 2]) if c_values else 1.0
        if n_train_groups >= 2 and len(c_values) > 1:
            inner = max(2, min(int(inner_splits), n_train_groups))
            search = GridSearchCV(
                make_logistic_pipeline(best_c, seed, multiclass=multiclass),
                param_grid={"clf__C": c_values},
                scoring=scoring,
                cv=GroupKFold(n_splits=inner),
                n_jobs=1,
                refit=True,
                error_score="raise",
            )
            search.fit(X[train_mask], y[train_mask], groups=train_groups)
            estimator = search.best_estimator_
            best_c = float(search.best_params_["clf__C"])
        else:
            estimator = make_logistic_pipeline(best_c, seed, multiclass=multiclass)
            estimator.fit(X[train_mask], y[train_mask])
        chosen[str(held_out)] = best_c
        proba = estimator.predict_proba(X[test_mask])
        estimator_classes = _classes_of(estimator)
        if multiclass:
            for label, index in class_index.items():
                if label in estimator_classes:
                    column = estimator_classes.index(label)
                    oof[test_mask, index] = proba[:, column]
        else:
            column = estimator_classes.index(1) if 1 in estimator_classes else None
            if column is not None:
                oof[test_mask] = proba[:, column]
        folds.append(
            {
                "held_out": str(held_out),
                "n_train": int(train_mask.sum()),
                "n_test": int(test_mask.sum()),
                "n_train_groups": n_train_groups,
                "chosen_c": best_c,
            }
        )
    return oof, chosen, folds


def fit_predict_rf_loso(
    X: np.ndarray,
    y: np.ndarray,
    groups: np.ndarray,
    max_depths: Sequence[Optional[int]],
    n_estimators: int,
    seed: int,
    inner_splits: int,
) -> Tuple[np.ndarray, Dict[str, Any], List[Dict[str, Any]]]:
    unique_groups = list(dict.fromkeys(groups.tolist()))
    oof = np.zeros(len(y), dtype=float)
    chosen: Dict[str, Any] = {}
    folds: List[Dict[str, Any]] = []
    depth_options = [None if d is None else int(d) for d in max_depths] or [None]
    for held_out in unique_groups:
        test_mask = groups == held_out
        train_mask = ~test_mask
        train_groups = groups[train_mask]
        n_train_groups = len(dict.fromkeys(train_groups.tolist()))
        best_depth: Optional[int] = None

        def build(depth: Optional[int]) -> Pipeline:
            return Pipeline(
                [
                    ("impute", SimpleImputer(strategy="median", keep_empty_features=True)),
                    ("scale", StandardScaler()),
                    (
                        "clf",
                        RandomForestClassifier(
                            n_estimators=int(n_estimators),
                            max_depth=depth,
                            class_weight="balanced",
                            random_state=seed,
                            n_jobs=-1,
                        ),
                    ),
                ]
            )

        if n_train_groups >= 2 and len(depth_options) > 1:
            inner = max(2, min(int(inner_splits), n_train_groups))
            search = GridSearchCV(
                build(None),
                param_grid={"clf__max_depth": depth_options},
                scoring="balanced_accuracy",
                cv=GroupKFold(n_splits=inner),
                n_jobs=1,
                refit=True,
                error_score="raise",
            )
            search.fit(X[train_mask], y[train_mask], groups=train_groups)
            estimator = search.best_estimator_
            best_depth = search.best_params_["clf__max_depth"]
        else:
            estimator = build(None)
            estimator.fit(X[train_mask], y[train_mask])
        chosen[str(held_out)] = best_depth
        proba = estimator.predict_proba(X[test_mask])
        estimator_classes = _classes_of(estimator)
        column = estimator_classes.index(1) if 1 in estimator_classes else None
        if column is not None:
            oof[test_mask] = proba[:, column]
        folds.append({"held_out": str(held_out), "chosen_max_depth": best_depth})
    return oof, chosen, folds


# ----------------------------------------------------------------------
# Metrics
# ----------------------------------------------------------------------
def binary_metrics(y_true: np.ndarray, y_prob: np.ndarray, threshold: float = 0.5) -> Dict[str, Any]:
    y_true = np.asarray(y_true).astype(int)
    y_prob = np.asarray(y_prob, dtype=float)
    y_pred = (y_prob >= threshold).astype(int)
    cm = confusion_matrix(y_true, y_pred, labels=[0, 1])
    tn, fp, fn, tp = [int(v) for v in cm.ravel()]
    sensitivity = tp / (tp + fn) if (tp + fn) else 0.0
    specificity = tn / (tn + fp) if (tn + fp) else 0.0
    result: Dict[str, Any] = {
        "n": int(len(y_true)),
        "n_calm": int((y_true == 0).sum()),
        "n_stress": int((y_true == 1).sum()),
        "threshold": threshold,
        "accuracy": round(float(accuracy_score(y_true, y_pred)), 4),
        "balanced_accuracy": round(float(balanced_accuracy_score(y_true, y_pred)), 4),
        "sensitivity": round(float(sensitivity), 4),
        "specificity": round(float(specificity), 4),
        "f1_macro": round(float(f1_score(y_true, y_pred, average="macro", zero_division=0)), 4),
        "f1_stress": round(float(f1_score(y_true, y_pred, pos_label=1, zero_division=0)), 4),
        "auroc": None,
        "brier": round(float(brier_score_loss(y_true, y_prob)), 4),
        "confusion_matrix": [[tn, fp], [fn, tp]],
    }
    if len(set(y_true.tolist())) == 2:
        result["auroc"] = round(float(roc_auc_score(y_true, y_prob)), 4)
    return result


def multiclass_metrics(
    y_true: np.ndarray, y_prob: np.ndarray, class_names: Sequence[str]
) -> Dict[str, Any]:
    y_true = np.asarray(y_true).astype(int)
    y_pred = np.argmax(y_prob, axis=1)
    labels = list(range(len(class_names)))
    cm = confusion_matrix(y_true, y_pred, labels=labels)
    per_class = {}
    for index, name in enumerate(class_names):
        per_class[name] = {
            "precision": round(float(precision_score(y_true == index, y_pred == index, zero_division=0)), 4),
            "recall": round(float(recall_score(y_true == index, y_pred == index, zero_division=0)), 4),
            "support": int((y_true == index).sum()),
        }
    result: Dict[str, Any] = {
        "n": int(len(y_true)),
        "classes": list(class_names),
        "accuracy": round(float(accuracy_score(y_true, y_pred)), 4),
        "balanced_accuracy": round(float(balanced_accuracy_score(y_true, y_pred)), 4),
        "macro_f1": round(float(f1_score(y_true, y_pred, average="macro", labels=labels, zero_division=0)), 4),
        "per_class": per_class,
        "confusion_matrix": cm.tolist(),
        "auroc_ovr": None,
    }
    try:
        if len(np.unique(y_true)) == len(class_names):
            from sklearn.preprocessing import label_binarize

            y_bin = label_binarize(y_true, classes=labels)
            result["auroc_ovr"] = round(
                float(roc_auc_score(y_bin, y_prob, average="macro", multi_class="ovr")), 4
            )
    except Exception:
        pass
    return result


def cluster_bootstrap_balanced_accuracy(
    y_true: np.ndarray,
    y_prob: np.ndarray,
    groups: np.ndarray,
    n_boot: int,
    seed: int,
    threshold: float = 0.5,
) -> Dict[str, Any]:
    y_true = np.asarray(y_true).astype(int)
    y_prob = np.asarray(y_prob, dtype=float)
    groups = np.asarray(groups)
    unique_groups = list(dict.fromkeys(groups.tolist()))
    if len(unique_groups) < 2 or n_boot <= 0:
        return {"n_boot": 0, "n_valid": 0, "ci_low": None, "ci_high": None, "note": "not enough groups"}
    index_by_group = {g: np.where(groups == g)[0] for g in unique_groups}
    rng = np.random.RandomState(seed)
    scores: List[float] = []
    for _ in range(int(n_boot)):
        sampled = rng.choice(len(unique_groups), size=len(unique_groups), replace=True)
        indices = np.concatenate([index_by_group[unique_groups[i]] for i in sampled])
        truth = y_true[indices]
        if len(set(truth.tolist())) < 2:
            continue
        pred = (y_prob[indices] >= threshold).astype(int)
        scores.append(float(balanced_accuracy_score(truth, pred)))
    if not scores:
        return {"n_boot": int(n_boot), "n_valid": 0, "ci_low": None, "ci_high": None, "note": "no valid resamples"}
    return {
        "n_boot": int(n_boot),
        "n_valid": len(scores),
        "ci_low": round(float(np.percentile(scores, 2.5)), 4),
        "ci_high": round(float(np.percentile(scores, 97.5)), 4),
        "bootstrap_mean": round(float(np.mean(scores)), 4),
        "bootstrap_sd": round(float(np.std(scores, ddof=1)), 4),
    }


def per_participant_table(
    frame: pd.DataFrame, y_prob: np.ndarray, threshold: float = 0.5
) -> List[Dict[str, Any]]:
    y_true = (frame["label_2class"].to_numpy() == "STRESS").astype(int)
    rows: List[Dict[str, Any]] = []
    for alias in sorted(frame["participant_alias"].unique()):
        mask = (frame["participant_alias"] == alias).to_numpy()
        metrics = binary_metrics(y_true[mask], y_prob[mask], threshold)
        rows.append(
            {
                "participant_alias": alias,
                "condition_order": str(frame.loc[mask, "condition_order"].iloc[0]) if mask.any() else "",
                "n_calm": metrics["n_calm"],
                "n_stress": metrics["n_stress"],
                "balanced_accuracy": metrics["balanced_accuracy"],
                "sensitivity": metrics["sensitivity"],
                "specificity": metrics["specificity"],
                "auroc": metrics["auroc"],
                "f1_macro": metrics["f1_macro"],
                "brier": metrics["brier"],
            }
        )
    return rows


def _single_permutation(
    X: np.ndarray,
    y: np.ndarray,
    groups: np.ndarray,
    group_values: List[Any],
    c_grid: Sequence[float],
    inner_splits: int,
    seed: int,
    threshold: float,
) -> float:
    rng = np.random.RandomState(seed)
    y_perm = np.asarray(y).copy()
    for group in group_values:
        if rng.rand() < 0.5:
            mask = groups == group
            y_perm[mask] = 1 - y_perm[mask]
    oof, _, _ = fit_predict_loso(
        X,
        y_perm,
        groups,
        c_grid,
        inner_splits,
        seed,
        multiclass=False,
        classes=[0, 1],
        threshold=threshold,
    )
    return float(balanced_accuracy_score(y_perm, (oof >= threshold).astype(int)))


def permutation_test(
    X: np.ndarray,
    y: np.ndarray,
    groups: np.ndarray,
    c_grid: Sequence[float],
    inner_splits: int,
    n_perm: int,
    seed: int,
    observed: float,
    threshold: float = 0.5,
    n_jobs: int = 1,
) -> Dict[str, Any]:
    if n_perm <= 0:
        return {"n_perm": 0, "p_value": None, "note": "permutation test disabled"}
    group_values = list(dict.fromkeys(groups.tolist()))
    metrics = Parallel(n_jobs=int(n_jobs))(
        delayed(_single_permutation)(
            X, y, groups, group_values, list(c_grid), inner_splits, seed + index + 1, threshold
        )
        for index in range(int(n_perm))
    )
    metrics_arr = np.asarray(metrics, dtype=float)
    exceed = int(np.sum(metrics_arr >= observed - 1e-12))
    p_value = (1.0 + exceed) / (1.0 + len(metrics_arr))
    return {
        "n_perm": int(n_perm),
        "observed": round(float(observed), 4),
        "p_value": round(float(p_value), 4),
        "n_ge_observed": exceed,
        "null_mean": round(float(np.mean(metrics_arr)), 4),
        "null_sd": round(float(np.std(metrics_arr, ddof=1)), 4) if len(metrics_arr) > 1 else 0.0,
        "null_p025": round(float(np.percentile(metrics_arr, 2.5)), 4),
        "null_p975": round(float(np.percentile(metrics_arr, 97.5)), 4),
    }


# ----------------------------------------------------------------------
# Secondary analyses
# ----------------------------------------------------------------------
def run_three_class(
    df: pd.DataFrame, eligible: Sequence[str], config: Dict[str, Any], seed: int
) -> Dict[str, Any]:
    settings = config["three_class"]
    classes = list(settings["classes"])
    feature_names = list(config["features"])
    frame = df[
        df["participant_alias"].isin(eligible)
        & df["valid"]
        & df["label_3class"].isin(classes)
    ].copy().reset_index(drop=True)
    if len(frame) == 0:
        return {"skipped": "no epochs with 3-class labels"}
    present = [c for c in classes if c in set(frame["label_3class"])]
    if len(present) < 2:
        return {"skipped": "fewer than two demand classes present"}
    class_index = {label: index for index, label in enumerate(classes)}
    y = frame["label_3class"].map(class_index).astype(int).to_numpy()
    # Reindex present classes to 0..k-1 so argmax aligns with `present`.
    remap = {original: new for new, original in enumerate([class_index[c] for c in present])}
    y = np.asarray([remap[value] for value in y], dtype=int)
    X = frame[feature_names].to_numpy(dtype=float)
    groups = frame["participant_alias"].to_numpy()
    oof, chosen, folds = fit_predict_loso(
        X,
        y,
        groups,
        settings["c_grid"],
        int(settings.get("inner_splits", 5)),
        seed,
        multiclass=True,
        classes=list(range(len(present))),
    )
    metrics = multiclass_metrics(y, oof, present)
    rows = []
    for alias in sorted(frame["participant_alias"].unique()):
        mask = (frame["participant_alias"] == alias).to_numpy()
        local = multiclass_metrics(y[mask], oof[mask], present) if mask.any() else {}
        rows.append(
            {
                "participant_alias": alias,
                "n": int(mask.sum()),
                "balanced_accuracy": local.get("balanced_accuracy"),
                "macro_f1": local.get("macro_f1"),
                "accuracy": local.get("accuracy"),
            }
        )
    return {
        "classes": present,
        "metrics": metrics,
        "per_participant": rows,
        "chosen_c": chosen,
        "folds": len(folds),
        "n_participants": int(frame["participant_alias"].nunique()),
    }


def run_personalisation(
    frame: pd.DataFrame,
    X: np.ndarray,
    y: np.ndarray,
    oof: np.ndarray,
    chosen_c: Dict[str, float],
    config: Dict[str, Any],
    seed: int,
    threshold: float,
) -> Dict[str, Any]:
    settings = config.get("personalisation", {})
    fraction = float(settings.get("calibration_fraction", 0.3))
    min_cal = int(settings.get("min_calibration_epochs", 30))
    rows: List[Dict[str, Any]] = []
    for alias in sorted(frame["participant_alias"].unique()):
        mask = (frame["participant_alias"] == alias).to_numpy()
        part = frame.loc[mask].copy()
        part["_row"] = np.where(mask)[0]
        cal_frames = []
        test_frames = []
        skipped = ""
        for condition in ("CALM", "STRESS"):
            cond = part[part["condition"] == condition].sort_values("epoch_start_lsl_s")
            n = len(cond)
            n_cal = int(math.floor(n * fraction))
            if n_cal < min_cal or n - n_cal < 5:
                skipped = f"{condition}: too few calibration/test epochs (n={n}, n_cal={n_cal})"
                break
            cal_frames.append(cond.iloc[:n_cal])
            test_frames.append(cond.iloc[n_cal:])
        if skipped:
            rows.append({"participant_alias": alias, "skipped": skipped})
            continue
        calibration = pd.concat(cal_frames)
        test = pd.concat(test_frames)
        X_cal = X[calibration["_row"].to_numpy()]
        y_cal = (calibration["label_2class"].to_numpy() == "STRESS").astype(int)
        X_test = X[test["_row"].to_numpy()]
        y_test = (test["label_2class"].to_numpy() == "STRESS").astype(int)
        test_rows = test["_row"].to_numpy()
        c_value = float(chosen_c.get(alias, 1.0))
        estimator = make_logistic_pipeline(c_value, seed, multiclass=False)
        estimator.fit(X_cal, y_cal)
        clf = estimator.named_steps["clf"]
        if 1 in list(clf.classes_):
            prob = estimator.predict_proba(X_test)[:, list(clf.classes_).index(1)]
        else:
            prob = np.zeros(len(X_test))
        pred_personal = (prob >= threshold).astype(int)
        pred_loso = (oof[test_rows] >= threshold).astype(int)
        rows.append(
            {
                "participant_alias": alias,
                "n_calibration": int(len(calibration)),
                "n_test": int(len(test)),
                "c": c_value,
                "personalised_balanced_accuracy": round(float(balanced_accuracy_score(y_test, pred_personal)), 4),
                "loso_balanced_accuracy": round(float(balanced_accuracy_score(y_test, pred_loso)), 4),
                "difference": round(
                    float(balanced_accuracy_score(y_test, pred_personal) - balanced_accuracy_score(y_test, pred_loso)),
                    4,
                ),
            }
        )
    usable = [row for row in rows if "difference" in row]
    result: Dict[str, Any] = {
        "note": "Within-subject calibration analysis, not independent validation.",
        "calibration_fraction": fraction,
        "min_calibration_epochs": min_cal,
        "n_participants": len(usable),
        "participants": rows,
        "mean_personalised_balanced_accuracy": None,
        "mean_loso_balanced_accuracy": None,
        "mean_difference": None,
        "difference_ci": None,
    }
    if usable:
        personal = np.asarray([row["personalised_balanced_accuracy"] for row in usable], dtype=float)
        loso = np.asarray([row["loso_balanced_accuracy"] for row in usable], dtype=float)
        diff = personal - loso
        result["mean_personalised_balanced_accuracy"] = round(float(personal.mean()), 4)
        result["mean_loso_balanced_accuracy"] = round(float(loso.mean()), 4)
        result["mean_difference"] = round(float(diff.mean()), 4)
        if len(diff) >= 2 and scipy_stats is not None:
            rng = np.random.RandomState(seed)
            boots = [
                float(rng.choice(diff, size=len(diff), replace=True).mean())
                for _ in range(1000)
            ]
            result["difference_ci"] = [
                round(float(np.percentile(boots, 2.5)), 4),
                round(float(np.percentile(boots, 97.5)), 4),
            ]
    return result


def run_quick_primary(
    frame: pd.DataFrame, config: Dict[str, Any], seed: int, label: str = ""
) -> Dict[str, Any]:
    """Run the primary LOSO metrics on an already-filtered frame (no CI/permutation)."""
    if frame is None or len(frame) == 0:
        return {"label": label, "skipped": "empty subset"}
    if frame["participant_alias"].nunique() < 2:
        return {"label": label, "skipped": "fewer than 2 participants in subset"}
    frame = frame.reset_index(drop=True)
    features = list(config["features"])
    if frame[features].isna().all().all():
        return {"label": label, "skipped": "no features"}
    X = frame[features].to_numpy(dtype=float)
    y = (frame["label_2class"].to_numpy() == "STRESS").astype(int)
    groups = frame["participant_alias"].to_numpy()
    if len(set(y.tolist())) < 2:
        return {"label": label, "skipped": "single class in subset"}
    settings = config["primary"]
    oof, _, _ = fit_predict_loso(
        X, y, groups, settings["c_grid"], int(settings.get("inner_splits", 5)), seed
    )
    metrics = binary_metrics(y, oof, float(settings.get("threshold", 0.5)))
    return {
        "label": label,
        "n_participants": int(frame["participant_alias"].nunique()),
        "metrics": metrics,
    }


def run_sensitivities(
    df: pd.DataFrame,
    frame: pd.DataFrame,
    X: np.ndarray,
    y: np.ndarray,
    groups: np.ndarray,
    config: Dict[str, Any],
    seed: int,
    questionnaire_rows: Optional[List[Dict[str, Any]]],
) -> Dict[str, Any]:
    settings = config.get("sensitivity", {})
    trim_s = float(settings.get("trim_seconds", 60.0))
    results: Dict[str, Any] = {}

    # 1. Approximate trim 60 s (epochs must be >= 60 s from both segment ends).
    if "segment_start_lsl_s" in frame.columns and "segment_end_lsl_s" in frame.columns and "epoch_start_lsl_s" in frame.columns and "epoch_end_lsl_s" in frame.columns:
        mask = (
            (frame["epoch_start_lsl_s"] - frame["segment_start_lsl_s"] >= trim_s - 1e-6)
            & (frame["segment_end_lsl_s"] - frame["epoch_end_lsl_s"] >= trim_s - 1e-6)
        ).to_numpy()
        subset = frame.loc[mask].copy()
        results["trim_60s"] = run_quick_primary(subset, config, seed, "trim 60 s at each segment end")
    else:
        results["trim_60s"] = {"skipped": "segment boundary columns unavailable"}

    # 2. Per-participant standardisation before pooling.
    frame_std = frame.copy()
    features = list(config["features"])
    X_std = X.copy()
    for alias in sorted(frame_std["participant_alias"].unique()):
        mask = (frame_std["participant_alias"] == alias).to_numpy()
        block = X_std[mask]
        with np.errstate(invalid="ignore"):
            mean = np.nanmean(block, axis=0)
            std = np.nanstd(block, axis=0)
        std = np.where(np.isfinite(std) & (std > 1e-9), std, 1.0)
        mean = np.where(np.isfinite(mean), mean, 0.0)
        X_std[mask] = (block - mean) / std
    if len(set(y.tolist())) == 2:
        settings_primary = config["primary"]
        oof, _, _ = fit_predict_loso(
            X_std, y, groups, settings_primary["c_grid"], int(settings_primary.get("inner_splits", 5)), seed
        )
        results["per_participant_standardisation"] = {
            "label": "per-participant feature standardisation",
            "n_participants": int(frame["participant_alias"].nunique()),
            "metrics": binary_metrics(y, oof, float(settings_primary.get("threshold", 0.5))),
        }
    else:
        results["per_participant_standardisation"] = {"skipped": "single class"}

    # 3. Exclude participants with high simulator-sickness scores.
    if questionnaire_rows:
        threshold_total = int(settings.get("ssq_total_threshold", 10))
        flagged: set[str] = set()
        for row in questionnaire_rows:
            if str(row.get("timepoint") or "").strip() != "post_session":
                continue
            alias = str(row.get("participant_alias") or "").strip()
            try:
                total = float(row.get("ssq_total"))
            except (TypeError, ValueError):
                total = None
            flag = str(row.get("ssq_any_flag") or "").strip().lower() in ("1", "true", "yes")
            if total is not None and (total >= threshold_total or flag):
                flagged.add(alias)
        subset = frame[~frame["participant_alias"].isin(flagged)].copy()
        results["exclude_high_ssq"] = run_quick_primary(
            subset, config, seed, "exclude SSQ total >= 10 or any flagged item"
        )
        results["exclude_high_ssq"]["excluded_aliases"] = sorted(flagged)
    else:
        results["exclude_high_ssq"] = {"skipped": "questionnaire table unavailable"}

    # 4. Order-stratified metrics.
    for order in ("CALM_STRESS", "STRESS_CALM"):
        subset = frame[frame["condition_order"] == order].copy()
        results[f"order_{order}"] = run_quick_primary(
            subset, config, seed, f"condition order {order}"
        )

    results["artifact_threshold_pm20"] = {
        "skipped": "requires re-extraction from raw EEG: run analysis/export_study_dataset.py "
        "--artifact-scale 0.8 and 1.2 into separate folders, then train_study_model.py on each"
    }
    return results


def run_driving_correlations(
    driving_path: Optional[Path],
    questionnaire_rows: Optional[List[Dict[str, Any]]],
    config: Dict[str, Any],
    seed: int,
) -> Optional[Dict[str, Any]]:
    if driving_path is None or not Path(driving_path).exists() or not questionnaire_rows:
        return None
    try:
        driving = pd.read_csv(driving_path)
    except Exception:
        return None
    if driving.empty:
        return None
    metrics_to_test = [
        "steering_reversal_rate_per_min",
        "throttle_sd",
        "brake_sd",
        "hard_brake_count",
        "steer_reversal_count",
        "throttle_drop_count",
    ]
    anxiety_vars = ["stai6_raw", "sam_arousal"]
    by_alias_q: Dict[str, Dict[str, Dict[str, Any]]] = {}
    for row in questionnaire_rows:
        alias = str(row.get("participant_alias") or "").strip()
        tp = str(row.get("timepoint") or "").strip()
        if alias and tp:
            by_alias_q.setdefault(alias, {})[tp] = row
    by_alias_d: Dict[str, Dict[str, Dict[str, Any]]] = {}
    for _, row in driving.iterrows():
        alias = str(row.get("participant_alias") or "").strip()
        condition = str(row.get("condition") or "").strip().upper()
        if alias and condition:
            by_alias_d.setdefault(alias, {})[condition] = row.to_dict()

    aliases = sorted(set(by_alias_q) & set(by_alias_d))
    correlations: List[Dict[str, Any]] = []
    for anxiety_var in anxiety_vars:
        family_p: List[Optional[float]] = []
        family_rows: List[Dict[str, Any]] = []
        for metric in metrics_to_test:
            xs: List[float] = []
            ys: List[float] = []
            for alias in aliases:
                calm_q = by_alias_q[alias].get("post_calm") or {}
                stress_q = by_alias_q[alias].get("post_stress") or {}
                calm_d = by_alias_d[alias].get("CALM") or {}
                stress_d = by_alias_d[alias].get("STRESS") or {}
                try:
                    a_calm = float(calm_q.get(anxiety_var))
                    a_stress = float(stress_q.get(anxiety_var))
                    m_calm = float(calm_d.get(metric))
                    m_stress = float(stress_d.get(metric))
                except (TypeError, ValueError):
                    continue
                if not all(math.isfinite(v) for v in (a_calm, a_stress, m_calm, m_stress)):
                    continue
                xs.append(a_stress - a_calm)
                ys.append(m_stress - m_calm)
            row = {
                "anxiety": anxiety_var,
                "metric": metric,
                "n": len(xs),
                "rho": None,
                "p": None,
                "p_fdr": None,
                "ci_low": None,
                "ci_high": None,
            }
            if len(xs) >= 5 and len(set(xs)) > 1 and len(set(ys)) > 1 and scipy_stats is not None:
                rho, p = scipy_stats.spearmanr(xs, ys)
                rho = float(rho)
                row["rho"] = round(rho, 4)
                row["p"] = round(float(p), 6)
                rng = np.random.RandomState(seed)
                boots: List[float] = []
                for _ in range(1000):
                    idx = rng.choice(len(xs), size=len(xs), replace=True)
                    if len(set(xs[i] for i in idx)) < 2 or len(set(ys[i] for i in idx)) < 2:
                        continue
                    b_rho, _ = scipy_stats.spearmanr([xs[i] for i in idx], [ys[i] for i in idx])
                    if math.isfinite(float(b_rho)):
                        boots.append(float(b_rho))
                if boots:
                    row["ci_low"] = round(float(np.percentile(boots, 2.5)), 4)
                    row["ci_high"] = round(float(np.percentile(boots, 97.5)), 4)
                family_p.append(row["p"])
            else:
                family_p.append(None)
            family_rows.append(row)
        from analysis.manipulation_check import _bh_fdr

        adjusted = _bh_fdr(family_p)
        for row, adj in zip(family_rows, adjusted):
            row["p_fdr"] = round(adj, 6) if adj is not None else None
        correlations.extend(family_rows)
    return {
        "note": "Exploratory H5 analysis; G29 input-based metrics only (no speed/lane/collision telemetry). "
        "Changes are stress minus calm; Spearman across participants; BH-FDR within each anxiety family.",
        "n_participants": len(aliases),
        "correlations": correlations,
    }


# ----------------------------------------------------------------------
# Figures
# ----------------------------------------------------------------------
def _save_confusion_matrix(metrics: Dict[str, Any], path: Path) -> None:
    cm = np.asarray(metrics["confusion_matrix"])
    fig, ax = plt.subplots(figsize=(4.2, 3.6))
    im = ax.imshow(cm, cmap="Blues")
    ax.set_xticks([0, 1], ["CALM", "STRESS"])
    ax.set_yticks([0, 1], ["CALM", "STRESS"])
    ax.set_xlabel("Predicted")
    ax.set_ylabel("True")
    ax.set_title(f"LOSO confusion matrix\nbalanced acc = {metrics['balanced_accuracy']:.3f}")
    for i in range(2):
        for j in range(2):
            ax.text(j, i, str(int(cm[i, j])), ha="center", va="center",
                    color="white" if cm[i, j] > cm.max() / 2 else "black")
    fig.colorbar(im, ax=ax, fraction=0.046, pad=0.04)
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


def _save_roc(y_true: np.ndarray, y_prob: np.ndarray, metrics: Dict[str, Any], path: Path) -> None:
    if len(set(y_true.tolist())) < 2:
        return
    fpr, tpr, _ = roc_curve(y_true, y_prob)
    fig, ax = plt.subplots(figsize=(4.2, 3.8))
    ax.plot(fpr, tpr, label=f"LOSO (AUROC = {metrics.get('auroc'):.3f})")
    ax.plot([0, 1], [0, 1], linestyle="--", color="grey", label="chance")
    ax.set_xlabel("False positive rate")
    ax.set_ylabel("True positive rate")
    ax.set_title("ROC curve (pooled out-of-fold predictions)")
    ax.legend(loc="lower right", fontsize=8)
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


def _save_per_participant(rows: List[Dict[str, Any]], path: Path, threshold: float = 0.5) -> None:
    usable = [row for row in rows if row.get("balanced_accuracy") is not None]
    if not usable:
        return
    usable.sort(key=lambda row: row["balanced_accuracy"])
    fig, ax = plt.subplots(figsize=(6.4, max(2.8, 0.28 * len(usable) + 1.2)))
    ax.barh([row["participant_alias"] for row in usable], [row["balanced_accuracy"] for row in usable], color="#ff85a2")
    ax.axvline(threshold, color="grey", linestyle="--", linewidth=1)
    ax.set_xlim(0, 1)
    ax.set_xlabel("Balanced accuracy (held-out participant)")
    ax.set_title("Per-participant LOSO balanced accuracy")
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


def _save_coefficients(coefficients: Dict[str, float], path: Path) -> None:
    if not coefficients:
        return
    items = sorted(coefficients.items(), key=lambda item: item[1])
    fig, ax = plt.subplots(figsize=(6.4, max(3.0, 0.22 * len(items) + 1.2)))
    colors = ["#4ade80" if value < 0 else "#f87171" for _, value in items]
    ax.barh([name for name, _ in items], [value for _, value in items], color=colors)
    ax.axvline(0, color="black", linewidth=0.8)
    ax.set_xlabel("Standardised coefficient (positive = STRESS)")
    ax.set_title("Primary model coefficients (final fit, interpretation only)")
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


def _save_manipulation(result: Dict[str, Any], path: Path) -> None:
    metrics = result.get("primary") or {}
    keys = [key for key in ("stai6_raw", "sam_arousal", "sam_valence") if key in metrics]
    if not keys:
        return
    calm = [metrics[key]["calm_mean"] or 0.0 for key in keys]
    stress = [metrics[key]["stress_mean"] or 0.0 for key in keys]
    labels = [metrics[key]["label"] for key in keys]
    x = np.arange(len(keys))
    fig, ax = plt.subplots(figsize=(5.6, 3.4))
    ax.bar(x - 0.18, calm, width=0.36, label="Post-calm", color="#4ade80")
    ax.bar(x + 0.18, stress, width=0.36, label="Post-stress", color="#f87171")
    ax.set_xticks(x, labels)
    ax.set_ylabel("Score")
    ax.set_title("Manipulation check (mean self-report)")
    ax.legend(fontsize=8)
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


# ----------------------------------------------------------------------
# Main training routine
# ----------------------------------------------------------------------
def train_study_model(
    dataset_path: Path,
    out_dir: Path,
    config: Dict[str, Any],
    questionnaire_path: Optional[Path] = None,
    driving_path: Optional[Path] = None,
    permutations: Optional[int] = None,
    bootstrap: Optional[int] = None,
    run_permutation: bool = True,
    run_rf: bool = True,
    n_jobs: Optional[int] = None,
    seed_override: Optional[int] = None,
) -> Dict[str, Any]:
    started = time.time()
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    seed = int(seed_override if seed_override is not None else config.get("random_seed", 42))
    features = list(config["features"])
    primary_cfg = config["primary"]
    threshold = float(primary_cfg.get("threshold", 0.5))
    c_grid = list(primary_cfg["c_grid"])
    inner_splits = int(primary_cfg.get("inner_splits", 5))

    df = prepare_dataframe(dataset_path, config)
    exclusions = evaluate_exclusions(df, config)
    eligible = exclusions["eligible"]
    if len(eligible) < 2:
        raise RuntimeError(
            f"Only {len(eligible)} participant(s) pass the pre-registered condition rules "
            f"(>= 70% valid epochs and >= 5 min per condition). Collect/label more sessions first."
        )
    frame = primary_frame(df, eligible, "STRESS", "CALM")
    if frame.empty or frame["label_2class"].nunique() < 2:
        raise RuntimeError("No usable CALM/STRESS rows after exclusions.")
    X = frame[features].to_numpy(dtype=float)
    y = (frame["label_2class"].to_numpy() == "STRESS").astype(int)
    groups = frame["participant_alias"].to_numpy()

    # Primary LOSO
    oof, chosen_c, folds = fit_predict_loso(
        X, y, groups, c_grid, inner_splits, seed, multiclass=False, classes=[0, 1], threshold=threshold
    )
    primary_metrics = binary_metrics(y, oof, threshold)
    bootstrap_n = int(bootstrap if bootstrap is not None else config.get("bootstrap", {}).get("n", 1000))
    ci = cluster_bootstrap_balanced_accuracy(y, oof, groups, bootstrap_n, int(config.get("bootstrap", {}).get("seed", seed)), threshold)

    perm_cfg = config.get("permutation", {})
    n_perm = int(permutations if permutations is not None else perm_cfg.get("n", 1000))
    jobs = int(n_jobs if n_jobs is not None else perm_cfg.get("n_jobs", 1))
    if run_permutation and n_perm > 0:
        permutation = permutation_test(
            X, y, groups, c_grid, inner_splits, n_perm,
            int(perm_cfg.get("seed", seed)), primary_metrics["balanced_accuracy"], threshold, jobs,
        )
    else:
        permutation = {"n_perm": 0, "p_value": None, "note": "permutation test disabled"}

    per_participant = per_participant_table(frame, oof, threshold)

    # Baselines
    majority_class = int(np.bincount(y).argmax())
    majority_prob = np.full(len(y), 1.0 if majority_class == 1 else 0.0)
    majority_metrics = binary_metrics(y, majority_prob, threshold)
    small_features = list(config.get("small_feature_set", []))
    baseline_small: Dict[str, Any] = {"skipped": "small feature set unavailable"}
    if small_features and all(column in frame.columns for column in small_features):
        X_small = frame[small_features].to_numpy(dtype=float)
        oof_small, _, _ = fit_predict_loso(
            X_small, y, groups, c_grid, inner_splits, seed, multiclass=False, classes=[0, 1], threshold=threshold
        )
        baseline_small = binary_metrics(y, oof_small, threshold)
        baseline_small["features"] = small_features

    # Secondary analyses
    three_class = run_three_class(df, eligible, config, seed)
    personalisation = run_personalisation(frame, X, y, oof, chosen_c, config, seed, threshold)

    rf_cfg = config.get("random_forest", {})
    random_forest: Dict[str, Any] = {"skipped": "disabled"}
    if run_rf:
        oof_rf, chosen_rf, folds_rf = fit_predict_rf_loso(
            X, y, groups,
            rf_cfg.get("max_depth_grid", [None, 5, 10]),
            int(rf_cfg.get("n_estimators", 500)),
            int(rf_cfg.get("seed", seed)),
            inner_splits,
        )
        random_forest = {
            "metrics": binary_metrics(y, oof_rf, threshold),
            "chosen_max_depth": chosen_rf,
            "folds": len(folds_rf),
            "feature_set": "29 primary features",
        }

    # Final interpretable model + coefficients
    final_estimator: Optional[Pipeline] = None
    coefficients: Dict[str, float] = {}
    try:
        unique_groups = list(dict.fromkeys(groups.tolist()))
        if len(unique_groups) >= 2:
            inner = max(2, min(inner_splits, len(unique_groups)))
            search = GridSearchCV(
                make_logistic_pipeline(1.0, seed),
                param_grid={"clf__C": [float(c) for c in c_grid]},
                scoring="balanced_accuracy",
                cv=GroupKFold(n_splits=inner),
                n_jobs=1,
                refit=True,
                error_score="raise",
            )
            search.fit(X, y, groups=groups)
            final_estimator = search.best_estimator_
        else:
            final_estimator = make_logistic_pipeline(1.0, seed)
            final_estimator.fit(X, y)
        clf = final_estimator.named_steps["clf"]
        if hasattr(clf, "coef_"):
            coefficients = {
                name: round(float(value), 5)
                for name, value in zip(features, np.asarray(clf.coef_).ravel())
            }
        joblib.dump(final_estimator, out_dir / "model_primary.pkl")
    except Exception as exc:
        warnings.warn(f"final model fit failed: {exc}")

    # Questionnaires + manipulation check
    questionnaire_rows: Optional[List[Dict[str, Any]]] = None
    manipulation: Optional[Dict[str, Any]] = None
    if questionnaire_path is not None and Path(questionnaire_path).exists():
        try:
            questionnaire_rows = read_questionnaires(Path(questionnaire_path))
            manipulation = run_manipulation_check(questionnaire_rows)
        except Exception as exc:
            manipulation = {"error": str(exc)}

    sensitivities = run_sensitivities(df, frame, X, y, groups, config, seed, questionnaire_rows)
    driving_corr = run_driving_correlations(driving_path, questionnaire_rows, config, seed)

    # Save predictions / tables
    predictions = frame[
        ["participant_alias", "condition_order", "segment_id", "condition", "label_2class", "epoch_start_lsl_s"]
    ].copy()
    predictions["y_true"] = y
    predictions["y_prob_stress"] = np.round(oof, 6)
    predictions["y_pred"] = (oof >= threshold).astype(int)
    predictions.to_csv(out_dir / "oof_predictions.csv", index=False)
    pd.DataFrame(per_participant).to_csv(out_dir / "per_participant.csv", index=False)
    pd.DataFrame(folds).to_csv(out_dir / "fold_metrics.csv", index=False)

    # Figures
    _save_confusion_matrix(primary_metrics, out_dir / "fig_confusion_matrix.png")
    _save_roc(y, oof, primary_metrics, out_dir / "fig_roc_curve.png")
    _save_per_participant(per_participant, out_dir / "fig_per_participant.png", threshold)
    _save_coefficients(coefficients, out_dir / "fig_coefficients.png")
    if manipulation and "primary" in manipulation:
        _save_manipulation(manipulation, out_dir / "fig_manipulation_check.png")
        _write_json(out_dir / "manipulation_check.json", manipulation)
        (out_dir / "manipulation_check.md").write_text(manipulation_markdown(manipulation), encoding="utf-8")

    # Run manifest
    dataset_manifest_path = _resolve(config.get("paths", {}).get("manifest", ""))
    run_manifest = {
        "created_at": datetime.now().isoformat(timespec="seconds"),
        "duration_seconds": round(time.time() - started, 1),
        "dataset": {
            "path": str(dataset_path),
            "sha256": _sha256(dataset_path),
            "manifest": str(dataset_manifest_path) if dataset_manifest_path.exists() else None,
        },
        "questionnaires": {
            "path": str(questionnaire_path) if questionnaire_path else None,
            "sha256": _sha256(Path(questionnaire_path)) if questionnaire_path and Path(questionnaire_path).exists() else None,
        },
        "git_commit": _git_commit(),
        "versions": _package_versions(),
        "seed": seed,
        "permutations": n_perm if run_permutation else 0,
        "bootstrap": bootstrap_n,
    }
    _write_json(out_dir / "run_manifest.json", run_manifest)
    _write_json(out_dir / "config_snapshot.json", config)

    metrics = {
        "generated_at": run_manifest["created_at"],
        "dataset": {
            "n_rows_total": int(len(df)),
            "n_rows_primary": int(len(frame)),
            "n_participants_total": exclusions["n_participants_total"],
            "n_participants_primary": len(eligible),
            "below_minimum_sample": exclusions["below_minimum_sample"],
            "exclusions": exclusions,
        },
        "manipulation_check": manipulation,
        "primary": {
            "metrics": primary_metrics,
            "bootstrap_ci": ci,
            "permutation": permutation,
            "per_participant": per_participant,
            "fold_metrics": folds,
            "chosen_c": chosen_c,
            "coefficients": coefficients,
            "final_model": "model_primary.pkl" if final_estimator is not None else None,
        },
        "baselines": {"majority_class": majority_metrics, "small_feature_set": baseline_small},
        "three_class": three_class,
        "personalisation": personalisation,
        "random_forest": random_forest,
        "sensitivity": sensitivities,
        "driving_correlations": driving_corr,
        "run": run_manifest,
    }
    _write_json(out_dir / "metrics.json", metrics)
    return metrics


def print_summary(metrics: Dict[str, Any]) -> None:
    primary = metrics["primary"]
    m = primary["metrics"]
    ci = primary["bootstrap_ci"]
    perm = primary["permutation"]
    print("=" * 64)
    print("NeuroDrive study model - pre-registered analysis")
    print("=" * 64)
    print(
        f"Primary participants: {metrics['dataset']['n_participants_primary']} "
        f"(total {metrics['dataset']['n_participants_total']}), rows: {metrics['dataset']['n_rows_primary']}"
    )
    if metrics["dataset"]["below_minimum_sample"]:
        print("WARNING: below the pre-registered minimum of 12 primary-eligible participants.")
    print(
        f"Balanced accuracy: {m['balanced_accuracy']:.3f} "
        f"(95% CI {ci.get('ci_low')} - {ci.get('ci_high')}; {ci.get('n_valid')}/{ci.get('n_boot')} bootstrap)"
    )
    print(
        f"AUROC: {m['auroc']} | macro F1: {m['f1_macro']} | sensitivity: {m['sensitivity']} | "
        f"specificity: {m['specificity']} | Brier: {m['brier']}"
    )
    print(f"Permutation p: {perm.get('p_value')} ({perm.get('n_perm')} permutations)")
    print(f"Confusion matrix [[TN, FP], [FN, TP]]: {m['confusion_matrix']}")
    manip = metrics.get("manipulation_check") or {}
    if "interpretation" in manip:
        print(f"Manipulation check: {manip['interpretation']['note']}")


def main() -> int:
    parser = argparse.ArgumentParser(description="Train the pre-registered NeuroDrive study model")
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG_PATH)
    parser.add_argument("--dataset", type=Path, default=None)
    parser.add_argument("--questionnaires", type=Path, default=None)
    parser.add_argument("--driving", type=Path, default=None)
    parser.add_argument("--out", type=Path, default=None)
    parser.add_argument("--permutations", type=int, default=None, help="override permutation count")
    parser.add_argument("--bootstrap", type=int, default=None, help="override bootstrap count")
    parser.add_argument("--no-permutation", action="store_true")
    parser.add_argument("--no-rf", action="store_true")
    parser.add_argument("--n-jobs", type=int, default=None)
    parser.add_argument("--seed", type=int, default=None)
    args = parser.parse_args()

    config = load_config(args.config)
    paths = config.get("paths", {})
    dataset_path = args.dataset or _resolve(paths.get("dataset", "data/processed/study_v1/dataset.csv"))
    questionnaire_path = args.questionnaires or _resolve(paths.get("questionnaires", "data/processed/study_v1/questionnaires.csv"))
    driving_path = args.driving or _resolve(paths.get("driving_metrics", "data/processed/study_v1/driving_metrics.csv"))
    out_dir = args.out or _resolve(paths.get("output", "artifacts/models/study_v1"))

    try:
        metrics = train_study_model(
            dataset_path=dataset_path,
            out_dir=out_dir,
            config=config,
            questionnaire_path=questionnaire_path if questionnaire_path.exists() else None,
            driving_path=driving_path if driving_path.exists() else None,
            permutations=args.permutations,
            bootstrap=args.bootstrap,
            run_permutation=not args.no_permutation,
            run_rf=not args.no_rf,
            n_jobs=args.n_jobs,
            seed_override=args.seed,
        )
    except Exception as exc:
        print(f"ERROR: {exc}")
        return 1
    print_summary(metrics)
    print(f"Outputs: {out_dir}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
