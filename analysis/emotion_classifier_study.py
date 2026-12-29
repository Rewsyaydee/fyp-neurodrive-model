#!/usr/bin/env python3
"""Pooled 4-channel EEG emotion/anxiety classifier study.

Primary goal (updated by supervisors):
- Classify emotion-video labels as anxiety vs non-anxiety:
  FEAR + SAD = anxiety (-1); HAPPY + CALM = non-anxiety (+1).
- Use all four channels AF7, AF8, TP9, TP10.
- Pool local NeuroDrive sessions and anonymised external participants.
- Primary metric: participant-grouped pooled cross-validation accuracy.
- Local epochs keep the strict 100 uV artifact threshold; external epochs use
  a documented relaxed threshold (default 300 uV) with strict/relaxed sensitivity.
- Driving simulator data is only a frozen downstream test, never used for
  feature/model selection or tuning.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
import time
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
from sklearn.ensemble import ExtraTreesClassifier  # noqa: E402
from sklearn.metrics import accuracy_score, balanced_accuracy_score, f1_score, roc_auc_score  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from analysis import external_study as ext  # noqa: E402
from analysis import mfcc_study as base  # noqa: E402
from analysis import mfcc_study_4ch as m4  # noqa: E402
from analysis import wavelet_study as wavelet  # noqa: E402

DEFAULT_OUT = ROOT / "artifacts" / "emotion_classifier_study"
DEFAULT_REPORT = ROOT / "reports" / "emotion_classifier_report.md"
EXTERNAL_RAW = ext.EXTERNAL_RAW
LOCAL_DRIVING_FROZEN = True
TARGET_ACCURACY = 0.80
CHANNELS = m4.CHANNELS_4
BANDS = {
    "delta": (1.0, 4.0),
    "theta": (4.0, 8.0),
    "alpha": (8.0, 13.0),
    "beta": (13.0, 30.0),
    "gamma": (30.0, 45.0),
}


@dataclass
class EmotionData4:
    epochs: np.ndarray
    meta: pd.DataFrame
    coverage: pd.DataFrame


def build_local_emotion_4(sessions: Sequence[str], trim_s: float = base.PRIMARY_TRIM_S) -> EmotionData4:
    data = m4.build_emotion_dataset_4(sessions, trim_s=trim_s)
    meta = data.meta.copy()
    meta["domain"] = "local"
    meta["participant"] = meta["session"]
    return EmotionData4(epochs=data.epochs, meta=meta, coverage=data.coverage)


def build_local_driving_4(sessions: Sequence[str], trim_s: float = base.PRIMARY_TRIM_S) -> EmotionData4:
    data = m4.build_driving_dataset_4(sessions, trim_s=trim_s)
    meta = data.meta.copy()
    meta["domain"] = "local"
    meta["participant"] = meta["session"]
    return EmotionData4(epochs=data.epochs, meta=meta, coverage=data.coverage)


def build_external_emotion_4(
    ids: Sequence[str],
    *,
    raw_dir: Path = EXTERNAL_RAW,
    trim_s: float = base.PRIMARY_TRIM_S,
    cap_s: float = 60.0,
    artifact_ptp_uv: float = 300.0,
) -> EmotionData4:
    all_epochs: List[np.ndarray] = []
    meta_rows: List[Dict[str, Any]] = []
    cov_rows: List[Dict[str, Any]] = []
    old_ptp = base.ARTIFACT_AMPLITUDE_PTP_UV
    old_rail = base.ARTIFACT_RAIL_VALUE
    old_tol = base.ARTIFACT_RAIL_TOL
    base.ARTIFACT_AMPLITUDE_PTP_UV = float(artifact_ptp_uv)
    # Classic Muse raw data is clipped near +/-1000 uV (not OpenMuse's 1450 rail).
    base.ARTIFACT_RAIL_VALUE = 1000.0
    base.ARTIFACT_RAIL_TOL = 0.5
    try:
        for ext_id in ids:
            for stage in ("emotion_happy", "emotion_calm", "emotion_fear", "emotion_sad"):
                path = raw_dir / ext_id / f"{ext_id}_{stage}.csv"
                if not path.exists():
                    continue
                df = pd.read_csv(path, usecols=["lsl_time_s", "af7", "af8", "tp9", "tp10"])
                for col in ("lsl_time_s", "af7", "af8", "tp9", "tp10"):
                    df[col] = pd.to_numeric(df[col], errors="coerce")
                df = df.dropna().sort_values("lsl_time_s")
                if len(df) < 100:
                    continue
                times = df["lsl_time_s"].to_numpy(dtype=float)
                data = df[["af7", "af8", "tp9", "tp10"]].to_numpy(dtype=float).T
                label = base.EMOTION_LABELS[stage.replace("emotion_", "").upper()]
                seg_end = min(float(times[-1]), float(cap_s)) if cap_s > 0 else float(times[-1])
                eps, spans, total, valid, cov = m4.slice_interval_epochs_4(
                    times, data, 0.0, seg_end, trim_s=trim_s
                )
                cov_rows.append({
                    "dataset": "external_emotion_4ch",
                    "session": ext_id,
                    "stage": stage,
                    "condition": stage.replace("emotion_", "").upper(),
                    "label": label,
                    "segment_index": 0,
                    **cov,
                })
                for ep_i, (ep, (ep_start, ep_end)) in enumerate(zip(eps, spans)):
                    all_epochs.append(ep)
                    meta_rows.append({
                        "session": ext_id,
                        "participant": ext_id,
                        "domain": "external",
                        "stage": stage,
                        "condition": stage.replace("emotion_", "").upper(),
                        "label": label,
                        "segment_index": 0,
                        "epoch_index": ep_i,
                        "start_lsl_s": ep_start,
                        "end_lsl_s": ep_end,
                        "segment_start_lsl_s": 0.0,
                        "segment_end_lsl_s": float(seg_end),
                    })
    finally:
        base.ARTIFACT_AMPLITUDE_PTP_UV = old_ptp
        base.ARTIFACT_RAIL_VALUE = old_rail
        base.ARTIFACT_RAIL_TOL = old_tol
    return EmotionData4(
        epochs=np.stack(all_epochs) if all_epochs else np.zeros((0, 4, int(base.WINDOW_S * base.FS)), dtype=np.float32),
        meta=pd.DataFrame(meta_rows),
        coverage=pd.DataFrame(cov_rows),
    )


def combine_4(parts: Sequence[EmotionData4]) -> EmotionData4:
    epochs = np.concatenate([p.epochs for p in parts], axis=0)
    meta = pd.concat([p.meta for p in parts], ignore_index=True)
    coverage = pd.concat([p.coverage for p in parts], ignore_index=True)
    return EmotionData4(epochs=epochs, meta=meta, coverage=coverage)


# ---------------------------------------------------------------------------
# 4-channel qEEG features
# ---------------------------------------------------------------------------
QEEG_VARIANTS = ("rel_4ch", "rel_ratios_4ch", "log_ratios_4ch", "full_4ch")


@dataclass(frozen=True)
class FusionVariant:
    name: str
    qeeg: str | None
    mfcc: str | None
    wavelet: str | None


FUSION_VARIANTS = (
    FusionVariant("fusion_qfull_mv5_wcwt", "full_4ch", "v5_f0.25_h0.125_m26_c13_mean", "cwt_morlet_nc4_power"),
    FusionVariant("fusion_qrel_mv5_wcwt", "rel_ratios_4ch", "v5_f0.25_h0.125_m26_c13_mean", "cwt_morlet_nc4_power"),
    FusionVariant("fusion_mv5_wcwt", None, "v5_f0.25_h0.125_m26_c13_mean", "cwt_morlet_nc4_power"),
    FusionVariant("fusion_qfull_mv7_wcwt", "full_4ch", "v7_f0.50_h0.25_m40_c20", "cwt_morlet_nc4_power"),
)
_MFCC_BY_NAME = {c.name: c for c in base.MFCC_VARIANTS}
_WAVELET_BY_NAME = {c.name: c for c in wavelet.WAVELET_VARIANTS}


def fusion_feature_names_4(cfg: FusionVariant) -> List[str]:
    names: List[str] = []
    if cfg.qeeg:
        names.extend(qeeg_feature_names_4(cfg.qeeg))
    if cfg.mfcc:
        names.extend(m4.mfcc_feature_names_4(_MFCC_BY_NAME[cfg.mfcc]))
    if cfg.wavelet:
        names.extend(wavelet_feature_names_4(_WAVELET_BY_NAME[cfg.wavelet]))
    return names


def extract_fusion_features_4(epochs: np.ndarray, cfg: FusionVariant) -> np.ndarray:
    parts: List[np.ndarray] = []
    if cfg.qeeg:
        parts.append(extract_qeeg_features_4(epochs, cfg.qeeg))
    if cfg.mfcc:
        parts.append(m4.extract_mfcc_features_4(epochs, _MFCC_BY_NAME[cfg.mfcc]))
    if cfg.wavelet:
        parts.append(extract_wavelet_features_4(epochs, _WAVELET_BY_NAME[cfg.wavelet]))
    if not parts:
        raise ValueError("Fusion variant has no feature components")
    return np.concatenate(parts, axis=1)


def qeeg_feature_names_4(variant: str) -> List[str]:
    names: List[str] = []
    for ch in CHANNELS:
        key = ch.lower()
        if variant in ("log_ratios_4ch", "full_4ch"):
            for band in BANDS:
                names.append(f"{key}_{band}_log")
        if variant in ("rel_4ch", "rel_ratios_4ch", "full_4ch"):
            for band in BANDS:
                names.append(f"{key}_{band}_rel")
        if variant in ("rel_ratios_4ch", "log_ratios_4ch", "full_4ch"):
            names.extend([f"{key}_tbr", f"{key}_alpha_theta"])
    if variant in ("rel_ratios_4ch", "log_ratios_4ch", "full_4ch"):
        names.extend(["faa", "taa"])
    return names


def extract_qeeg_features_4(epochs: np.ndarray, variant: str, fs: float = base.FS) -> np.ndarray:
    freqs, psd = welch(
        epochs.astype(np.float64), fs=fs, nperseg=256, noverlap=128,
        detrend="constant", scaling="density", axis=-1,
    )
    rows: List[List[float]] = []
    for n in range(epochs.shape[0]):
        feats: List[float] = []
        abs_power: Dict[Tuple[int, str], float] = {}
        rel_power: Dict[Tuple[int, str], float] = {}
        for ch in range(4):
            bp: Dict[str, float] = {}
            for band, (lo, hi) in BANDS.items():
                mask = (freqs >= lo) & (freqs < hi)
                bp[band] = float(np.trapz(psd[n, ch, mask], freqs[mask])) if np.any(mask) else 0.0
                abs_power[(ch, band)] = bp[band]
            total = sum(bp.values()) + 1e-12
            for band in BANDS:
                rel_power[(ch, band)] = bp[band] / total
            if variant in ("log_ratios_4ch", "full_4ch"):
                for band in BANDS:
                    feats.append(float(math.log(bp[band] + 1e-12)))
            if variant in ("rel_4ch", "rel_ratios_4ch", "full_4ch"):
                for band in BANDS:
                    feats.append(float(rel_power[(ch, band)]))
            if variant in ("rel_ratios_4ch", "log_ratios_4ch", "full_4ch"):
                feats.append(float(bp["theta"] / (bp["beta"] + 1e-12)))
                feats.append(float(bp["alpha"] / (bp["theta"] + 1e-12)))
        if variant in ("rel_ratios_4ch", "log_ratios_4ch", "full_4ch"):
            feats.append(float(math.log(abs_power[(1, "alpha")] + 1e-12) - math.log(abs_power[(0, "alpha")] + 1e-12)))
            feats.append(float(math.log(abs_power[(3, "alpha")] + 1e-12) - math.log(abs_power[(2, "alpha")] + 1e-12)))
        rows.append(feats)
    return np.asarray(rows, dtype=float)


# ---------------------------------------------------------------------------
# 4-channel wavelet wrappers
# ---------------------------------------------------------------------------
def wavelet_feature_names_4(cfg: wavelet.WaveletVariant) -> List[str]:
    if cfg.method == "dwt":
        names = wavelet.dwt_feature_names(cfg)
    else:
        names = wavelet.cwt_feature_names(cfg)
    # Replace the two-channel channel-label prefix space by expanding to 4 channels.
    # Rebuild explicitly instead of relying on the 2-channel names.
    names = []
    if cfg.method == "dwt":
        bands = wavelet.dwt_subband_names(cfg.level)
        for ch in CHANNELS:
            key = ch.lower()
            for band in bands:
                if cfg.feature_set in ("log_energy", "entropy", "full"):
                    names.append(f"{key}_dwt_{band}_logE")
                if cfg.feature_set == "full":
                    names.append(f"{key}_dwt_{band}_relE")
            if cfg.feature_set in ("entropy", "full"):
                names.append(f"{key}_dwt_wavelet_entropy")
    else:
        for ch in CHANNELS:
            key = ch.lower()
            for band in wavelet.CWT_BANDS:
                names.append(f"{key}_cwt_{band}_logmean")
            for band in wavelet.CWT_BANDS:
                names.append(f"{key}_cwt_{band}_rel")
            if cfg.include_std:
                for band in wavelet.CWT_BANDS:
                    names.append(f"{key}_cwt_{band}_logstd")
            names.append(f"{key}_cwt_wavelet_entropy")
    return names


def extract_wavelet_features_4(epochs: np.ndarray, cfg: wavelet.WaveletVariant) -> np.ndarray:
    """Extract 4-channel DWT or CWT features by concatenating channel features."""
    # Reuse the 2-channel implementation by treating each channel as a 2-channel
    # pass? That would duplicate work. Implement directly using the same logic.
    eps = 1e-12
    if cfg.method == "dwt":
        import pywt

        rows: List[List[float]] = []
        for ep in epochs.astype(np.float64, copy=False):
            feats: List[float] = []
            for ch in range(4):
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
    # CWT (MNE)
    from mne.time_frequency import tfr_array_morlet

    freqs = wavelet.cwt_frequencies()
    band_indices = {
        band: [i for i, f in enumerate(freqs) if lo <= f <= hi]
        for band, (lo, hi) in wavelet.CWT_BANDS.items()
    }
    rows = []
    batch_size = 64
    for start in range(0, epochs.shape[0], batch_size):
        batch = epochs[start:start + batch_size].astype(np.float64)
        power = tfr_array_morlet(
            batch, sfreq=base.FS, freqs=freqs, n_cycles=cfg.n_cycles,
            output="power", n_jobs=1, decim=1,
        )
        for n in range(batch.shape[0]):
            feats = []
            for ch in range(4):
                band_time = {}
                means = {}
                for band, idx in band_indices.items():
                    bt = power[n, ch, idx, :].mean(axis=0)
                    band_time[band] = bt
                    means[band] = float(np.mean(bt))
                total = float(sum(means.values())) + eps
                for band in wavelet.CWT_BANDS:
                    feats.append(float(np.log(means[band] + eps)))
                rel = {band: means[band] / total for band in wavelet.CWT_BANDS}
                for band in wavelet.CWT_BANDS:
                    feats.append(float(rel[band]))
                if cfg.include_std:
                    for band in wavelet.CWT_BANDS:
                        feats.append(float(np.std(np.log(np.maximum(band_time[band], eps)))))
                feats.append(float(-sum(p * math.log(max(p, eps)) for p in rel.values())))
            rows.append(feats)
    return np.asarray(rows, dtype=float)


def candidate_cv(
    features: Dict[str, np.ndarray],
    variant_names: Sequence[str],
    y: np.ndarray,
    groups: np.ndarray,
    candidates: List[Tuple[str, Callable[[bool], Any]]],
) -> pd.DataFrame:
    rows: List[Dict[str, Any]] = []
    for variant in variant_names:
        X = features[variant]
        for model_name, factory in candidates:
            oof_pred, _ = base.run_loso_cv(factory, X, y, groups, probability=False)
            rows.append({
                "feature_variant": variant,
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


def family_spec(family: str):
    if family == "mfcc4":
        return (
            list(base.MFCC_VARIANTS),
            [v.name for v in base.MFCC_VARIANTS],
            lambda epochs, cfg: m4.extract_mfcc_features_4(epochs, cfg),
            m4.mfcc_feature_names_4,
        )
    if family == "qeeg4":
        return (
            list(QEEG_VARIANTS),
            list(QEEG_VARIANTS),
            lambda epochs, cfg: extract_qeeg_features_4(epochs, cfg),
            qeeg_feature_names_4,
        )
    if family == "wavelet4":
        return (
            list(wavelet.WAVELET_VARIANTS),
            [v.name for v in wavelet.WAVELET_VARIANTS],
            lambda epochs, cfg: extract_wavelet_features_4(epochs, cfg),
            wavelet_feature_names_4,
        )
    if family == "fusion4":
        return (
            list(FUSION_VARIANTS),
            [v.name for v in FUSION_VARIANTS],
            extract_fusion_features_4,
            fusion_feature_names_4,
        )
    raise ValueError(family)


def evaluate_predictions(
    X: np.ndarray,
    y: np.ndarray,
    groups: np.ndarray,
    domain: np.ndarray,
    factory: Callable[[bool], Any],
) -> Tuple[Dict[str, Any], Dict[str, Any], pd.DataFrame]:
    pred, prob = base.run_loso_cv(factory, X, y, groups, probability=True)
    metrics = base.compute_metrics(y, pred, prob)
    ci = {
        "accuracy_ci95": list(base.bootstrap_ci(y, pred, groups, "accuracy")),
        "balanced_accuracy_ci95": list(base.bootstrap_ci(y, pred, groups, "balanced_accuracy")),
    }
    per = base.per_session_metrics(y, pred, groups)
    for name in ("local", "external"):
        mask = domain == name
        if np.any(mask):
            m = base.compute_metrics(y[mask], pred[mask], prob[mask])
            metrics[f"{name}_heldout"] = {
                "n": int(mask.sum()),
                "accuracy": float(m["accuracy"]),
                "balanced_accuracy": float(m["balanced_accuracy"]),
                "macro_f1": float(m["macro_f1"]),
                "roc_auc": float(m["roc_auc"]) if "roc_auc" in m else None,
                "majority_baseline_accuracy": float(m["majority_baseline_accuracy"]),
            }
    df = pd.DataFrame({
        "participant": groups,
        "domain": domain,
        "label": y,
        "pred_label": pred,
        "p_positive": prob,
        "score": base.score_to_valence(prob),
    })
    return metrics, ci, df


def write_report(
    path: Path,
    args: argparse.Namespace,
    results: Dict[str, Any],
    local_counts: Dict[str, Any],
    external_counts: Dict[str, Any],
    combined_counts: Dict[str, Any],
) -> None:
    lines: List[str] = []
    add = lines.append
    add("# NeuroDrive 4-Channel Emotion/Anxiety Classifier Report")
    add("")
    add(f"Generated: {datetime.now().isoformat(timespec='seconds')}")
    add("")
    mode_text = (
        "using local NeuroDrive sessions only (local-only baseline)"
        if getattr(args, "local_only", False)
        else "pooling local NeuroDrive and anonymised external participants"
    )
    add("Primary objective: classify **anxiety (FEAR+SAD) vs non-anxiety (HAPPY+CALM)** "
        f"from emotion-video epochs using all four channels (AF7, AF8, TP9, TP10), {mode_text}. "
        "Driving segments are only a frozen downstream test and are never used for "
        "feature/model selection.")
    add("")
    add("## Protocol")
    add("")
    local_only = bool(getattr(args, "local_only", False))
    if local_only:
        add("- Local artifact amplitude threshold: 100 µV peak-to-peak; no external data used.")
        add(f"- Trim {args.trim:g} s; 2 s epochs / 1 s step; 1–45 Hz band-pass + 50 Hz notch; "
            "all four channels required clean per epoch.")
        add("- Primary metric: leave-one-session-out CV accuracy across local sessions.")
    else:
        add(f"- Local artifact amplitude threshold: 100 µV peak-to-peak; external threshold: "
            f"**{args.external_ptp_uv:g} µV** (documented relaxed cleaning; classic Muse ±1000 µV rail check).")
        add(f"- Trim {args.trim:g} s; external emotion stage cap {args.cap:g} s; 2 s epochs / 1 s step; "
            "1–45 Hz band-pass + 50 Hz notch; all four channels required clean per epoch.")
        add("- Primary metric: pooled participant-grouped leave-one-out CV accuracy "
            "(local + external held-out participants). Local-held-out and external-held-out "
            "breakdowns are reported separately.")
    add("- External emotion labels: HAPPY/CALM = non-anxiety (+1); FEAR/SAD = anxiety (−1).")
    add("- Driving test: frozen local CALM-vs-STRESS segments, evaluated once after the classifier is selected.")
    add("")
    add("## Data")
    add("")
    add(f"- Local emotion epochs: **{local_counts['n_epochs']}** from {local_counts['n_sessions']} sessions.")
    add(f"- External emotion epochs: **{external_counts['n_epochs']}** from {external_counts['n_sessions']} participants.")
    add(f"- Pooled emotion epochs: **{combined_counts['n_epochs']}** from {combined_counts['n_sessions']} participants/groups.")
    add("")
    out_dir_path = Path(args.out_dir)
    ext_cov_path = out_dir_path / "external_emotion_coverage.csv"
    if not local_only and ext_cov_path.exists():
        try:
            cov = pd.read_csv(ext_cov_path)
            if len(cov):
                g = cov.groupby("session")[["total_epochs", "valid_epochs"]].sum()
                g = g[g["valid_epochs"] > 0].sort_values("valid_epochs", ascending=False)
                add(f"External participants contributing at least one clean epoch: **{len(g)}**.")
                add("")
                add("| External ID | Valid epochs | Total possible | Valid % |")
                add("|---|---:|---:|---:|")
                for sid, row in g.iterrows():
                    total = max(int(row["total_epochs"]), 1)
                    add(f"| {sid} | {int(row['valid_epochs'])} | {int(row['total_epochs'])} | "
                        f"{100.0 * int(row['valid_epochs']) / total:.1f}% |")
                add("")
        except Exception:
            pass
    local_cov_path = out_dir_path / "local_emotion_coverage.csv"
    if local_cov_path.exists():
        try:
            lcov = pd.read_csv(local_cov_path)
            if len(lcov):
                lg = lcov.groupby("session")["valid_epochs"].sum()
                contributed = lg[lg > 0]
                add(f"Local sessions contributing at least one clean 4-channel emotion epoch: "
                    f"**{len(contributed)}** (valid epoch range {int(contributed.min())}–{int(contributed.max())}).")
                add("")
        except Exception:
            pass
    add("## 4-Channel Emotion CV Results")
    add("")
    add("| Family | Selected variant + model | CV acc (balanced) | CV macro F1 | ROC-AUC | CV 95% CI | Local held-out acc (bal) | External held-out acc (bal) | Driving acc (bal) | Driving majority | 80%? |")
    add("|---|---|---:|---:|---:|---|---:|---:|---:|---:|---|")
    for family, r in results.items():
        cv = r["emotion_cv"]
        ci = r["emotion_cv_ci95"]["accuracy_ci95"]
        loc = cv.get("local_heldout", {})
        ex = cv.get("external_heldout", {})
        drv = r["driving_test"]
        add(f"| {family} | `{r['selected_variant']}` + `{r['selected_model']}` | "
            f"{base.fmt_pct(cv['accuracy'])} ({base.fmt_pct(cv['balanced_accuracy'])}) | "
            f"{base.fmt_pct(cv.get('macro_f1'))} | {base.fmt_pct(cv.get('roc_auc'))} | "
            f"{base.fmt_ci(ci)} | "
            f"{base.fmt_pct(loc.get('accuracy')) if loc else '—'} ({base.fmt_pct(loc.get('balanced_accuracy')) if loc else '—'}) | "
            f"{base.fmt_pct(ex.get('accuracy')) if ex else '—'} ({base.fmt_pct(ex.get('balanced_accuracy')) if ex else '—'}) | "
            f"{base.fmt_pct(drv['accuracy'])} ({base.fmt_pct(drv['balanced_accuracy'])}) | "
            f"{base.fmt_pct(drv['majority_baseline_accuracy'])} | "
            f"{'YES' if cv['accuracy'] >= 0.80 else 'NO'} |")
    add("")
    add("## Domain breakdown")
    add("")
    add("| Family | Domain | N epochs | Participants | Acc | Balanced acc | Macro F1 | ROC-AUC | Majority |")
    add("|---|---|---:|---:|---:|---:|---:|---:|---:|")
    def fp(x: Any) -> str:
        return base.fmt_pct(x) if x is not None else "—"
    for family, r in results.items():
        cv = r["emotion_cv"]
        pred_path = Path(args.out_dir) / r.get("family", family) / "pooled_cv_predictions.csv"
        if pred_path.exists():
            pdf = pd.read_csv(pred_path)
            for key, dom in (("local_heldout", "local"), ("external_heldout", "external")):
                m = cv.get(key)
                if m and m.get("roc_auc") is None:
                    sub = pdf[pdf["domain"] == dom]
                    if len(sub) and sub["label"].nunique() == 2:
                        m["roc_auc"] = float(roc_auc_score((sub["label"] == 1).astype(int), sub["p_positive"]))
        for label, key in (("pooled", None), ("local held-out", "local_heldout"), ("external held-out", "external_heldout")):
            m = cv if key is None else cv.get(key)
            if not m:
                continue
            if key is None:
                n_part = combined_counts["n_sessions"]
            elif key == "local_heldout":
                n_part = local_counts.get("n_sessions", 0)
            else:
                n_part = external_counts.get("n_sessions", 0)
            add(f"| {family} | {label} | {m.get('n', 0)} | {n_part} | "
                f"{fp(m.get('accuracy'))} | {fp(m.get('balanced_accuracy'))} | "
                f"{fp(m.get('macro_f1'))} | {fp(m.get('roc_auc'))} | "
                f"{fp(m.get('majority_baseline_accuracy'))} |")
    add("")
    add("## Interpretation")
    add("")
    best = max((r["emotion_cv"]["accuracy"] for r in results.values()), default=float("nan"))
    metric_scope = "local-only emotion" if local_only else "pooled emotion"
    add(f"- Best {metric_scope} accuracy in this run: **{base.fmt_pct(best)}**; 80% target "
        f"{'was reached' if best >= 0.8 else 'was NOT reached'}.")
    if getattr(args, "local_only", False):
        add("- Local epochs use the strict 100 µV rule; no external data is used in this run.")
    else:
        add("- Local epochs are unchanged at 100 µV; external epochs use relaxed cleaning because "
            "classic Muse recordings are noisier. Strict/relaxed sensitivity should be checked before claims.")
    add("- Model/variant selection used emotion CV only; driving was not used for selection.")
    add("- **Selection-bias caveat:** the variant/model shown for each family was selected as the "
        "best candidate on the same emotion CV used for the accuracy estimate, so this table is a "
        "selected-on-CV (optimistic) estimate rather than a fully nested estimate.")
    add("- No participant names or questionnaire PII are stored in this report.")
    add("")
    add("## Artifacts")
    add("")
    try:
        out_rel = Path(args.out_dir).resolve().relative_to(ROOT).as_posix()
    except ValueError:
        out_rel = Path(args.out_dir).as_posix()
    add(f"- `{out_rel}/`")
    add("")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(description="Pooled 4-channel emotion/anxiety classifier")
    parser.add_argument("--families", nargs="+", default=["qeeg4", "mfcc4", "wavelet4"],
                        choices=["qeeg4", "mfcc4", "wavelet4", "fusion4"])
    parser.add_argument("--trim", type=float, default=base.PRIMARY_TRIM_S)
    parser.add_argument("--cap", type=float, default=60.0)
    parser.add_argument("--external-ptp-uv", type=float, default=300.0)
    parser.add_argument("--out-dir", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--report", type=Path, default=DEFAULT_REPORT)
    parser.add_argument("--local-only", action="store_true",
                        help="Use local 4-channel emotion epochs only (no external participants).")
    parser.add_argument("--seed", type=int, default=base.SEED)
    args = parser.parse_args()
    base.SEED = int(args.seed)
    np.random.seed(base.SEED)
    args.out_dir = (args.out_dir if args.out_dir.is_absolute() else (ROOT / args.out_dir)).resolve()
    args.report = (args.report if args.report.is_absolute() else (ROOT / args.report)).resolve()
    args.out_dir.mkdir(parents=True, exist_ok=True)
    t_start = time.time()

    audit = base.audit_sessions()
    local_sessions = audit.loc[audit["included"], "session"].tolist()
    ext_ids = ext.external_emotion_ids()
    print(f"Local sessions: {len(local_sessions)}; external emotion-complete IDs: {len(ext_ids)}; "
          f"local_only={args.local_only}", flush=True)
    local_emo = build_local_emotion_4(local_sessions, trim_s=args.trim)
    if args.local_only:
        external_emo = EmotionData4(
            epochs=np.zeros((0, 4, int(base.WINDOW_S * base.FS)), dtype=np.float32),
            meta=pd.DataFrame(columns=local_emo.meta.columns),
            coverage=pd.DataFrame(columns=local_emo.coverage.columns),
        )
        combined = combine_4([local_emo])
    else:
        external_emo = build_external_emotion_4(
            ext_ids, trim_s=args.trim, cap_s=args.cap, artifact_ptp_uv=args.external_ptp_uv
        )
        combined = combine_4([local_emo, external_emo])
    local_drv = build_local_driving_4(local_sessions, trim_s=args.trim)
    local_emo.coverage.to_csv(args.out_dir / "local_emotion_coverage.csv", index=False)
    external_emo.coverage.to_csv(args.out_dir / "external_emotion_coverage.csv", index=False)
    combined.coverage.to_csv(args.out_dir / "combined_emotion_coverage.csv", index=False)

    local_counts = {
        "n_epochs": int(len(local_emo.epochs)),
        "n_sessions": int(local_emo.meta["session"].nunique()),
        "positive": int((local_emo.meta["label"] == 1).sum()),
        "negative": int((local_emo.meta["label"] == -1).sum()),
    }
    external_counts = {
        "n_epochs": int(len(external_emo.epochs)),
        "n_sessions": int(external_emo.meta["session"].nunique()),
        "positive": int((external_emo.meta["label"] == 1).sum()),
        "negative": int((external_emo.meta["label"] == -1).sum()),
    }
    combined_counts = {
        "n_epochs": int(len(combined.epochs)),
        "n_sessions": int(combined.meta["session"].nunique()),
        "positive": int((combined.meta["label"] == 1).sum()),
        "negative": int((combined.meta["label"] == -1).sum()),
    }
    print("Local emotion:", local_counts, flush=True)
    print("External emotion:", external_counts, flush=True)
    print("Combined emotion:", combined_counts, flush=True)
    if len(combined.epochs) == 0:
        raise RuntimeError("No emotion epochs available.")

    y = combined.meta["label"].to_numpy(dtype=int)
    groups = combined.meta["participant"].to_numpy()
    domain = combined.meta["domain"].to_numpy()
    candidates = base.build_candidates()
    results: Dict[str, Any] = {}
    for family in args.families:
        variants, variant_names, extract, name_fn = family_spec(family)
        out_dir = args.out_dir / family
        out_dir.mkdir(parents=True, exist_ok=True)
        print(f"[{family}] extracting features for {len(combined.epochs)} pooled epochs...", flush=True)
        features: Dict[str, np.ndarray] = {}
        for cfg in variants:
            t0 = time.time()
            cfg_name = getattr(cfg, "name", cfg)
            X = extract(combined.epochs, cfg)
            if X.shape[1] != len(name_fn(cfg)):
                raise RuntimeError(f"{cfg_name}: feature dim mismatch {X.shape[1]} vs {len(name_fn(cfg))}")
            features[cfg_name] = np.asarray(X, dtype=float)
            print(f"  {cfg_name}: {X.shape} ({time.time() - t0:.1f}s)", flush=True)
        print(f"[{family}] pooled participant-grouped LOSO CV...", flush=True)
        t0 = time.time()
        cv_table = candidate_cv(features, variant_names, y, groups, candidates)
        cv_table.to_csv(out_dir / "candidate_cv_results.csv", index=False)
        best = cv_table.iloc[0]
        selected_variant = str(best["feature_variant"])
        selected_model = str(best["model"])
        selected_cfg = next(v for v in variants if getattr(v, "name", v) == selected_variant)
        factory = dict(candidates)[selected_model]
        cv_metrics, cv_ci, pred_df = evaluate_predictions(
            features[selected_variant], y, groups, domain, factory
        )
        pred_df.to_csv(out_dir / "pooled_cv_predictions.csv", index=False)
        per_part = base.per_session_metrics(y, pred_df["pred_label"].to_numpy(), groups)
        dom_map = pred_df.groupby("participant")["domain"].first()
        per_part.insert(1, "domain", per_part["session"].map(dom_map))
        per_part.to_csv(out_dir / "per_participant_metrics.csv", index=False)
        # Refit on all pooled emotion data and evaluate the frozen local driving test.
        print(f"[{family}] selected {selected_variant} + {selected_model}; evaluating frozen driving test...", flush=True)
        final_model = factory(True)
        final_model.fit(features[selected_variant], y)
        X_drv = extract(local_drv.epochs, selected_cfg)
        y_drv = local_drv.meta["label"].to_numpy(dtype=int)
        g_drv = local_drv.meta["session"].to_numpy()
        drv_pred = final_model.predict(X_drv)
        drv_prob = base.positive_probability(final_model, X_drv)
        drv_metrics = base.compute_metrics(y_drv, drv_pred, drv_prob)
        drv_metrics["accuracy_ci95"] = list(base.bootstrap_ci(y_drv, drv_pred, g_drv, "accuracy"))
        drv_metrics["balanced_accuracy_ci95"] = list(base.bootstrap_ci(y_drv, drv_pred, g_drv, "balanced_accuracy"))
        drv_per = base.per_session_metrics(y_drv, drv_pred, g_drv)
        drv_per.to_csv(out_dir / "driving_per_session_metrics.csv", index=False)
        drv_metrics["per_session"] = drv_per.to_dict(orient="records")
        drv_df = local_drv.meta.copy()
        drv_df["p_positive"] = drv_prob
        drv_df["score"] = base.score_to_valence(drv_prob)
        drv_df["pred_label"] = drv_pred
        drv_df["pred_condition"] = np.where(drv_pred == 1, "CALM/positive", "STRESS/anxiety")
        drv_df.to_csv(out_dir / "driving_predictions.csv", index=False)
        charts = base.plot_score_timelines(drv_df, out_dir, title_prefix=f"Emotion4 {family.upper()}")
        res = {
            "family": family,
            "selected_variant": selected_variant,
            "selected_model": selected_model,
            "emotion_cv": cv_metrics,
            "emotion_cv_ci95": cv_ci,
            "driving_test": drv_metrics,
            "driving_target_80_reached": bool(drv_metrics["accuracy"] >= 0.80),
            "emotion_target_80_reached": bool(cv_metrics["accuracy"] >= 0.80),
            "protocol": {
                "channels": list(CHANNELS),
                "trim_s": args.trim,
                "cap_s": args.cap,
                "external_ptp_uv": args.external_ptp_uv,
                "local_ptp_uv": 100.0,
                "local_only": bool(args.local_only),
                "local": local_counts,
                "external": external_counts,
                "combined": combined_counts,
            },
            "line_chart_paths": charts,
        }
        results[family] = res
        print(f"  pooled emotion acc={cv_metrics['accuracy']:.4f} bal={cv_metrics['balanced_accuracy']:.4f}; "
              f"local held-out={cv_metrics.get('local_heldout', {}).get('accuracy', float('nan')):.4f}; "
              f"external held-out={cv_metrics.get('external_heldout', {}).get('accuracy', float('nan')):.4f}; "
              f"driving acc={drv_metrics['accuracy']:.4f} bal={drv_metrics['balanced_accuracy']:.4f} "
              f"({time.time() - t0:.0f}s)", flush=True)

    metrics_path = args.out_dir / "metrics.json"
    if metrics_path.exists() and set(args.families) != {"qeeg4", "mfcc4", "wavelet4"}:
        try:
            previous = json.loads(metrics_path.read_text(encoding="utf-8"))
            prev_families = previous.get("families", {})
            if previous.get("protocol", {}).get("combined") == combined_counts:
                merged = dict(prev_families)
                merged.update(results)
                results = {f: merged[f] for f in ("qeeg4", "mfcc4", "wavelet4", "fusion4") if f in merged}
        except Exception:
            pass
    metrics_payload = {
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "target_accuracy": TARGET_ACCURACY,
        "protocol": {
            "label_mapping": {"HAPPY": 1, "CALM": 1, "FEAR": -1, "SAD": -1},
            "channels": list(CHANNELS),
            "trim_s": args.trim,
            "external_cap_s": args.cap,
            "external_ptp_uv": args.external_ptp_uv,
            "local_ptp_uv": 100.0,
            "local_only": bool(args.local_only),
            "local": local_counts,
            "external": external_counts,
            "combined": combined_counts,
        },
        "families": results,
        "runtime_s": round(time.time() - t_start, 1),
    }
    (args.out_dir / "metrics.json").write_text(json.dumps(metrics_payload, indent=2, default=str), encoding="utf-8")
    write_report(args.report, args, results, local_counts, external_counts, combined_counts)
    print(f"Wrote {args.report}")
    print(f"DONE {args.out_dir} ({time.time() - t_start:.0f}s)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
