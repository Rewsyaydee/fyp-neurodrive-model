#!/usr/bin/env python3
"""NeuroDrive qEEG band-power emotion-to-driving study (AF8 + TP9 matched baseline).

This is the matched 2-channel qEEG comparison to the MFCC and wavelet
experiments. It uses the exact same audited sessions, AF8/TP9-only epochs,
artifact rules, emotion labels, leave-one-session-out CV, candidate classifiers
and frozen driving test as analysis/mfcc_study.py and analysis/wavelet_study.py.

It is an exploratory matched baseline for feature-family comparison. It is not
the pre-registered 4-channel qEEG primary model, which requires sessions that
pass the strict 4-channel eligibility rules.

Run:
    .venv\\Scripts\\python.exe analysis\\qeeg_study.py

Outputs:
    artifacts/qeeg_study/
    reports/qeeg_study_report.md
"""

from __future__ import annotations

import argparse
import json
import math
import sys
import time
import warnings
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, Callable, Dict, List, Sequence, Tuple

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from scipy.signal import welch  # noqa: E402
from sklearn.base import clone  # noqa: E402
from sklearn.metrics import accuracy_score, balanced_accuracy_score, f1_score  # noqa: E402
from sklearn.model_selection import StratifiedKFold  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from analysis import mfcc_study as base  # noqa: E402

warnings.filterwarnings("ignore", category=UserWarning)
warnings.filterwarnings("ignore", category=FutureWarning)

DEFAULT_OUT_DIR = ROOT / "artifacts" / "qeeg_study"
DEFAULT_REPORT = ROOT / "reports" / "qeeg_study_report.md"
CHANNELS = base.CHANNELS
FS = base.FS
TARGET_ACCURACY = base.TARGET_ACCURACY
BANDS: Dict[str, Tuple[float, float]] = {
    "delta": (1.0, 4.0),
    "theta": (4.0, 8.0),
    "alpha": (8.0, 13.0),
    "beta": (13.0, 30.0),
    "gamma": (30.0, 45.0),
}


@dataclass(frozen=True)
class QeegVariant:
    name: str
    include_log: bool = False
    include_rel: bool = True
    include_ratios: bool = False


QEEG_VARIANTS: Tuple[QeegVariant, ...] = (
    QeegVariant("bp_rel", include_rel=True),
    QeegVariant("bp_rel_ratios", include_rel=True, include_ratios=True),
    QeegVariant("bp_log", include_log=True, include_rel=False),
    QeegVariant("bp_log_ratios", include_log=True, include_rel=False, include_ratios=True),
    QeegVariant("bp_full", include_log=True, include_rel=True, include_ratios=True),
)


def qeeg_feature_names(cfg: QeegVariant) -> List[str]:
    names: List[str] = []
    for channel in CHANNELS:
        key = channel.lower()
        for band in BANDS:
            if cfg.include_log:
                names.append(f"{key}_{band}_log")
            if cfg.include_rel:
                names.append(f"{key}_{band}_rel")
        if cfg.include_ratios:
            names.extend([f"{key}_tbr", f"{key}_alpha_theta"])
    return names


def _base_bandpower_features(epochs: np.ndarray, fs: float = FS) -> np.ndarray:
    """Same Welch features/order as mfcc_study.bandpower_diagnostic_features."""
    freqs, psd = welch(
        epochs.astype(np.float64),
        fs=fs,
        nperseg=256,
        noverlap=128,
        detrend="constant",
        scaling="density",
        axis=-1,
    )
    rows: List[List[float]] = []
    for n in range(epochs.shape[0]):
        feats: List[float] = []
        for ch in range(epochs.shape[1]):
            bp: Dict[str, float] = {}
            for name, (lo, hi) in BANDS.items():
                mask = (freqs >= lo) & (freqs < hi)
                bp[name] = float(np.trapz(psd[n, ch, mask], freqs[mask])) if np.any(mask) else 0.0
            total = sum(bp.values()) + 1e-12
            for name in BANDS:
                feats.append(float(math.log(bp[name] + 1e-12)))
                feats.append(float(bp[name] / total))
            feats.append(float(bp["theta"] / (bp["beta"] + 1e-12)))
            feats.append(float(bp["alpha"] / (bp["theta"] + 1e-12)))
        rows.append(feats)
    return np.asarray(rows, dtype=float)


def extract_qeeg_features(
    epochs: np.ndarray,
    cfg: QeegVariant,
    fs: float = FS,
) -> np.ndarray:
    raw = _base_bandpower_features(epochs, fs)
    indices: List[int] = []
    for _channel in range(len(CHANNELS)):
        offset = _channel * 12
        for band_index in range(len(BANDS)):
            log_idx = offset + band_index * 2
            rel_idx = log_idx + 1
            if cfg.include_log:
                indices.append(log_idx)
            if cfg.include_rel:
                indices.append(rel_idx)
        if cfg.include_ratios:
            indices.extend([offset + 10, offset + 11])
    return raw[:, indices]


def qeeg_candidate_cv(
    features_by_variant: Dict[str, np.ndarray],
    y: np.ndarray,
    groups: np.ndarray,
    candidates: List[Tuple[str, Callable[[bool], Any]]],
) -> pd.DataFrame:
    rows: List[Dict[str, Any]] = []
    for cfg in QEEG_VARIANTS:
        X = features_by_variant[cfg.name]
        for model_name, factory in candidates:
            oof_pred, _ = base.run_loso_cv(factory, X, y, groups, probability=False)
            rows.append({
                "feature_variant": cfg.name,
                "feature_dim": int(X.shape[1]),
                "model": model_name,
                "cv_accuracy": float(accuracy_score(y, oof_pred)),
                "cv_balanced_accuracy": float(balanced_accuracy_score(y, oof_pred)),
                "cv_macro_f1": float(f1_score(y, oof_pred, average="macro", labels=[-1, 1], zero_division=0)),
            })
    df = pd.DataFrame(rows)
    return df.sort_values(
        ["cv_balanced_accuracy", "cv_accuracy", "model", "feature_variant"],
        ascending=[False, False, True, True],
    ).reset_index(drop=True)


def write_report(
    path: Path,
    *,
    audit: pd.DataFrame,
    included: Sequence[str],
    emo_cov: pd.DataFrame,
    drv_cov: pd.DataFrame,
    emo_counts: Dict[str, int],
    drv_counts: Dict[str, int],
    cv_table: pd.DataFrame,
    selected_variant: str,
    selected_model: str,
    cv_metrics: Dict[str, Any],
    cv_ci: Dict[str, Any],
    driving_metrics: Dict[str, Any],
    sensitivity: Dict[str, Any],
    diagnostics: Dict[str, Any],
    line_chart_paths: Sequence[str],
    elapsed_s: float,
    trim_s: float,
) -> None:
    out: List[str] = []
    add = out.append

    add("# NeuroDrive qEEG Band-Power Study Report")
    add("")
    add(f"Generated: {datetime.now().isoformat(timespec='seconds')}")
    add("")
    add("Matched **AF8 + TP9** qEEG band-power comparison to the MFCC and wavelet experiments. "
        "This is an exploratory 2-channel baseline using the identical sessions, epochs, labels, "
        "splits and candidate models. It is **not** the pre-registered 4-channel primary model.")
    add("")
    add("## 1. Objective and protocol")
    add("")
    add("- Target accuracy: **80%** on the frozen driving test (reported honestly; no tuning on driving data).")
    add("- Emotion training labels: HAPPY=+1, CALM video=+1, FEAR=-1, SAD=-1.")
    add("- Frozen driving test: CALM=+1, STRESS=-1; never used for feature selection or tuning.")
    add(f"- Channels: AF8, TP9 only; 1-45 Hz band-pass + 50 Hz notch; 2 s epochs / 1 s step; "
        f"trim {trim_s:g} s; identical artifact thresholds.")
    add("- Feature families: relative band power (delta/theta/alpha/beta/gamma), log absolute "
        "band power, and theta/beta + alpha/theta ratios per channel.")
    add("- Validation: leave-one-session-out CV on emotion epochs; selected model refit on all "
        "emotion epochs and evaluated once on driving segments.")
    add("- Questionnaires are not used as features or labels.")
    add("")
    add("## 2. Data audit and inclusion")
    add("")
    add(f"- Included sessions: **{len(included)}** ({', '.join(included)}).")
    add(f"- Complete-questionnaire sessions in included set: "
        f"**{len([s for s in included if s in base.COMPLETE_QUESTIONNAIRE])}**.")
    add(f"- Valid emotion epochs: **{emo_counts['n_epochs']}** (+1={emo_counts['positive']}, "
        f"-1={emo_counts['negative']}).")
    add(f"- Valid driving epochs: **{drv_counts['n_epochs']}** (+1={drv_counts['positive']}, "
        f"-1={drv_counts['negative']}).")
    add("")
    add("| Session | Included | Exclusion reason | Overrides |")
    add("|---|---|---|---:|")
    for _, row in audit.iterrows():
        reason = str(row.get("exclusion_reason") or "")
        add(f"| {row['session']} | {'yes' if bool(row['included']) else 'no'} | "
            f"{reason if reason else ''} | {int(row.get('signal_check_overrides', 0))} |")
    add("")
    add("## 3. Per-session valid epochs")
    add("")
    add("| Session | Emotion valid/total | Driving valid/total |")
    add("|---|---:|---:|")
    emo_summary = emo_cov.groupby("session")[["valid_epochs", "total_epochs"]].sum()
    drv_summary = drv_cov.groupby("session")[["valid_epochs", "total_epochs"]].sum()
    for sid in sorted(set(emo_summary.index) | set(drv_summary.index)):
        ev = int(emo_summary.loc[sid, "valid_epochs"]) if sid in emo_summary.index else 0
        et = int(emo_summary.loc[sid, "total_epochs"]) if sid in emo_summary.index else 0
        dv = int(drv_summary.loc[sid, "valid_epochs"]) if sid in drv_summary.index else 0
        dt = int(drv_summary.loc[sid, "total_epochs"]) if sid in drv_summary.index else 0
        add(f"| {sid} | {ev}/{et} | {dv}/{dt} |")
    add("")
    add("## 4. Emotion training and model selection")
    add("")
    add("Top 10 candidates by emotion leave-one-session-out balanced accuracy:")
    add("")
    add("| Feature variant | Model | Dim | CV accuracy | CV balanced acc | CV macro F1 |")
    add("|---|---|---:|---:|---:|---:|")
    for _, r in cv_table.head(10).iterrows():
        add(f"| {r['feature_variant']} | {r['model']} | {int(r['feature_dim'])} | "
            f"{base.fmt_pct(r['cv_accuracy'])} | {base.fmt_pct(r['cv_balanced_accuracy'])} | "
            f"{r['cv_macro_f1']:.3f} |")
    add("")
    add(f"Selected by emotion CV only: **{selected_variant} + {selected_model}**.")
    add("")
    add(f"- Emotion CV accuracy: **{base.fmt_pct(cv_metrics['accuracy'])}**; balanced accuracy "
        f"**{base.fmt_pct(cv_metrics['balanced_accuracy'])}**; macro F1 {cv_metrics['macro_f1']:.3f}"
        + (f"; ROC-AUC {cv_metrics['roc_auc']:.3f}" if "roc_auc" in cv_metrics else "") + ".")
    add(f"- 95% session-bootstrap CI: accuracy {base.fmt_ci(cv_ci['accuracy_ci95'])}, "
        f"balanced accuracy {base.fmt_ci(cv_ci['balanced_accuracy_ci95'])}.")
    add(f"- Majority baseline accuracy: {base.fmt_pct(cv_metrics['majority_baseline_accuracy'])}.")
    add("")
    add("## 5. Frozen driving test")
    add("")
    add(f"- **Accuracy: {base.fmt_pct(driving_metrics['accuracy'])}** (target "
        f"{base.fmt_pct(TARGET_ACCURACY)}); balanced accuracy "
        f"**{base.fmt_pct(driving_metrics['balanced_accuracy'])}**.")
    add(f"- 95% session-cluster bootstrap CI: accuracy {base.fmt_ci(driving_metrics['accuracy_ci95'])}, "
        f"balanced accuracy {base.fmt_ci(driving_metrics['balanced_accuracy_ci95'])}.")
    add(f"- Majority-class baseline accuracy: {base.fmt_pct(driving_metrics['majority_baseline_accuracy'])}; "
        f"macro F1: {driving_metrics['macro_f1']:.3f}"
        + (f"; ROC-AUC: {driving_metrics['roc_auc']:.3f}" if "roc_auc" in driving_metrics else "") + ".")
    add(f"- Confusion matrix (true rows -1 STRESS, +1 CALM; predicted cols -1, +1): "
        f"{driving_metrics['confusion_matrix']['rows_true_cols_pred']}.")
    add("")
    add("| Session | n | accuracy | balanced acc | anxiety recall | positive recall |")
    add("|---|---:|---:|---:|---:|---:|")
    for row in driving_metrics["per_session"]:
        add(f"| {row['session']} | {int(row['n'])} | {base.fmt_pct(row['accuracy'])} | "
            f"{base.fmt_pct(row['balanced_accuracy'])} | {base.fmt_pct(row['anxiety_recall'])} | "
            f"{base.fmt_pct(row['positive_recall'])} |")
    add("")
    add("## 6. Sensitivity analyses")
    add("")
    if sensitivity:
        for name, res in sensitivity.items():
            add(f"- **{name}**: " + ", ".join(
                f"{k} {base.fmt_pct(v)}" if isinstance(v, float) else f"{k} {v}"
                for k, v in res.items()
            ))
    else:
        add("- Not run.")
    add("")
    add("## 7. Diagnostics and failure analysis")
    add("")
    for item in diagnostics.get("failure_bullets", []):
        add(f"- {item}")
    add("")
    add("## 8. Continuous score line charts")
    add("")
    for p in line_chart_paths:
        add(f"- `{p}`")
    add("")
    add("## 9. Limitations")
    add("")
    add("- This is a matched 2-channel exploratory qEEG baseline, not the pre-registered 4-channel "
        "primary model. Strict 4-channel eligibility is reported separately.")
    add("- AF8/TP9 only; no spatial filtering or ICA. The minimum complete-questionnaire sample "
        "(12) is not yet met. Adjacent 2 s epochs overlap by 1 s; grouped session validation is used.")
    add("- Emotion-video valence and driving stress are different constructs/domains; low accuracy "
        "may reflect that mismatch as well as signal quality.")
    add("")
    add("## 10. Reproducibility")
    add("")
    add("- Run: `.venv\\Scripts\\python.exe analysis\\qeeg_study.py`")
    add("- Shared preprocessing/evaluation: `analysis/mfcc_study.py`; this script: "
        "`analysis/qeeg_study.py`.")
    add(f"- Runtime: {elapsed_s:.1f} s. Outputs: `artifacts/qeeg_study/` and this report.")
    add("")
    path.write_text("\n".join(out) + "\n", encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(description="NeuroDrive qEEG band-power study (AF8+TP9 matched baseline)")
    parser.add_argument("--trim", type=float, default=base.PRIMARY_TRIM_S)
    parser.add_argument("--out-dir", type=Path, default=DEFAULT_OUT_DIR)
    parser.add_argument("--report", type=Path, default=DEFAULT_REPORT)
    parser.add_argument("--seed", type=int, default=base.SEED)
    parser.add_argument("--no-sensitivity", action="store_true")
    args = parser.parse_args()

    base.SEED = int(args.seed)
    np.random.seed(base.SEED)
    t_start = time.time()
    out_dir: Path = args.out_dir
    out_dir.mkdir(parents=True, exist_ok=True)

    print("[1/7] Auditing raw sessions...", flush=True)
    audit = base.audit_sessions()
    audit.to_csv(out_dir / "audit_sessions.csv", index=False)
    included = audit.loc[audit["included"], "session"].tolist()
    if not included:
        raise RuntimeError("No sessions passed the audit inclusion criteria.")
    print("  included:", included, flush=True)

    print(f"[2/7] Filtering and epoching AF8+TP9 (trim={args.trim:g}s)...", flush=True)
    emo_data = base.build_emotion_dataset(included, trim_s=args.trim)
    drv_data = base.build_driving_dataset(included, trim_s=args.trim)
    emo_data.coverage.to_csv(out_dir / "emotion_epoch_coverage.csv", index=False)
    drv_data.coverage.to_csv(out_dir / "driving_epoch_coverage.csv", index=False)
    if emo_data.epochs.shape[0] == 0 or drv_data.epochs.shape[0] == 0:
        raise RuntimeError("Emotion or driving epoch set is empty after artifact rejection.")
    y_emo = emo_data.meta["label"].to_numpy(dtype=int)
    g_emo = emo_data.meta["session"].to_numpy()
    y_drv = drv_data.meta["label"].to_numpy(dtype=int)
    g_drv = drv_data.meta["session"].to_numpy()
    print(f"  emotion={len(y_emo)} (+1={int((y_emo == 1).sum())}, -1={int((y_emo == -1).sum())}); "
          f"driving={len(y_drv)} (+1={int((y_drv == 1).sum())}, -1={int((y_drv == -1).sum())})", flush=True)

    raw_gaps: Dict[str, float] = {}
    for sid in included:
        times, _ = base.load_raw_two_channels(sid)
        raw_gaps[sid] = float(np.diff(times).max()) if times.size > 1 else 0.0

    print("[3/7] Extracting qEEG band-power variants on emotion epochs...", flush=True)
    emo_features: Dict[str, np.ndarray] = {}
    for cfg in QEEG_VARIANTS:
        X = extract_qeeg_features(emo_data.epochs, cfg)
        expected = len(qeeg_feature_names(cfg))
        if X.shape[1] != expected:
            raise RuntimeError(f"{cfg.name}: got {X.shape[1]} features, expected {expected}")
        emo_features[cfg.name] = X
        print(f"  {cfg.name}: shape={X.shape}", flush=True)

    print("[4/7] Running emotion leave-one-session-out CV for all candidates...", flush=True)
    candidates = base.build_candidates()
    cv_table = qeeg_candidate_cv(emo_features, y_emo, g_emo, candidates)
    cv_table.to_csv(out_dir / "candidate_cv_results.csv", index=False)
    print(cv_table.head(8).to_string(index=False), flush=True)
    best = cv_table.iloc[0]
    selected_variant_name = str(best["feature_variant"])
    selected_model_name = str(best["model"])
    selected_cfg = next(c for c in QEEG_VARIANTS if c.name == selected_variant_name)
    selected_factory = dict(candidates)[selected_model_name]
    print(f"  selected: {selected_variant_name} + {selected_model_name}", flush=True)

    X_emo = emo_features[selected_variant_name]
    cv_pred, cv_prob = base.run_loso_cv(selected_factory, X_emo, y_emo, g_emo, probability=True)
    cv_metrics = base.compute_metrics(y_emo, cv_pred, cv_prob)
    cv_ci = {
        "accuracy_ci95": base.bootstrap_ci(y_emo, cv_pred, g_emo, "accuracy"),
        "balanced_accuracy_ci95": base.bootstrap_ci(y_emo, cv_pred, g_emo, "balanced_accuracy"),
    }
    cv_df = emo_data.meta.copy()
    cv_df["pred_label"] = cv_pred
    cv_df["p_positive"] = cv_prob
    cv_df["score"] = base.score_to_valence(cv_prob)
    cv_df.to_csv(out_dir / "emotion_cv_predictions.csv", index=False)

    print("[5/7] Refitting selected model and evaluating frozen driving test...", flush=True)
    final_model = selected_factory(True)
    final_model.fit(X_emo, y_emo)
    X_drv = extract_qeeg_features(drv_data.epochs, selected_cfg)
    drv_pred = final_model.predict(X_drv)
    drv_prob = base.positive_probability(final_model, X_drv)
    drv_score = base.score_to_valence(drv_prob)
    drv_metrics = base.compute_metrics(y_drv, drv_pred, drv_prob)
    drv_metrics["accuracy_ci95"] = list(base.bootstrap_ci(y_drv, drv_pred, g_drv, "accuracy"))
    drv_metrics["balanced_accuracy_ci95"] = list(
        base.bootstrap_ci(y_drv, drv_pred, g_drv, "balanced_accuracy")
    )
    drv_per_sess = base.per_session_metrics(y_drv, drv_pred, g_drv)
    drv_per_sess.to_csv(out_dir / "driving_per_session_metrics.csv", index=False)
    drv_metrics["per_session"] = drv_per_sess.to_dict(orient="records")
    drv_predictions = drv_data.meta.copy()
    drv_predictions["p_positive"] = drv_prob
    drv_predictions["score"] = drv_score
    drv_predictions["pred_label"] = drv_pred
    drv_predictions["pred_condition"] = np.where(drv_pred == 1, "CALM/positive", "STRESS/anxiety")
    drv_predictions.to_csv(out_dir / "driving_predictions.csv", index=False)
    drv_export = drv_data.meta.copy()
    for name, col in zip(qeeg_feature_names(selected_cfg), X_drv.T):
        drv_export[name] = col
    drv_export = pd.concat(
        [drv_predictions, drv_export.drop(columns=list(drv_data.meta.columns))], axis=1
    )
    drv_export.to_csv(out_dir / "driving_epochs_features_selected.csv", index=False)
    print(f"  driving accuracy={drv_metrics['accuracy']:.3f} "
          f"(balanced={drv_metrics['balanced_accuracy']:.3f}, "
          f"majority={drv_metrics['majority_baseline_accuracy']:.3f})", flush=True)

    print("[6/7] Plotting score timelines...", flush=True)
    line_chart_paths = base.plot_score_timelines(drv_predictions, out_dir, title_prefix="qEEG")

    print("[7/7] Sensitivity analyses and diagnostics...", flush=True)
    sensitivity: Dict[str, Any] = {}
    if not args.no_sensitivity:
        mask_emoq = emo_data.meta["session"].isin(base.COMPLETE_QUESTIONNAIRE).to_numpy()
        mask_drvq = drv_data.meta["session"].isin(base.COMPLETE_QUESTIONNAIRE).to_numpy()
        if mask_emoq.sum() and mask_drvq.sum():
            mq = selected_factory(True)
            mq.fit(X_emo[mask_emoq], y_emo[mask_emoq])
            pq = mq.predict(X_drv[mask_drvq])
            mq_met = base.compute_metrics(
                y_drv[mask_drvq], pq, base.positive_probability(mq, X_drv[mask_drvq])
            )
            sensitivity["complete_questionnaire_sessions_only"] = {
                "n_train_epochs": int(mask_emoq.sum()),
                "n_test_epochs": int(mask_drvq.sum()),
                "accuracy": float(mq_met["accuracy"]),
                "balanced_accuracy": float(mq_met["balanced_accuracy"]),
            }
        for trim in (0.0, 30.0):
            if abs(trim - args.trim) < 1e-9:
                continue
            try:
                alt = base.build_driving_dataset(included, trim_s=trim)
                if alt.epochs.shape[0] == 0:
                    continue
                X_alt = extract_qeeg_features(alt.epochs, selected_cfg)
                y_alt = alt.meta["label"].to_numpy(dtype=int)
                p_alt = final_model.predict(X_alt)
                alt_met = base.compute_metrics(
                    y_alt, p_alt, base.positive_probability(final_model, X_alt)
                )
                sensitivity[f"driving_trim_{trim:g}s"] = {
                    "n_test_epochs": int(len(y_alt)),
                    "accuracy": float(alt_met["accuracy"]),
                    "balanced_accuracy": float(alt_met["balanced_accuracy"]),
                }
            except Exception as exc:  # pragma: no cover
                sensitivity[f"driving_trim_{trim:g}s"] = {"error": str(exc)}

    diagnostics: Dict[str, Any] = {}
    bullets: List[str] = []
    skf = StratifiedKFold(n_splits=5, shuffle=True, random_state=base.SEED)
    rand_acc: List[float] = []
    for tr, te in skf.split(X_emo, y_emo):
        mm = clone(selected_factory(False))
        mm.fit(X_emo[tr], y_emo[tr])
        rand_acc.append(float(accuracy_score(y_emo[te], mm.predict(X_emo[te]))))
    diagnostics["emotion_random_5fold_accuracy_selected"] = float(np.mean(rand_acc))
    bullets.append(
        f"Random epoch 5-fold CV gave {base.fmt_pct(diagnostics['emotion_random_5fold_accuracy_selected'])}, "
        f"while grouped leave-one-session-out CV gave {base.fmt_pct(cv_metrics['accuracy'])}. "
        "Overlapping 2 s epochs leak session information under random splits; grouped validation is honest."
    )
    drv_lr_pred, _ = base.run_loso_cv(dict(candidates)["LR_C0.1"], X_drv, y_drv, g_drv, probability=False)
    drv_et_pred, _ = base.run_loso_cv(dict(candidates)["ExtraTrees300"], X_drv, y_drv, g_drv, probability=False)
    diag_best = max(
        (float(accuracy_score(y_drv, drv_lr_pred)), float(balanced_accuracy_score(y_drv, drv_lr_pred)), "LR"),
        (float(accuracy_score(y_drv, drv_et_pred)), float(balanced_accuracy_score(y_drv, drv_et_pred)), "ExtraTrees"),
    )
    diagnostics["driving_label_oracle_loso_accuracy"] = diag_best[0]
    diagnostics["driving_label_oracle_loso_balanced_accuracy"] = diag_best[1]
    diagnostics["driving_label_oracle_model"] = diag_best[2]
    bullets.append(
        f"Even a supervised diagnostic trained directly on driving labels (not the requested "
        f"emotion-trained model) reached only {base.fmt_pct(diag_best[0])} accuracy "
        f"({base.fmt_pct(diag_best[1])} balanced) in leave-one-session-out CV with these qEEG "
        f"features, vs {base.fmt_pct(drv_metrics['majority_baseline_accuracy'])} majority baseline."
    )
    emo_valid = int(emo_data.coverage["valid_epochs"].sum())
    emo_total = int(emo_data.coverage["total_epochs"].sum())
    drv_valid = int(drv_data.coverage["valid_epochs"].sum())
    drv_total = int(drv_data.coverage["total_epochs"].sum())
    diagnostics["emotion_valid_pct"] = 100.0 * emo_valid / emo_total if emo_total else 0.0
    diagnostics["driving_valid_pct"] = 100.0 * drv_valid / drv_total if drv_total else 0.0
    override_sessions = audit.loc[audit["included"] & (audit["signal_check_overrides"] > 0), "session"].tolist()
    bullets.append(
        f"Signal quality: {diagnostics['emotion_valid_pct']:.1f}% of possible emotion epochs and "
        f"{diagnostics['driving_valid_pct']:.1f}% of possible driving epochs passed the two-channel "
        f"artifact checks; only {len(included)} sessions are included (minimum complete-questionnaire "
        f"sample 12 not met); overrides: {', '.join(override_sessions) if override_sessions else 'none'}."
    )
    bullets.append(
        "Emotion-video labels (happy/calm vs fear/sad) and driving labels (calm vs stress) are "
        "different constructs/domains; qEEG band power cannot fix that mismatch."
    )
    bullets.append(
        "AF8+TP9 only; no spatial filtering/ICA. Strong 50 Hz line noise and clipped segments "
        "remove usable epochs even after band-pass/notch filtering."
    )
    diagnostics["failure_bullets"] = bullets

    metrics_payload = {
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "target_accuracy": TARGET_ACCURACY,
        "target_achieved_on_driving": bool(drv_metrics["accuracy"] >= TARGET_ACCURACY),
        "config": {
            "channels": list(CHANNELS), "trim_s": args.trim, "window_s": base.WINDOW_S,
            "step_s": base.STEP_S, "seed": base.SEED,
            "selected_variant": selected_variant_name,
            "selected_model": selected_model_name,
            "selected_variant_params": dict(selected_cfg.__dict__),
        },
        "data": {
            "included_sessions": included,
            "excluded_sessions": audit.loc[~audit["included"], ["session", "exclusion_reason"]].to_dict(orient="records"),
            "emotion_counts": {"n_epochs": int(len(y_emo)),
                               "positive": int((y_emo == 1).sum()),
                               "negative": int((y_emo == -1).sum())},
            "driving_counts": {"n_epochs": int(len(y_drv)),
                               "positive": int((y_drv == 1).sum()),
                               "negative": int((y_drv == -1).sum())},
        },
        "emotion_cv_selected": cv_metrics,
        "emotion_cv_ci95": cv_ci,
        "driving_test": drv_metrics,
        "sensitivity": sensitivity,
        "diagnostics": diagnostics,
        "raw_max_gap_s": raw_gaps,
        "line_chart_paths": line_chart_paths,
        "runtime_s": round(time.time() - t_start, 1),
    }
    (out_dir / "metrics.json").write_text(
        json.dumps(metrics_payload, indent=2, default=str), encoding="utf-8"
    )

    emo_export = emo_data.meta.copy()
    for name, col in zip(qeeg_feature_names(selected_cfg), X_emo.T):
        emo_export[name] = col
    emo_export.to_csv(out_dir / "emotion_epochs_features_selected.csv", index=False)

    write_report(
        path=args.report,
        audit=audit,
        included=included,
        emo_cov=emo_data.coverage,
        drv_cov=drv_data.coverage,
        emo_counts={"n_epochs": int(len(y_emo)), "positive": int((y_emo == 1).sum()),
                    "negative": int((y_emo == -1).sum())},
        drv_counts={"n_epochs": int(len(y_drv)), "positive": int((y_drv == 1).sum()),
                    "negative": int((y_drv == -1).sum())},
        cv_table=cv_table,
        selected_variant=selected_variant_name,
        selected_model=selected_model_name,
        cv_metrics=cv_metrics,
        cv_ci=cv_ci,
        driving_metrics=drv_metrics,
        sensitivity=sensitivity,
        diagnostics=diagnostics,
        line_chart_paths=line_chart_paths,
        elapsed_s=time.time() - t_start,
        trim_s=args.trim,
    )

    print("\nDONE")
    print(f"  Report: {args.report}")
    print(f"  Artifacts: {out_dir}")
    print(f"  Emotion CV accuracy: {cv_metrics['accuracy']:.3f} "
          f"(balanced {cv_metrics['balanced_accuracy']:.3f})")
    print(f"  Driving accuracy: {drv_metrics['accuracy']:.3f} "
          f"(balanced {drv_metrics['balanced_accuracy']:.3f}); "
          f"target {TARGET_ACCURACY:.2f} "
          f"{'ACHIEVED' if drv_metrics['accuracy'] >= TARGET_ACCURACY else 'NOT ACHIEVED'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
