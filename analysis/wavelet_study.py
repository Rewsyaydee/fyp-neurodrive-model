#!/usr/bin/env python3
"""NeuroDrive wavelet emotion-to-driving study (AF8 + TP9 only).

Wavelet alternative/comparison to the MFCC study, using the same audited data,
AF8/TP9-only preprocessing, artifact rules, grouped validation and frozen
driving test:

    DWT (PyWavelets): db4/sym4 multi-level sub-band log energy, relative
                      energy and wavelet entropy per AF8/TP9 channel
    CWT (MNE Morlet): band power (theta/alpha/beta/gamma), relative power,
                      temporal variability and wavelet entropy per channel

Labels: HAPPY=+1, CALM (emotion video)=+1, FEAR=-1, SAD=-1.
Driving test: CALM drive=+1 (positive), STRESS drive=-1 (anxiety).

Run:
    .venv\\Scripts\\python.exe analysis\\wavelet_study.py

Outputs:
    artifacts/wavelet_study/
    reports/wavelet_study_report.md
No raw/label data or existing reports are modified.
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import sys
import time
import warnings
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
import pywt  # noqa: E402
from mne.time_frequency import tfr_array_morlet  # noqa: E402
from sklearn.base import clone  # noqa: E402
from sklearn.model_selection import StratifiedKFold  # noqa: E402
from sklearn.metrics import accuracy_score, balanced_accuracy_score, f1_score  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from analysis import mfcc_study as base  # noqa: E402

warnings.filterwarnings("ignore", category=UserWarning)
warnings.filterwarnings("ignore", category=FutureWarning)
warnings.filterwarnings("ignore", category=RuntimeWarning)

DEFAULT_OUT_DIR = ROOT / "artifacts" / "wavelet_study"
DEFAULT_REPORT = ROOT / "reports" / "wavelet_study_report.md"
SEED = 42
TARGET_ACCURACY = 0.80
CHANNELS = base.CHANNELS
FS = base.FS
CWT_BANDS: Dict[str, Tuple[float, float]] = {
    "theta": (4.0, 8.0),
    "alpha": (8.0, 13.0),
    "beta": (13.0, 30.0),
    "gamma": (30.0, 45.0),
}


@dataclass(frozen=True)
class WaveletVariant:
    name: str
    method: str  # "dwt" or "cwt"
    wavelet: str = "db4"
    level: int = 7
    feature_set: str = "full"  # "log_energy", "entropy", "full"
    n_cycles: float = 4.0
    include_std: bool = False


# For db4/sym4 (filter length 8) on 512-sample (2 s) epochs, the maximum valid
# DWT level is floor(log2(512/(8-1))) = 6; level 7 would trigger boundary effects
# in every coefficient (PyWavelets warns), so the DWT family is capped at level 6.
WAVELET_VARIANTS: Tuple[WaveletVariant, ...] = (
    WaveletVariant("dwt_db4_L6_log_energy", "dwt", "db4", 6, "log_energy"),
    WaveletVariant("dwt_db4_L6_entropy", "dwt", "db4", 6, "entropy"),
    WaveletVariant("dwt_db4_L6_full", "dwt", "db4", 6, "full"),
    WaveletVariant("dwt_sym4_L6_full", "dwt", "sym4", 6, "full"),
    WaveletVariant("dwt_db4_L5_log_energy", "dwt", "db4", 5, "log_energy"),
    WaveletVariant("cwt_morlet_nc4_power", "cwt", n_cycles=4.0, include_std=False),
    WaveletVariant("cwt_morlet_nc4_std", "cwt", n_cycles=4.0, include_std=True),
    # n_cycles=5.5 is the largest standard setting that fits the 4.5 Hz Morlet
    # wavelet inside a 2 s epoch (6+ cycles exceed the epoch length in MNE).
    WaveletVariant("cwt_morlet_nc5.5_std", "cwt", n_cycles=5.5, include_std=True),
)


# ---------------------------------------------------------------------------
# DWT features
# ---------------------------------------------------------------------------
def dwt_subband_names(level: int) -> List[str]:
    """pywt.wavedec order: [cA_level, cD_level, ..., cD_1]."""
    return [f"A{level}"] + [f"D{j}" for j in range(level, 0, -1)]


def dwt_feature_names(cfg: WaveletVariant) -> List[str]:
    bands = dwt_subband_names(cfg.level)
    names: List[str] = []
    for ch in CHANNELS:
        key = ch.lower()
        for band in bands:
            if cfg.feature_set in ("log_energy", "entropy", "full"):
                names.append(f"{key}_dwt_{band}_logE")
            if cfg.feature_set == "full":
                names.append(f"{key}_dwt_{band}_relE")
        if cfg.feature_set in ("entropy", "full"):
            names.append(f"{key}_dwt_wavelet_entropy")
    return names


def extract_dwt_features(epochs: np.ndarray, cfg: WaveletVariant) -> np.ndarray:
    """DWT sub-band log energy, relative energy and wavelet entropy per channel."""
    if epochs.ndim != 3 or epochs.shape[1] != 2:
        raise ValueError(f"Expected shape (n, 2, samples), got {epochs.shape}")
    rows: List[List[float]] = []
    eps = 1e-12
    for ep in epochs.astype(np.float64, copy=False):
        feats: List[float] = []
        for ch in range(2):
            coeffs = pywt.wavedec(ep[ch], cfg.wavelet, mode="symmetric", level=cfg.level)
            energies = np.array([float(np.sum(c * c)) for c in coeffs], dtype=float)
            total = float(np.sum(energies)) + eps
            relative = energies / total
            log_e = np.log(np.maximum(energies, eps))
            if cfg.feature_set in ("log_energy", "entropy", "full"):
                feats.extend(log_e.tolist())
            if cfg.feature_set == "full":
                feats.extend(relative.tolist())
            if cfg.feature_set in ("entropy", "full"):
                entropy = float(-np.sum(relative * np.log(np.maximum(relative, eps))))
                feats.append(entropy)
        rows.append(feats)
    return np.asarray(rows, dtype=float)


# ---------------------------------------------------------------------------
# CWT (Morlet) features
# ---------------------------------------------------------------------------
def cwt_frequencies() -> np.ndarray:
    """Three frequencies per band (4-45 Hz), within 2 s epoch limits."""
    freqs: List[float] = []
    for lo, hi in CWT_BANDS.values():
        freqs.extend(np.linspace(lo + 0.5, hi - 0.5, 3).tolist())
    return np.asarray(freqs, dtype=float)


def cwt_feature_names(cfg: WaveletVariant) -> List[str]:
    names: List[str] = []
    for ch in CHANNELS:
        key = ch.lower()
        for band in CWT_BANDS:
            names.append(f"{key}_cwt_{band}_logmean")
        for band in CWT_BANDS:
            names.append(f"{key}_cwt_{band}_rel")
        if cfg.include_std:
            for band in CWT_BANDS:
                names.append(f"{key}_cwt_{band}_logstd")
        names.append(f"{key}_cwt_wavelet_entropy")
    return names


def extract_cwt_features(epochs: np.ndarray, cfg: WaveletVariant,
                         batch_size: int = 64) -> np.ndarray:
    """Morlet CWT band power summaries via MNE (2 s epochs, 4-45 Hz)."""
    if epochs.ndim != 3 or epochs.shape[1] != 2:
        raise ValueError(f"Expected shape (n, 2, samples), got {epochs.shape}")
    freqs = cwt_frequencies()
    band_indices = {
        band: [i for i, f in enumerate(freqs) if lo <= f <= hi]
        for band, (lo, hi) in CWT_BANDS.items()
    }
    rows: List[List[float]] = []
    eps = 1e-12
    for start in range(0, epochs.shape[0], batch_size):
        batch = epochs[start:start + batch_size].astype(np.float64)
        power = tfr_array_morlet(
            batch, sfreq=FS, freqs=freqs, n_cycles=cfg.n_cycles,
            output="power", n_jobs=1, decim=1,
        )
        # power: (n_epochs, n_channels, n_freqs, n_times)
        for n in range(batch.shape[0]):
            feats: List[float] = []
            for ch in range(2):
                band_time = {}
                means = {}
                for band, idx in band_indices.items():
                    bt = power[n, ch, idx, :].mean(axis=0)  # mean over band frequencies -> time
                    band_time[band] = bt
                    means[band] = float(np.mean(bt))
                total = float(sum(means.values())) + eps
                for band in CWT_BANDS:
                    feats.append(float(np.log(means[band] + eps)))
                rel = {band: means[band] / total for band in CWT_BANDS}
                for band in CWT_BANDS:
                    feats.append(float(rel[band]))
                if cfg.include_std:
                    for band in CWT_BANDS:
                        bt = band_time[band]
                        feats.append(float(np.std(np.log(np.maximum(bt, eps)))))
                entropy = float(-sum(p * math.log(max(p, eps)) for p in rel.values()))
                feats.append(entropy)
            rows.append(feats)
    return np.asarray(rows, dtype=float)


def extract_wavelet_features(epochs: np.ndarray, cfg: WaveletVariant) -> np.ndarray:
    if cfg.method == "dwt":
        return extract_dwt_features(epochs, cfg)
    if cfg.method == "cwt":
        return extract_cwt_features(epochs, cfg)
    raise ValueError(f"Unknown method: {cfg.method}")


def wavelet_feature_names(cfg: WaveletVariant) -> List[str]:
    return dwt_feature_names(cfg) if cfg.method == "dwt" else cwt_feature_names(cfg)


# ---------------------------------------------------------------------------
# Model selection and evaluation
# ---------------------------------------------------------------------------
def wavelet_candidate_cv(
    features_by_variant: Dict[str, np.ndarray],
    y: np.ndarray,
    groups: np.ndarray,
    candidates: List[Tuple[str, Any]],
) -> pd.DataFrame:
    rows: List[Dict[str, Any]] = []
    for cfg in WAVELET_VARIANTS:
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


def load_mfcc_reference() -> Optional[Dict[str, Any]]:
    path = ROOT / "artifacts" / "mfcc_study" / "metrics.json"
    if not path.exists():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None


def write_report(
    path: Path,
    audit: pd.DataFrame,
    included: List[str],
    emo_cov: pd.DataFrame,
    drv_cov: pd.DataFrame,
    emo_counts: Dict[str, Any],
    drv_counts: Dict[str, Any],
    cv_table: pd.DataFrame,
    selected_variant: str,
    selected_model: str,
    cv_metrics: Dict[str, Any],
    cv_ci: Dict[str, Any],
    driving_metrics: Dict[str, Any],
    line_chart_paths: List[str],
    sensitivity: Dict[str, Any],
    diagnostics: Dict[str, Any],
    raw_gaps: Dict[str, float],
    mfcc_ref: Optional[Dict[str, Any]],
    elapsed_s: float,
    trim_s: float,
) -> None:
    included_df = audit[audit["included"]].copy()
    excluded_df = audit[~audit["included"]].copy()
    out: List[str] = []

    def add(text: str = "") -> None:
        out.append(text)

    add("# NeuroDrive Wavelet Study Report (AF8 + TP9 only)")
    add("")
    add(f"Generated: {datetime.now().isoformat(timespec='seconds')}")
    add("")
    add("## 1. Executive summary")
    add("")
    add(f"- **Target accuracy:** {base.fmt_pct(TARGET_ACCURACY)}. "
        f"**Verdict: {'ACHIEVED' if driving_metrics['accuracy'] >= TARGET_ACCURACY else 'NOT ACHIEVED'}** "
        "on the held-out driving test set.")
    add(f"- Selected pipeline: `{selected_variant}` + `{selected_model}` "
        "(selected using emotion leave-one-session-out CV only; driving test frozen).")
    add(f"- Emotion CV accuracy: **{base.fmt_pct(cv_metrics['accuracy'])}** "
        f"(balanced {base.fmt_pct(cv_metrics['balanced_accuracy'])}); "
        f"95% session-bootstrap CI accuracy {base.fmt_ci(cv_ci['accuracy_ci95'])}, "
        f"balanced {base.fmt_ci(cv_ci['balanced_accuracy_ci95'])}.")
    add(f"- Driving test accuracy: **{base.fmt_pct(driving_metrics['accuracy'])}** "
        f"(balanced {base.fmt_pct(driving_metrics['balanced_accuracy'])}); "
        f"95% CI accuracy {base.fmt_ci(driving_metrics['accuracy_ci95'])}, "
        f"balanced {base.fmt_ci(driving_metrics['balanced_accuracy_ci95'])}; "
        f"majority-class baseline accuracy {base.fmt_pct(driving_metrics['majority_baseline_accuracy'])}.")
    add(f"- Data: {len(included)} included sessions, {emo_counts['n_epochs']} valid emotion epochs "
        f"(+1={emo_counts['positive']}, -1={emo_counts['negative']}), "
        f"{drv_counts['n_epochs']} driving epochs "
        f"(CALM/+1={drv_counts['positive']}, STRESS/-1={drv_counts['negative']}).")
    add(f"- Runtime: {elapsed_s:.1f} s. No synthetic or fabricated data were used.")
    if mfcc_ref:
        m = mfcc_ref.get("driving_test", {})
        mc = mfcc_ref.get("emotion_cv_selected", {})
        add(f"- MFCC comparison (same splits): emotion CV {base.fmt_pct(mc.get('accuracy', float('nan')))} "
            f"(balanced {base.fmt_pct(mc.get('balanced_accuracy', float('nan')))}); "
            f"driving accuracy {base.fmt_pct(m.get('accuracy', float('nan')))} "
            f"(balanced {base.fmt_pct(m.get('balanced_accuracy', float('nan')))}).")
    add("")
    add("## 2. Data audit and frozen split")
    add("")
    add("AF8 and TP9 are the only channels loaded. AF7 and TP10 are removed completely. Same "
        "inclusion rules and frozen split as the MFCC study; no labels or raw data were changed.")
    add("")
    add("### Included sessions")
    add("")
    add("| Session | HAPPY s | CALM video s | SAD s | FEAR s | CALM drive s | STRESS drive s | Overrides |")
    add("|---|---:|---:|---:|---:|---:|---:|---:|")
    for _, r in included_df.iterrows():
        add(f"| {r['session']} | {r['HAPPY_s']:.1f} | {r['CALM_video_s']:.1f} | {r['SAD_s']:.1f} | "
            f"{r['FEAR_s']:.1f} | {r['CALM_drive_s']:.1f} | {r['STRESS_drive_s']:.1f} | "
            f"{int(r['signal_check_overrides'])} |")
    add("")
    add("### Epoch/quality coverage")
    add("")
    add("| Session | Emotion valid/total (%) | Driving CALM valid/total | Driving STRESS valid/total |")
    add("|---|---:|---:|---:|")
    for sid in included:
        ec = emo_cov[emo_cov["session"] == sid]
        dc = drv_cov[drv_cov["session"] == sid]
        et = int(ec["total_epochs"].sum()); ev = int(ec["valid_epochs"].sum())
        pct = lambda v, t: (100.0 * v / t) if t else 0.0  # noqa: E731
        parts = []
        for cond in ("CALM", "STRESS"):
            sub = dc[dc["condition"] == cond]
            t = int(sub["total_epochs"].sum()); v = int(sub["valid_epochs"].sum())
            parts.append(f"{v}/{t} ({pct(v, t):.1f}%)")
        add(f"| {sid} | {ev}/{et} ({pct(ev, et):.1f}%) | {parts[0]} | {parts[1]} |")
    add("")
    excluded_count = len(excluded_df)
    add(f"Excluded sessions: {excluded_count} (short/missing emotion or driving stages); full "
        "list in `artifacts/wavelet_study/audit_sessions.csv`. `furqanazman` is an excluded "
        "dry-run/test recording.")
    add("")
    if raw_gaps:
        gaps = ", ".join(f"{sid} {gap:.1f} s" for sid, gap in raw_gaps.items() if gap > 2.0)
        if gaps:
            add(f"Raw EEG timestamp gaps (> 2 s): {gaps}. Line charts break the line at long gaps.")
            add("")
    add("## 3. Wavelet feature extraction")
    add("")
    add("- **DWT (PyWavelets):** per channel, `wavedec` with `mode='symmetric'` at level 6 "
        "(the maximum valid level for a 512-sample epoch with db4/sym4; level 7 triggers boundary "
        "effects in PyWavelets) plus a level-5 sensitivity variant. At "
        f"{FS:g} Hz, level-6 sub-bands cover approx 0-2, 2-4, 4-8, 8-16, 16-32, 32-64 and "
        "64-128 Hz. Features: log sub-band energy, relative energy and wavelet entropy "
        "(Shannon entropy of relative energies).")
    add("- **CWT (MNE Morlet):** three frequencies per band, theta 4-8 Hz, alpha 8-13 Hz, "
        "beta 13-30 Hz, gamma 30-45 Hz (2 s epochs are too short for reliable low-delta Morlet "
        "CWT; DWT covers 1-4 Hz). Features per channel: band log-mean power, relative band "
        "power, log-power temporal standard deviation (for std variants), and wavelet entropy.")
    add("- No CWT/DWT parameter was tuned on the driving test set.")
    add("")
    add("Variants evaluated:")
    add("")
    for cfg in WAVELET_VARIANTS:
        add(f"- `{cfg.name}`: method={cfg.method}, "
            + (f"wavelet={cfg.wavelet}, level={cfg.level}, feature_set={cfg.feature_set}"
               if cfg.method == "dwt" else
               f"n_cycles={cfg.n_cycles:g}, include_std={cfg.include_std}"))
    add("")
    add("## 4. Label mapping")
    add("")
    add("Emotion training: HAPPY = +1, CALM (emotion video) = +1, FEAR = -1, SAD = -1. "
        "Driving external test: CALM drive = +1, STRESS drive = -1. Driving segments were never "
        "used for training or tuning.")
    add("")
    add("## 5. Emotion training and model selection")
    add("")
    add(f"- Valid emotion epochs: {emo_counts['n_epochs']} across {len(included)} sessions "
        f"(+1={emo_counts['positive']}, -1={emo_counts['negative']}).")
    add("- Outer evaluation: leave-one-session-out by participant/session; scalers fit inside "
        "training folds only. Candidate models: LR (C 0.1, 1), Linear SVM (C 0.1), RBF SVM "
        "(C 1, 10), ExtraTrees (300 trees).")
    add("")
    add("Top 10 candidates by emotion CV balanced accuracy:")
    add("")
    add("| Feature variant | Model | Dim | CV accuracy | CV balanced acc | CV macro F1 |")
    add("|---|---|---:|---:|---:|---:|")
    for _, r in cv_table.head(10).iterrows():
        add(f"| {r['feature_variant']} | {r['model']} | {int(r['feature_dim'])} | "
            f"{base.fmt_pct(r['cv_accuracy'])} | {base.fmt_pct(r['cv_balanced_accuracy'])} | "
            f"{r['cv_macro_f1']:.3f} |")
    add("")
    add("Full table: `artifacts/wavelet_study/candidate_cv_results.csv`.")
    add("")
    add(f"Selected by CV (balanced accuracy primary): **{selected_variant} + {selected_model}**.")
    add("")
    cm = cv_metrics["confusion_matrix"]["rows_true_cols_pred"]
    add(f"- Emotion CV: accuracy **{base.fmt_pct(cv_metrics['accuracy'])}**, balanced "
        f"**{base.fmt_pct(cv_metrics['balanced_accuracy'])}**, macro F1 {cv_metrics['macro_f1']:.3f}"
        + (f", ROC-AUC {cv_metrics['roc_auc']:.3f}" if "roc_auc" in cv_metrics else "") + ".")
    add(f"- 95% session-bootstrap CI: accuracy {base.fmt_ci(cv_ci['accuracy_ci95'])}, "
        f"balanced {base.fmt_ci(cv_ci['balanced_accuracy_ci95'])}.")
    add(f"- Confusion matrix (true rows -1, +1; predicted cols -1, +1): {cm}.")
    add("")
    add("## 6. External driving test results")
    add("")
    add(f"- **Accuracy: {base.fmt_pct(driving_metrics['accuracy'])}** (target "
        f"{base.fmt_pct(TARGET_ACCURACY)}); balanced accuracy "
        f"**{base.fmt_pct(driving_metrics['balanced_accuracy'])}**.")
    add(f"- 95% session-cluster bootstrap CI: accuracy {base.fmt_ci(driving_metrics['accuracy_ci95'])}, "
        f"balanced {base.fmt_ci(driving_metrics['balanced_accuracy_ci95'])}.")
    add(f"- Majority baseline accuracy: {base.fmt_pct(driving_metrics['majority_baseline_accuracy'])}; "
        f"macro F1: {driving_metrics['macro_f1']:.3f}"
        + (f"; ROC-AUC: {driving_metrics['roc_auc']:.3f}" if "roc_auc" in driving_metrics else "") + ".")
    add(f"- Confusion matrix (true rows -1 STRESS, +1 CALM; predicted cols -1, +1): "
        f"{driving_metrics['confusion_matrix']['rows_true_cols_pred']}.")
    add(f"- Anxiety (STRESS, -1) recall: "
        f"{base.fmt_pct(driving_metrics['confusion_matrix']['anxiety_negative']['recall'])}; "
        f"Positive (CALM, +1) recall: "
        f"{base.fmt_pct(driving_metrics['confusion_matrix']['positive']['recall'])}.")
    add("")
    add("### Per-session driving metrics")
    add("")
    add("| Session | n | accuracy | balanced acc | anxiety recall | positive recall |")
    add("|---|---:|---:|---:|---:|---:|")
    for row in driving_metrics["per_session"]:
        add(f"| {row['session']} | {int(row['n'])} | {base.fmt_pct(row['accuracy'])} | "
            f"{base.fmt_pct(row['balanced_accuracy'])} | {base.fmt_pct(row['anxiety_recall'])} | "
            f"{base.fmt_pct(row['positive_recall'])} |")
    add("")
    add("## 7. Continuous score line charts")
    add("")
    add("Score = `P(+1) - P(-1) = 2*P(+1) - 1` in [-1, +1]; > 0 positive emotion, < 0 anxiety, "
        "0 neutral. A 15-epoch centred rolling median is overlaid on raw epoch scores.")
    add("")
    for p in line_chart_paths:
        add(f"- `{p}`")
    add("")
    add("## 8. Sensitivity analyses")
    add("")
    for name, res in sensitivity.items():
        add(f"- **{name}**: " + ", ".join(
            f"{k} {base.fmt_pct(v)}" if isinstance(v, float) else f"{k} {v}" for k, v in res.items()
        ))
    add("")
    add("## 9. Comparison with MFCC (same data/splits)")
    add("")
    if mfcc_ref:
        mc = mfcc_ref.get("emotion_cv_selected", {})
        md = mfcc_ref.get("driving_test", {})
        add("| Method | Emotion CV accuracy | Emotion CV balanced | Driving accuracy | Driving balanced |")
        add("|---|---:|---:|---:|---:|")
        add(f"| MFCC ({mfcc_ref.get('config', {}).get('selected_variant', '?')} + "
            f"{mfcc_ref.get('config', {}).get('selected_model', '?')}) | "
            f"{base.fmt_pct(mc.get('accuracy', float('nan')))} | "
            f"{base.fmt_pct(mc.get('balanced_accuracy', float('nan')))} | "
            f"{base.fmt_pct(md.get('accuracy', float('nan')))} | "
            f"{base.fmt_pct(md.get('balanced_accuracy', float('nan')))} |")
        add(f"| Wavelet ({selected_variant} + {selected_model}) | "
            f"{base.fmt_pct(cv_metrics['accuracy'])} | {base.fmt_pct(cv_metrics['balanced_accuracy'])} | "
            f"{base.fmt_pct(driving_metrics['accuracy'])} | {base.fmt_pct(driving_metrics['balanced_accuracy'])} |")
    else:
        add("MFCC reference metrics were not found in `artifacts/mfcc_study/metrics.json`. "
            "Run `analysis/mfcc_study.py` first for a side-by-side comparison.")
    add("")
    add("## 10. Failure analysis: why 80% was not reached")
    add("")
    if driving_metrics["accuracy"] >= TARGET_ACCURACY:
        add("The target was reached on the held-out driving test. Check confidence intervals, "
            "small-sample caveats and leakage assumptions before making strong claims.")
    else:
        add(f"The frozen pipeline reached **{base.fmt_pct(driving_metrics['accuracy'])}** accuracy "
            f"on the driving test vs the {base.fmt_pct(TARGET_ACCURACY)} target and a "
            f"{base.fmt_pct(driving_metrics['majority_baseline_accuracy'])} majority baseline. "
            "The evidence points to these root causes:")
    add("")
    for item in diagnostics.get("failure_bullets", []):
        add(f"- {item}")
    add("")
    add("## 11. Limitations and next steps")
    add("")
    override_sessions = included_df.loc[included_df["signal_check_overrides"] > 0, "session"].tolist()
    add(f"- Only {len(included)} sessions ("
        f"{len([s for s in included if s in base.COMPLETE_QUESTIONNAIRE])} complete-questionnaire + older "
        "full-stage) were usable; minimum sample 12 is not met. Adjacent 2 s epochs overlap by 1 s.")
    add("- AF7/TP10 were removed as instructed; two channels prevent spatial filtering/ICA. "
        f"Signal overrides were used in: {', '.join(override_sessions) if override_sessions else 'none'}.")
    add("- Emotion video labels (happy/calm vs fear/sad) are a different construct/domain from "
        "calm vs stress driving; wavelets cannot fix label mismatch.")
    add("- Low delta/alpha power, 256 Hz sampling and noisy contacts limit the signal available to "
        "DWT/CWT; 2 s epochs are short for low-frequency wavelets and CWT boundary effects.")
    add("- Next: collect >=12-15 clean participants without overrides, fix recording gaps, use "
        "task-matched labels, and validate with participant-level nested CV before comparing "
        "wavelet, band-power and MFCC features.")
    add("")
    add("## 12. Reproducibility")
    add("")
    add("- Run: `.venv\\Scripts\\python.exe analysis\\wavelet_study.py`")
    add("- Shared preprocessing/evaluation helpers: `analysis/mfcc_study.py`; this script: "
        "`analysis/wavelet_study.py`.")
    add("- Outputs: `artifacts/wavelet_study/` and this report. AF8+TP9 only; no synthetic data.")
    add("")
    path.write_text("\n".join(out) + "\n", encoding="utf-8")


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------
def main() -> int:
    global SEED
    parser = argparse.ArgumentParser(description="NeuroDrive wavelet emotion-to-driving study (AF8+TP9)")
    parser.add_argument("--trim", type=float, default=base.PRIMARY_TRIM_S)
    parser.add_argument("--out-dir", type=Path, default=DEFAULT_OUT_DIR)
    parser.add_argument("--report", type=Path, default=DEFAULT_REPORT)
    parser.add_argument("--seed", type=int, default=SEED)
    parser.add_argument("--no-sensitivity", action="store_true")
    args = parser.parse_args()
    SEED = int(args.seed)
    np.random.seed(SEED)
    base.SEED = SEED
    t_start = time.time()
    out_dir: Path = args.out_dir
    out_dir.mkdir(parents=True, exist_ok=True)

    print("[1/7] Auditing raw sessions (shared with MFCC study)...", flush=True)
    audit = base.audit_sessions()
    audit.to_csv(out_dir / "audit_sessions.csv", index=False)
    included = audit.loc[audit["included"], "session"].tolist()
    if not included:
        raise RuntimeError("No sessions passed the audit inclusion criteria.")
    print("  included:", included, flush=True)

    print(f"[2/7] AF8+TP9 epoching (trim={args.trim:g}s)...", flush=True)
    emo_data = base.build_emotion_dataset(included, trim_s=args.trim)
    drv_data = base.build_driving_dataset(included, trim_s=args.trim)
    emo_data.coverage.to_csv(out_dir / "emotion_epoch_coverage.csv", index=False)
    drv_data.coverage.to_csv(out_dir / "driving_epoch_coverage.csv", index=False)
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

    print("[3/7] Extracting DWT/CWT variants on emotion epochs...", flush=True)
    emo_features: Dict[str, np.ndarray] = {}
    for cfg in WAVELET_VARIANTS:
        t0 = time.time()
        X = extract_wavelet_features(emo_data.epochs, cfg)
        expected = len(wavelet_feature_names(cfg))
        if X.shape[1] != expected:
            raise RuntimeError(f"{cfg.name}: got {X.shape[1]} features, expected {expected}")
        if not np.isfinite(X).all():
            raise RuntimeError(f"{cfg.name}: non-finite wavelet features")
        emo_features[cfg.name] = X
        print(f"  {cfg.name}: shape={X.shape} ({time.time() - t0:.1f}s)", flush=True)

    print("[4/7] Running emotion leave-one-session-out CV for all candidates...", flush=True)
    candidates = base.build_candidates()
    cv_table = wavelet_candidate_cv(emo_features, y_emo, g_emo, candidates)
    cv_table.to_csv(out_dir / "candidate_cv_results.csv", index=False)
    print(cv_table.head(8).to_string(index=False), flush=True)
    best = cv_table.iloc[0]
    selected_variant_name = str(best["feature_variant"])
    selected_model_name = str(best["model"])
    selected_cfg = next(c for c in WAVELET_VARIANTS if c.name == selected_variant_name)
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
    emo_export = emo_data.meta.copy()
    for name, col in zip(wavelet_feature_names(selected_cfg), X_emo.T):
        emo_export[name] = col
    emo_export.to_csv(out_dir / "emotion_epochs_features_selected.csv", index=False)

    print("[5/7] Refitting selected model and evaluating frozen driving test...", flush=True)
    final_model = selected_factory(True)
    final_model.fit(X_emo, y_emo)
    t0 = time.time()
    X_drv = extract_wavelet_features(drv_data.epochs, selected_cfg)
    print(f"  driving {selected_cfg.name} features: {X_drv.shape} ({time.time() - t0:.1f}s)", flush=True)
    drv_pred = final_model.predict(X_drv)
    drv_prob = base.positive_probability(final_model, X_drv)
    drv_score = base.score_to_valence(drv_prob)
    drv_metrics = base.compute_metrics(y_drv, drv_pred, drv_prob)
    drv_metrics["accuracy_ci95"] = list(base.bootstrap_ci(y_drv, drv_pred, g_drv, "accuracy"))
    drv_metrics["balanced_accuracy_ci95"] = list(base.bootstrap_ci(y_drv, drv_pred, g_drv, "balanced_accuracy"))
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
    for name, col in zip(wavelet_feature_names(selected_cfg), X_drv.T):
        drv_export[name] = col
    drv_export = pd.concat(
        [drv_predictions, drv_export.drop(columns=list(drv_data.meta.columns))], axis=1
    )
    drv_export.to_csv(out_dir / "driving_epochs_features_selected.csv", index=False)
    print(f"  driving accuracy={drv_metrics['accuracy']:.3f} "
          f"(balanced={drv_metrics['balanced_accuracy']:.3f}, "
          f"majority={drv_metrics['majority_baseline_accuracy']:.3f})", flush=True)

    print("[6/7] Plotting continuous score line charts...", flush=True)
    line_chart_paths = base.plot_score_timelines(drv_predictions, out_dir, title_prefix="wavelet")

    print("[7/7] Sensitivity analyses and diagnostics...", flush=True)
    sensitivity: Dict[str, Any] = {}
    if not args.no_sensitivity:
        mask_emoq = emo_data.meta["session"].isin(base.COMPLETE_QUESTIONNAIRE).to_numpy()
        mask_drvq = drv_data.meta["session"].isin(base.COMPLETE_QUESTIONNAIRE).to_numpy()
        if mask_emoq.sum() and mask_drvq.sum():
            mq = selected_factory(True)
            mq.fit(X_emo[mask_emoq], y_emo[mask_emoq])
            pq = mq.predict(X_drv[mask_drvq])
            mq_met = base.compute_metrics(y_drv[mask_drvq], pq,
                                          base.positive_probability(mq, X_drv[mask_drvq]))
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
                X_alt = extract_wavelet_features(alt.epochs, selected_cfg)
                y_alt = alt.meta["label"].to_numpy(dtype=int)
                p_alt = final_model.predict(X_alt)
                alt_met = base.compute_metrics(y_alt, p_alt,
                                               base.positive_probability(final_model, X_alt))
                sensitivity[f"driving_trim_{trim:g}s"] = {
                    "n_test_epochs": int(len(y_alt)),
                    "accuracy": float(alt_met["accuracy"]),
                    "balanced_accuracy": float(alt_met["balanced_accuracy"]),
                }
            except Exception as exc:  # pragma: no cover
                sensitivity[f"driving_trim_{trim:g}s"] = {"error": str(exc)}

    diagnostics: Dict[str, Any] = {}
    bullets: List[str] = []
    skf = StratifiedKFold(n_splits=5, shuffle=True, random_state=SEED)
    rand_acc: List[float] = []
    for tr, te in skf.split(X_emo, y_emo):
        mm = clone(selected_factory(False))
        mm.fit(X_emo[tr], y_emo[tr])
        rand_acc.append(float(accuracy_score(y_emo[te], mm.predict(X_emo[te]))))
    diagnostics["emotion_random_5fold_accuracy_selected"] = float(np.mean(rand_acc))
    bullets.append(
        f"Random epoch 5-fold CV on the selected wavelet features gave "
        f"{base.fmt_pct(diagnostics['emotion_random_5fold_accuracy_selected'])}, while grouped "
        f"leave-one-session-out CV gave {base.fmt_pct(cv_metrics['accuracy'])}. Overlapping 2 s "
        "epochs leak session-specific information under random splits; the grouped result is the "
        "honest estimate."
    )
    bp = base.bandpower_diagnostic_features(emo_data.epochs)
    bp_pred, _ = base.run_loso_cv(dict(candidates)["LR_C0.1"], bp, y_emo, g_emo, probability=False)
    diagnostics["bandpower_loso_accuracy"] = float(accuracy_score(y_emo, bp_pred))
    diagnostics["bandpower_loso_balanced_accuracy"] = float(balanced_accuracy_score(y_emo, bp_pred))
    bullets.append(
        f"Simple AF8/TP9 band-power baseline with identical grouped CV reached "
        f"{base.fmt_pct(diagnostics['bandpower_loso_accuracy'])} accuracy "
        f"({base.fmt_pct(diagnostics['bandpower_loso_balanced_accuracy'])} balanced), near chance."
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
        f"({base.fmt_pct(diag_best[1])} balanced) in leave-one-session-out CV with the selected "
        f"wavelet features, vs {base.fmt_pct(drv_metrics['majority_baseline_accuracy'])} "
        "majority baseline."
    )
    emo_valid = int(emo_data.coverage["valid_epochs"].sum())
    emo_total = int(emo_data.coverage["total_epochs"].sum())
    drv_valid = int(drv_data.coverage["valid_epochs"].sum())
    drv_total = int(drv_data.coverage["total_epochs"].sum())
    diagnostics["emotion_valid_pct"] = 100.0 * emo_valid / emo_total if emo_total else 0.0
    diagnostics["driving_valid_pct"] = 100.0 * drv_valid / drv_total if drv_total else 0.0
    override_sessions = audit.loc[audit["included"] & (audit["signal_check_overrides"] > 0), "session"].tolist()
    bullets.append(
        f"Signal quality is modest: {diagnostics['emotion_valid_pct']:.1f}% of possible emotion "
        f"epochs and {diagnostics['driving_valid_pct']:.1f}% of possible driving epochs passed "
        f"the two-channel artifact checks; only {len(included)} sessions (minimum sample 12 not "
        f"met); signal-quality overrides were used in: "
        f"{', '.join(override_sessions) if override_sessions else 'none'}."
    )
    bullets.append(
        "Label/domain mismatch: training uses 60 s emotion-video stages (happy/calm vs fear/sad), "
        "testing uses calm vs stressful simulated driving. Wavelet features cannot bridge a "
        "construct/domain mismatch on their own."
    )
    bullets.append(
        "Wavelet limitations on this dataset: only 2 channels, short 2 s epochs (less than one "
        "low-delta Morlet cycle with high n_cycles), low alpha power, noisy contacts and raw "
        "gaps; CWT edge effects and DWT boundary handling add variance on short epochs."
    )
    diagnostics["failure_bullets"] = bullets

    metrics_payload = {
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "target_accuracy": TARGET_ACCURACY,
        "target_achieved_on_driving": bool(drv_metrics["accuracy"] >= TARGET_ACCURACY),
        "config": {
            "channels": list(CHANNELS), "trim_s": args.trim,
            "window_s": base.WINDOW_S, "step_s": base.STEP_S, "seed": SEED,
            "selected_variant": selected_variant_name,
            "selected_model": selected_model_name,
            "selected_variant_params": dict(selected_cfg.__dict__),
        },
        "data": {
            "included_sessions": included,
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
    (out_dir / "metrics.json").write_text(json.dumps(metrics_payload, indent=2, default=str), encoding="utf-8")

    mfcc_ref = load_mfcc_reference()
    write_report(
        path=args.report, audit=audit, included=included,
        emo_cov=emo_data.coverage, drv_cov=drv_data.coverage,
        emo_counts={"n_epochs": int(len(y_emo)), "positive": int((y_emo == 1).sum()),
                    "negative": int((y_emo == -1).sum())},
        drv_counts={"n_epochs": int(len(y_drv)), "positive": int((y_drv == 1).sum()),
                    "negative": int((y_drv == -1).sum())},
        cv_table=cv_table, selected_variant=selected_variant_name, selected_model=selected_model_name,
        cv_metrics=cv_metrics, cv_ci=cv_ci, driving_metrics=drv_metrics,
        line_chart_paths=line_chart_paths, sensitivity=sensitivity, diagnostics=diagnostics,
        raw_gaps=raw_gaps, mfcc_ref=mfcc_ref, elapsed_s=time.time() - t_start, trim_s=args.trim,
    )

    print("\nDONE")
    print(f"  Report: {args.report}")
    print(f"  Artifacts: {out_dir}")
    print(f"  Emotion CV accuracy: {cv_metrics['accuracy']:.3f} "
          f"(balanced {cv_metrics['balanced_accuracy']:.3f})")
    print(f"  Driving accuracy: {drv_metrics['accuracy']:.3f} "
          f"(balanced {drv_metrics['balanced_accuracy']:.3f}); target {TARGET_ACCURACY:.2f} "
          f"{'ACHIEVED' if drv_metrics['accuracy'] >= TARGET_ACCURACY else 'NOT ACHIEVED'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
