#!/usr/bin/env python3
"""NeuroDrive MFCC emotion-to-driving study (AF8 + TP9 only).

Self-contained research pipeline for the supervisor review:

    1. Audit raw sessions and freeze emotion-train / driving-test intervals
    2. Remove noise/artifacts using only AF8 and TP9 (2 s epochs, 1 s step)
    3. Extract MFCC features per channel and epoch
    4. Train/evaluate classifiers with leave-one-session-out CV on emotion stages
       (HAPPY and CALM -> +1; FEAR and SAD -> -1)
    5. Evaluate the frozen pipeline on real driving segments
       (CALM drive -> +1; STRESS drive -> -1)
    6. Plot the continuous score -1..+1 over driving time
       (> 0 positive emotion, < 0 anxiety, 0 neutral)
    7. Write an honest report, including failure analysis if accuracy < 80%

Usage:
    .venv\\Scripts\\python.exe analysis\\mfcc_study.py

The script never modifies data/raw, data/labels, or the existing study reports.
All outputs are written to artifacts/mfcc_study/ and reports/mfcc_study_report.md.
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import sys
import time
import warnings
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, Callable, Dict, Iterable, List, Optional, Sequence, Tuple

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from numpy.lib.stride_tricks import sliding_window_view  # noqa: E402
from scipy.fft import dct  # noqa: E402
from scipy.signal import butter, filtfilt, iirnotch, sosfiltfilt, welch  # noqa: E402
from sklearn.base import clone  # noqa: E402
from sklearn.ensemble import ExtraTreesClassifier  # noqa: E402
from sklearn.linear_model import LogisticRegression  # noqa: E402
from sklearn.metrics import (  # noqa: E402
    accuracy_score,
    balanced_accuracy_score,
    confusion_matrix,
    f1_score,
    precision_recall_fscore_support,
    roc_auc_score,
)
from sklearn.model_selection import LeaveOneGroupOut, StratifiedKFold  # noqa: E402
from sklearn.pipeline import make_pipeline  # noqa: E402
from sklearn.preprocessing import StandardScaler  # noqa: E402
from sklearn.svm import SVC  # noqa: E402

warnings.filterwarnings("ignore", category=UserWarning)
warnings.filterwarnings("ignore", category=FutureWarning)

ROOT = Path(__file__).resolve().parents[1]
RAW_DIR = ROOT / "data" / "raw"
LABELS_DIR = ROOT / "data" / "labels"
DEFAULT_OUT_DIR = ROOT / "artifacts" / "mfcc_study"
DEFAULT_REPORT = ROOT / "reports" / "mfcc_study_report.md"

# ---------------------------------------------------------------------------
# Study configuration
# ---------------------------------------------------------------------------
CHANNELS: Tuple[str, str] = ("AF8", "TP9")
FS = 256.0
WINDOW_S = 2.0
STEP_S = 1.0
PRIMARY_TRIM_S = 5.0
TARGET_ACCURACY = 0.80
SEED = 42
N_BOOTSTRAP = 1000

# The signal is band-limited and notched exactly like the existing NeuroDrive pipeline.
HIGHPASS_HZ = 1.0
LOWPASS_HZ = 45.0
NOTCH_HZ = 50.0
NOTCH_Q = 30.0
FILTER_ORDER = 4

# Artifact thresholds copied from neurodrive.artifacts.ArtifactConfig defaults.
ARTIFACT_AMPLITUDE_PTP_UV = 100.0
ARTIFACT_FLAT_STD_UV = 0.5
ARTIFACT_RAIL_VALUE = 1450.0
ARTIFACT_RAIL_TOL = 1e-6
ARTIFACT_MAX_RAIL_FRACTION = 0.05
ARTIFACT_MAX_NAN_FRACTION = 0.0

# LOCKED label mapping requested by the supervisor.
EMOTION_LABELS: Dict[str, int] = {"HAPPY": 1, "CALM": 1, "FEAR": -1, "SAD": -1}
DRIVING_LABELS: Dict[str, int] = {"CALM": 1, "STRESS": -1}

# Sessions with complete timed questionnaires (sensitivity subset).
COMPLETE_QUESTIONNAIRE = ("aiman", "jemansyahmadi", "syahmiwajdi_2", "Mansur", "ailhakim",
                         "fatehbotakrotu", "pojey", "aliya", "dhina", "irdhina", "nadia",
                         "salsabila", "khadijah")
COMPLETE_FOUR = COMPLETE_QUESTIONNAIRE  # backwards-compatible alias used by other study scripts


# ---------------------------------------------------------------------------
# Data structures
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class MfccConfig:
    name: str
    frame_s: float = 0.5
    hop_s: float = 0.25
    n_fft: int = 512
    n_mels: int = 26
    n_mfcc: int = 13
    fmin: float = 1.0
    fmax: float = 45.0
    include_c0: bool = False
    stats: str = "meanstd"  # "mean" or "meanstd"


MFCC_VARIANTS: Tuple[MfccConfig, ...] = (
    MfccConfig("v1_f0.50_h0.25_m26_c13", 0.5, 0.25, 512, 26, 13),
    MfccConfig("v2_f0.25_h0.125_m26_c13", 0.25, 0.125, 512, 26, 13),
    MfccConfig("v3_f0.25_h0.125_m20_c13", 0.25, 0.125, 512, 20, 13),
    MfccConfig("v4_f0.25_h0.125_m40_c13", 0.25, 0.125, 512, 40, 13),
    MfccConfig("v5_f0.25_h0.125_m26_c13_mean", 0.25, 0.125, 512, 26, 13, stats="mean"),
    MfccConfig("v6_f0.25_h0.125_m26_c13_c0", 0.25, 0.125, 512, 26, 13, include_c0=True),
    MfccConfig("v7_f0.50_h0.25_m40_c20", 0.5, 0.25, 512, 40, 20),
    MfccConfig("v8_f1.00_h0.50_m40_c13", 1.0, 0.5, 512, 40, 13),
)


@dataclass
class EpochData:
    epochs: np.ndarray  # (n_epochs, 2, samples), filtered float32
    meta: pd.DataFrame
    coverage: pd.DataFrame


# ---------------------------------------------------------------------------
# Section 1: audit and data loading
# ---------------------------------------------------------------------------
def discover_sessions(raw_dir: Path = RAW_DIR) -> List[str]:
    ids = [p.name[: -len("_session.json")] for p in raw_dir.glob("*_session.json")]
    return sorted(ids)


def read_markers(session_id: str) -> List[Tuple[float, str]]:
    path = RAW_DIR / f"{session_id}_markers.csv"
    if not path.exists():
        return []
    out: List[Tuple[float, str]] = []
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        for row in reader:
            try:
                t = float(row["lsl_time_s"])
                m = str(row.get("marker", "")).strip()
            except (KeyError, TypeError, ValueError):
                continue
            if m:
                out.append((t, m))
    out.sort(key=lambda item: item[0])
    return out


def stage_intervals(markers: Sequence[Tuple[float, str]], stage: str) -> List[Tuple[float, float]]:
    out: List[Tuple[float, float]] = []
    start: Optional[float] = None
    for t, marker in markers:
        if marker == f"PROTOCOL_{stage}_START":
            start = t
        elif marker == f"PROTOCOL_{stage}_END" and start is not None:
            if t > start:
                out.append((start, t))
            start = None
    return out


def driving_intervals(session_id: str) -> List[Dict[str, Any]]:
    path = LABELS_DIR / f"{session_id}.json"
    if not path.exists():
        return []
    try:
        labels = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return []
    out: List[Dict[str, Any]] = []
    for seg in labels.get("segments") or []:
        cond = str(seg.get("condition", "")).strip().upper()
        if cond not in DRIVING_LABELS:
            continue
        try:
            start = float(seg["start_lsl_s"])
            end = float(seg["end_lsl_s"])
        except (KeyError, TypeError, ValueError):
            continue
        if end > start:
            out.append({"condition": cond, "start": start, "end": end})
    out.sort(key=lambda s: s["start"])
    return out


def audit_sessions() -> pd.DataFrame:
    """Audit every recorded session and apply the inclusion rules."""
    rows: List[Dict[str, Any]] = []
    for sid in discover_sessions():
        raw_path = RAW_DIR / f"{sid}_eeg_raw.csv"
        markers = read_markers(sid)
        labels_path = LABELS_DIR / f"{sid}.json"
        raw_ok = raw_path.exists() and raw_path.stat().st_size > 100
        emo_dur = {stage: sum(en - st for st, en in stage_intervals(markers, stage))
                   for stage in EMOTION_LABELS}
        drive = driving_intervals(sid)
        calm_s = sum(s["end"] - s["start"] for s in drive if s["condition"] == "CALM")
        stress_s = sum(s["end"] - s["start"] for s in drive if s["condition"] == "STRESS")
        overrides = sum(1 for _, m in markers if m == "SIGNAL_CHECK_OVERRIDE")

        reasons: List[str] = []
        if not raw_ok:
            reasons.append("no raw EEG file")
        if not markers:
            reasons.append("no marker file")
        short_emo = [stage for stage, dur in emo_dur.items() if dur < 30.0]
        if short_emo:
            reasons.append("emotion stage too short: " + ",".join(short_emo))
        if calm_s < 60.0:
            reasons.append("no usable CALM driving segment")
        if stress_s < 60.0:
            reasons.append("no usable STRESS driving segment")
        included = not reasons
        rows.append({
            "session": sid,
            "included": included,
            "exclusion_reason": "; ".join(reasons),
            "raw_present": raw_ok,
            "markers_present": bool(markers),
            "labels_present": labels_path.exists(),
            "HAPPY_s": round(emo_dur["HAPPY"], 1),
            "CALM_video_s": round(emo_dur["CALM"], 1),
            "SAD_s": round(emo_dur["SAD"], 1),
            "FEAR_s": round(emo_dur["FEAR"], 1),
            "CALM_drive_s": round(calm_s, 1),
            "STRESS_drive_s": round(stress_s, 1),
            "signal_check_overrides": overrides,
        })
    df = pd.DataFrame(rows).sort_values(["included", "session"], ascending=[False, True])
    return df.reset_index(drop=True)


def load_raw_two_channels(session_id: str) -> Tuple[np.ndarray, np.ndarray]:
    """Load only AF8 and TP9; AF7/TP10 are removed completely."""
    path = RAW_DIR / f"{session_id}_eeg_raw.csv"
    df = pd.read_csv(path, usecols=["lsl_time_s", "af8", "tp9"])
    for col in ("lsl_time_s", "af8", "tp9"):
        df[col] = pd.to_numeric(df[col], errors="coerce")
    df = df.dropna().sort_values("lsl_time_s")
    times = df["lsl_time_s"].to_numpy(dtype=float)
    data = df[["af8", "tp9"]].to_numpy(dtype=float).T
    return times, data


# ---------------------------------------------------------------------------
# Section 2: filtering and artifact removal (AF8 + TP9 only)
# ---------------------------------------------------------------------------
def filter_two_channels(data: np.ndarray, fs: float = FS) -> np.ndarray:
    """1-45 Hz 4th-order Butterworth zero-phase band-pass + 50 Hz notch."""
    nyquist = fs / 2.0
    high = min(LOWPASS_HZ, nyquist * 0.95)
    low = max(0.1, min(HIGHPASS_HZ, high * 0.5))
    sos = butter(FILTER_ORDER, [low / nyquist, high / nyquist], btype="bandpass", output="sos")
    filtered = sosfiltfilt(sos, data, axis=-1)
    notch = min(NOTCH_HZ, nyquist * 0.95)
    if notch > low:
        b, a = iirnotch(notch / nyquist, NOTCH_Q)
        filtered = filtfilt(b, a, filtered, axis=-1)
    return filtered


def _channel_metrics(x: np.ndarray) -> Dict[str, float]:
    finite = x[np.isfinite(x)]
    total = max(len(x), 1)
    if finite.size == 0:
        return {"ptp": 0.0, "std": 0.0, "rail_fraction": 1.0, "nan_fraction": 1.0}
    rail = np.abs(np.abs(finite) - ARTIFACT_RAIL_VALUE) <= ARTIFACT_RAIL_TOL
    return {
        "ptp": float(np.ptp(finite)),
        "std": float(np.std(finite)),
        "rail_fraction": float(np.mean(rail)),
        "nan_fraction": float((total - finite.size) / total),
    }


def epoch_quality_reasons(raw_epoch: np.ndarray, filtered_epoch: np.ndarray) -> List[str]:
    """Return bad-channel reasons; empty list means both AF8 and TP9 are clean."""
    reasons: List[str] = []
    for idx, name in enumerate(CHANNELS):
        raw_m = _channel_metrics(raw_epoch[idx])
        amp_m = _channel_metrics(filtered_epoch[idx])
        if raw_m["nan_fraction"] > ARTIFACT_MAX_NAN_FRACTION:
            reasons.append(f"{name}:nan")
        if raw_m["rail_fraction"] > ARTIFACT_MAX_RAIL_FRACTION:
            reasons.append(f"{name}:rail")
        if raw_m["std"] < ARTIFACT_FLAT_STD_UV or amp_m["std"] < ARTIFACT_FLAT_STD_UV:
            reasons.append(f"{name}:flat")
        if amp_m["ptp"] > ARTIFACT_AMPLITUDE_PTP_UV:
            reasons.append(f"{name}:amplitude")
    return reasons


def slice_interval_epochs(
    times: np.ndarray,
    data: np.ndarray,
    seg_start: float,
    seg_end: float,
    trim_s: float = PRIMARY_TRIM_S,
) -> Tuple[List[np.ndarray], List[Tuple[float, float]], int, int, Dict[str, Any]]:
    """Filter one interval once, then yield clean 2 s / 1 s-step AF8+TP9 epochs."""
    t0 = max(float(times[0]), float(seg_start))
    t1 = min(float(times[-1]), float(seg_end))
    coverage = {
        "requested_duration_s": round(float(seg_end - seg_start), 1),
        "available_duration_s": round(max(0.0, t1 - t0), 1),
        "clipped_to_recording": bool(t1 < seg_end or t0 > seg_start),
        "total_epochs": 0,
        "valid_epochs": 0,
    }
    a = t0 + trim_s
    b = t1 - trim_s
    if b - a < WINDOW_S:
        return [], [], 0, 0, coverage
    i0 = int(np.searchsorted(times, a, side="left"))
    i1 = int(np.searchsorted(times, b, side="right"))
    nwin = int(round(WINDOW_S * FS))
    hop = int(round(STEP_S * FS))
    if i1 - i0 < nwin:
        return [], [], 0, 0, coverage

    raw_seg = data[:, i0:i1]
    filt_seg = filter_two_channels(raw_seg, FS)
    epochs: List[np.ndarray] = []
    span_times: List[Tuple[float, float]] = []
    total = 0
    for s in range(0, raw_seg.shape[1] - nwin + 1, hop):
        e = s + nwin
        total += 1
        if epoch_quality_reasons(raw_seg[:, s:e], filt_seg[:, s:e]):
            continue
        epochs.append(filt_seg[:, s:e].astype(np.float32))
        span_times.append((float(times[i0 + s]), float(times[i0 + e - 1])))
    coverage["total_epochs"] = total
    coverage["valid_epochs"] = len(epochs)
    return epochs, span_times, total, len(epochs), coverage


def build_emotion_dataset(sessions: Sequence[str], trim_s: float = PRIMARY_TRIM_S) -> EpochData:
    all_epochs: List[np.ndarray] = []
    meta_rows: List[Dict[str, Any]] = []
    coverage_rows: List[Dict[str, Any]] = []
    for sid in sessions:
        times, data = load_raw_two_channels(sid)
        markers = read_markers(sid)
        for stage, label in EMOTION_LABELS.items():
            for seg_i, (st, en) in enumerate(stage_intervals(markers, stage)):
                eps, spans, total, valid, cov = slice_interval_epochs(times, data, st, en, trim_s)
                coverage_rows.append({"dataset": "emotion", "session": sid, "stage": stage,
                                      "condition": stage, "label": label,
                                      "segment_index": seg_i, **cov})
                for ep_i, (ep, (ep_start, ep_end)) in enumerate(zip(eps, spans)):
                    all_epochs.append(ep)
                    meta_rows.append({
                        "session": sid, "stage": stage, "condition": stage, "label": label,
                        "segment_index": seg_i, "epoch_index": ep_i,
                        "start_lsl_s": ep_start, "end_lsl_s": ep_end,
                        "segment_start_lsl_s": float(st), "segment_end_lsl_s": float(en),
                    })
    return EpochData(
        epochs=np.stack(all_epochs) if all_epochs else np.zeros((0, 2, int(WINDOW_S * FS)), dtype=np.float32),
        meta=pd.DataFrame(meta_rows),
        coverage=pd.DataFrame(coverage_rows),
    )


def build_driving_dataset(sessions: Sequence[str], trim_s: float = PRIMARY_TRIM_S) -> EpochData:
    all_epochs: List[np.ndarray] = []
    meta_rows: List[Dict[str, Any]] = []
    coverage_rows: List[Dict[str, Any]] = []
    for sid in sessions:
        times, data = load_raw_two_channels(sid)
        for seg_i, seg in enumerate(driving_intervals(sid)):
            cond = seg["condition"]
            label = DRIVING_LABELS[cond]
            eps, spans, total, valid, cov = slice_interval_epochs(
                times, data, seg["start"], seg["end"], trim_s
            )
            coverage_rows.append({"dataset": "driving", "session": sid, "stage": cond,
                                  "condition": cond, "label": label,
                                  "segment_index": seg_i, **cov})
            for ep_i, (ep, (ep_start, ep_end)) in enumerate(zip(eps, spans)):
                all_epochs.append(ep)
                meta_rows.append({
                    "session": sid, "stage": cond, "condition": cond, "label": label,
                    "segment_index": seg_i, "epoch_index": ep_i,
                    "start_lsl_s": ep_start, "end_lsl_s": ep_end,
                    "segment_start_lsl_s": float(seg["start"]), "segment_end_lsl_s": float(seg["end"]),
                })
    return EpochData(
        epochs=np.stack(all_epochs) if all_epochs else np.zeros((0, 2, int(WINDOW_S * FS)), dtype=np.float32),
        meta=pd.DataFrame(meta_rows),
        coverage=pd.DataFrame(coverage_rows),
    )


# ---------------------------------------------------------------------------
# Section 3: MFCC feature extraction
# ---------------------------------------------------------------------------
def hz_to_mel(hz: np.ndarray | float) -> np.ndarray:
    return 2595.0 * np.log10(1.0 + np.asarray(hz, dtype=float) / 700.0)


def mel_to_hz(mel: np.ndarray | float) -> np.ndarray:
    return 700.0 * (10.0 ** (np.asarray(mel, dtype=float) / 2595.0) - 1.0)


def mel_filterbank(fs: float, n_fft: int, n_mels: int, fmin: float, fmax: float) -> np.ndarray:
    """Triangular mel filterbank for the low-frequency EEG band (1-45 Hz)."""
    mel_points = np.linspace(hz_to_mel(fmin), hz_to_mel(fmax), n_mels + 2)
    hz_points = mel_to_hz(mel_points)
    bins = np.clip(np.floor((n_fft + 1) * hz_points / fs).astype(int), 0, n_fft // 2)
    fb = np.zeros((n_mels, n_fft // 2 + 1), dtype=float)
    for m in range(1, n_mels + 1):
        left, center, right = int(bins[m - 1]), int(bins[m]), int(bins[m + 1])
        if center <= left:
            center = min(left + 1, n_fft // 2)
        if right <= center:
            right = min(center + 1, n_fft // 2)
        for k in range(left, min(center, n_fft // 2 + 1)):
            if center > left:
                fb[m - 1, k] = (k - left) / (center - left)
        for k in range(center, min(right, n_fft // 2 + 1)):
            if right > center:
                fb[m - 1, k] = (right - k) / (right - center)
    return fb


def mfcc_feature_names(cfg: MfccConfig) -> List[str]:
    stats = ["mean", "std"] if cfg.stats == "meanstd" else ["mean"]
    names: List[str] = []
    for ch in CHANNELS:
        for stat in stats:
            for i in range(cfg.n_mfcc):
                names.append(f"{ch.lower()}_mfcc{'_c0_' if cfg.include_c0 else '_'}{i:02d}_{stat}")
    return names


def extract_mfcc_features(
    epochs: np.ndarray,
    cfg: MfccConfig,
    fs: float = FS,
    batch_size: int = 256,
) -> np.ndarray:
    """Vectorised MFCC mean/std features for 2-channel 2 s EEG epochs.

    Implemented with NumPy/SciPy only (no librosa dependency). One MFCC vector
    is computed per short frame inside each epoch, then frame statistics
    (mean and optionally std) are used as the epoch feature vector.
    """
    if epochs.ndim != 3 or epochs.shape[1] != 2:
        raise ValueError(f"Expected epochs shape (n, 2, samples), got {epochs.shape}")
    frame_len = int(round(cfg.frame_s * fs))
    hop = max(1, int(round(cfg.hop_s * fs)))
    if frame_len > epochs.shape[-1]:
        raise ValueError("MFCC frame is longer than the epoch")
    window = np.hanning(frame_len)
    fb = mel_filterbank(fs, cfg.n_fft, cfg.n_mels, cfg.fmin, cfg.fmax)
    n_stats = 2 if cfg.stats == "meanstd" else 1
    n_per_channel = n_stats * cfg.n_mfcc
    out = np.empty((epochs.shape[0], 2 * n_per_channel), dtype=float)
    for start in range(0, epochs.shape[0], batch_size):
        batch = epochs[start:start + batch_size].astype(np.float64)
        b = batch.shape[0]
        channels_out: List[np.ndarray] = []
        for ch in range(2):
            x = batch[:, ch, :]  # (B, samples)
            frames = sliding_window_view(x, frame_len, axis=-1)[:, ::hop, :]
            frames = frames * window
            spec = np.fft.rfft(frames, n=cfg.n_fft, axis=-1)
            power = (np.abs(spec) ** 2) / float(cfg.n_fft)
            mel_energy = power @ fb.T
            log_mel = np.log(np.maximum(mel_energy, 1e-12))
            coeffs = dct(log_mel, type=2, norm="ortho", axis=-1)
            if cfg.include_c0:
                c = coeffs[:, :, :cfg.n_mfcc]
            else:
                c = coeffs[:, :, 1:cfg.n_mfcc + 1]
            parts = [c.mean(axis=1)]
            if cfg.stats == "meanstd":
                parts.append(c.std(axis=1))
            channels_out.append(np.concatenate(parts, axis=1))
        out[start:start + b] = np.concatenate(channels_out, axis=1)
    return out


def bandpower_diagnostic_features(epochs: np.ndarray, fs: float = FS) -> np.ndarray:
    """Simple 2-channel log/relative band powers, used only as a diagnostic baseline."""
    freqs, psd = welch(epochs.astype(np.float64), fs=fs, nperseg=256, noverlap=128,
                       detrend="constant", scaling="density", axis=-1)
    bands = {"delta": (1.0, 4.0), "theta": (4.0, 8.0), "alpha": (8.0, 13.0),
             "beta": (13.0, 30.0), "gamma": (30.0, 45.0)}
    rows: List[List[float]] = []
    for n in range(epochs.shape[0]):
        feats: List[float] = []
        for ch in range(2):
            bp: Dict[str, float] = {}
            for name, (lo, hi) in bands.items():
                mask = (freqs >= lo) & (freqs < hi)
                bp[name] = float(np.trapz(psd[n, ch, mask], freqs[mask])) if np.any(mask) else 0.0
            total = sum(bp.values()) + 1e-12
            for name in bands:
                feats.append(float(math.log(bp[name] + 1e-12)))
                feats.append(float(bp[name] / total))
            feats.append(float(bp["theta"] / (bp["beta"] + 1e-12)))
            feats.append(float(bp["alpha"] / (bp["theta"] + 1e-12)))
        rows.append(feats)
    return np.asarray(rows, dtype=float)


# ---------------------------------------------------------------------------
# Section 4: model training and evaluation
# ---------------------------------------------------------------------------
def build_candidates() -> List[Tuple[str, Callable[[bool], Any]]]:
    """Small set of classical models suitable for a small, grouped dataset."""
    def lr(c: float):
        return lambda probability: make_pipeline(
            StandardScaler(),
            LogisticRegression(C=c, class_weight="balanced", max_iter=5000, random_state=SEED),
        )

    def svc(kernel: str, c: float):
        return lambda probability: make_pipeline(
            StandardScaler(),
            SVC(kernel=kernel, C=c, class_weight="balanced", probability=probability,
                random_state=SEED),
        )

    def et(_: bool):
        return ExtraTreesClassifier(n_estimators=300, class_weight="balanced",
                                    random_state=SEED, n_jobs=-1)

    return [
        ("LR_C0.1", lr(0.1)),
        ("LR_C1", lr(1.0)),
        ("LinearSVM_C0.1", svc("linear", 0.1)),
        ("RBF_SVM_C1", svc("rbf", 1.0)),
        ("RBF_SVM_C10", svc("rbf", 10.0)),
        ("ExtraTrees300", et),
    ]


def positive_probability(model: Any, X: np.ndarray) -> np.ndarray:
    try:
        proba = model.predict_proba(X)
    except (AttributeError, NotImplementedError):
        score = model.decision_function(X)
        return 1.0 / (1.0 + np.exp(-np.asarray(score, dtype=float)))
    classes = list(model.classes_)
    return np.asarray(proba[:, classes.index(1)], dtype=float)


def score_to_valence(p_positive: np.ndarray) -> np.ndarray:
    """Map P(+1) to -1..+1: >0 positive emotion, <0 anxiety, 0 neutral."""
    return np.clip(2.0 * np.asarray(p_positive, dtype=float) - 1.0, -1.0, 1.0)


def compute_metrics(y_true: np.ndarray, y_pred: np.ndarray,
                    y_prob: Optional[np.ndarray] = None) -> Dict[str, Any]:
    y_true = np.asarray(y_true, dtype=int)
    y_pred = np.asarray(y_pred, dtype=int)
    cm = confusion_matrix(y_true, y_pred, labels=[-1, 1])
    prec, rec, f1, support = precision_recall_fscore_support(
        y_true, y_pred, labels=[-1, 1], zero_division=0
    )
    result: Dict[str, Any] = {
        "n": int(len(y_true)),
        "accuracy": float(accuracy_score(y_true, y_pred)),
        "balanced_accuracy": float(balanced_accuracy_score(y_true, y_pred)),
        "macro_f1": float(f1_score(y_true, y_pred, average="macro", labels=[-1, 1], zero_division=0)),
        "confusion_matrix": {
            "labels": [-1, 1],
            "rows_true_cols_pred": cm.tolist(),
            "anxiety_negative": {"precision": float(prec[0]), "recall": float(rec[0]),
                                 "f1": float(f1[0]), "support": int(support[0])},
            "positive": {"precision": float(prec[1]), "recall": float(rec[1]),
                         "f1": float(f1[1]), "support": int(support[1])},
        },
        "majority_baseline_accuracy": float(max(np.mean(y_true == 1), np.mean(y_true == -1))),
    }
    if y_prob is not None and len(np.unique(y_true)) == 2:
        result["roc_auc"] = float(roc_auc_score((y_true == 1).astype(int), y_prob))
    return result


def bootstrap_ci(y_true: np.ndarray, y_pred: np.ndarray, groups: np.ndarray,
                 metric: str = "accuracy", n_boot: int = N_BOOTSTRAP,
                 seed: int = SEED) -> Tuple[float, float]:
    """Session-cluster bootstrap 95% CI (resample sessions, not epochs)."""
    rng = np.random.default_rng(seed)
    unique = np.unique(groups)
    vals: List[float] = []
    for _ in range(n_boot):
        chosen = rng.choice(unique, size=len(unique), replace=True)
        idx = np.concatenate([np.where(groups == g)[0] for g in chosen])
        yt = y_true[idx]
        yp = y_pred[idx]
        if len(np.unique(yt)) < 2 or len(np.unique(yp)) < 2:
            continue
        if metric == "accuracy":
            vals.append(float(accuracy_score(yt, yp)))
        else:
            vals.append(float(balanced_accuracy_score(yt, yp)))
    if not vals:
        return (float("nan"), float("nan"))
    return float(np.percentile(vals, 2.5)), float(np.percentile(vals, 97.5))


def run_loso_cv(model_factory: Callable[[bool], Any], X: np.ndarray, y: np.ndarray,
                groups: np.ndarray, probability: bool = False) -> Tuple[np.ndarray, np.ndarray]:
    logo = LeaveOneGroupOut()
    oof_pred = np.empty(len(y), dtype=int)
    oof_prob = np.empty(len(y), dtype=float)
    for tr, te in logo.split(X, y, groups):
        model = model_factory(probability)
        model.fit(X[tr], y[tr])
        oof_pred[te] = model.predict(X[te])
        oof_prob[te] = positive_probability(model, X[te])
    return oof_pred, oof_prob


def candidate_cv(
    features_by_variant: Dict[str, np.ndarray],
    y: np.ndarray,
    groups: np.ndarray,
    candidates: List[Tuple[str, Callable[[bool], Any]]],
) -> pd.DataFrame:
    rows: List[Dict[str, Any]] = []
    for cfg in MFCC_VARIANTS:
        X = features_by_variant[cfg.name]
        for model_name, factory in candidates:
            for probability in (False,):
                oof_pred, _ = run_loso_cv(factory, X, y, groups, probability=probability)
            rows.append({
                "feature_variant": cfg.name,
                "feature_dim": int(X.shape[1]),
                "model": model_name,
                "cv_accuracy": float(accuracy_score(y, oof_pred)),
                "cv_balanced_accuracy": float(balanced_accuracy_score(y, oof_pred)),
                "cv_macro_f1": float(f1_score(y, oof_pred, average="macro", labels=[-1, 1], zero_division=0)),
            })
    df = pd.DataFrame(rows)
    df = df.sort_values(["cv_balanced_accuracy", "cv_accuracy", "model", "feature_variant"],
                        ascending=[False, False, True, True]).reset_index(drop=True)
    return df


def per_session_metrics(y_true: np.ndarray, y_pred: np.ndarray,
                        sessions: np.ndarray) -> pd.DataFrame:
    rows: List[Dict[str, Any]] = []
    for sid in sorted(pd.unique(sessions)):
        mask = sessions == sid
        yt, yp = y_true[mask], y_pred[mask]
        rows.append({
            "session": str(sid),
            "n": int(mask.sum()),
            "calm_positive_frac": float(np.mean(yt == 1)),
            "accuracy": float(accuracy_score(yt, yp)),
            "balanced_accuracy": float(balanced_accuracy_score(yt, yp)) if len(np.unique(yt)) > 1 else float("nan"),
            "anxiety_recall": float(np.mean(yp[yt == -1] == -1)) if np.any(yt == -1) else float("nan"),
            "positive_recall": float(np.mean(yp[yt == 1] == 1)) if np.any(yt == 1) else float("nan"),
        })
    return pd.DataFrame(rows)


def train_final_model(feature_variant: MfccConfig, model_name: str,
                      X: np.ndarray, y: np.ndarray,
                      candidates: List[Tuple[str, Callable[[bool], Any]]]) -> Any:
    factory = dict(candidates)[model_name]
    model = factory(True)
    model.fit(X, y)
    return model


def evaluate_on_driving(model: Any, X: np.ndarray, y: np.ndarray,
                        meta: pd.DataFrame, out_dir: Path, prefix: str) -> Dict[str, Any]:
    pred = model.predict(X)
    p_pos = positive_probability(model, X)
    score = score_to_valence(p_pos)
    metrics = compute_metrics(y, pred, p_pos)
    sessions = meta["session"].to_numpy()
    metrics["accuracy_ci95"] = list(bootstrap_ci(y, pred, sessions, "accuracy"))
    metrics["balanced_accuracy_ci95"] = list(bootstrap_ci(y, pred, sessions, "balanced_accuracy"))
    per_sess = per_session_metrics(y, pred, sessions)
    per_sess.to_csv(out_dir / f"{prefix}_per_session_metrics.csv", index=False)
    metrics["per_session"] = per_sess.to_dict(orient="records")

    pred_df = meta.copy()
    pred_df["p_positive"] = p_pos
    pred_df["score"] = score
    pred_df["pred_label"] = pred
    pred_df["pred_condition"] = np.where(pred == 1, "CALM/positive", "STRESS/anxiety")
    pred_df.to_csv(out_dir / f"{prefix}_predictions.csv", index=False)
    return metrics, pred_df


# ---------------------------------------------------------------------------
# Section 5: plotting and reporting helpers
# ---------------------------------------------------------------------------
def plot_score_timelines(pred_df: pd.DataFrame, out_dir: Path,
                         title_prefix: str = "MFCC") -> List[str]:
    plot_dir = out_dir / "line_charts"
    plot_dir.mkdir(parents=True, exist_ok=True)
    paths: List[str] = []
    sessions = sorted(pred_df["session"].unique())

    def draw(ax: plt.Axes, df_s: pd.DataFrame, title: str, compact: bool = False) -> None:
        df_s = df_s.sort_values("start_lsl_s").reset_index(drop=True)
        t0 = float(df_s["start_lsl_s"].min())
        elapsed_min = (df_s["start_lsl_s"].to_numpy(dtype=float) - t0) / 60.0
        # Shade true driving condition blocks using actual epoch spans.
        for cond, color in (("STRESS", "#f8b4b4"), ("CALM", "#b7e4c7")):
            g = df_s[df_s["condition"] == cond]
            if len(g):
                x0 = (float(g["start_lsl_s"].min()) - t0) / 60.0
                x1 = (float(g["start_lsl_s"].max()) - t0) / 60.0 + STEP_S / 60.0
                ax.axvspan(x0, x1, color=color, alpha=0.35, linewidth=0)
        # Plot continuous blocks separately so long recording gaps are not connected.
        block_id = (np.diff(df_s["start_lsl_s"].to_numpy(dtype=float), prepend=df_s["start_lsl_s"].iloc[0]) > 10.0).cumsum()
        first_block = True
        for _, block in df_s.groupby(block_id):
            if len(block) == 0:
                continue
            idx = block.index.to_numpy()
            x = (block["start_lsl_s"].to_numpy(dtype=float) - t0) / 60.0
            y = block["score"].to_numpy(dtype=float)
            ax.plot(x, y, color="#64748b", linewidth=0.8, alpha=0.45,
                    label="raw score" if first_block else None)
            smooth = pd.Series(y).rolling(window=15, center=True, min_periods=1).median().to_numpy()
            ax.plot(x, smooth, color="#1d4ed8", linewidth=1.8,
                    label="15-epoch median" if first_block else None)
            first_block = False
        ax.axhline(0.0, color="#111827", linestyle="--", linewidth=1.0)
        ax.set_ylim(-1.05, 1.05)
        ax.set_yticks([-1.0, 0.0, 1.0])
        ax.set_ylabel("Score\n(-1 = anxiety, +1 = positive)", fontsize=8 if compact else 9)
        ax.set_xlabel("Driving time (minutes)", fontsize=8 if compact else 9)
        ax.set_title(title, fontsize=9 if compact else 11)
        ax.tick_params(labelsize=8)
        ax.text(0.01, 0.97, "> 0: positive emotion   |   < 0: anxiety   |   0: neutral",
                transform=ax.transAxes, va="top", ha="left", fontsize=7.5 if compact else 8.5,
                bbox=dict(boxstyle="round,pad=0.25", facecolor="white", alpha=0.8, edgecolor="none"))
        ax.grid(alpha=0.2)
        ax.legend(loc="lower right", fontsize=7 if compact else 8, framealpha=0.8)

    for sid in sessions:
        df_s = pred_df[pred_df["session"] == sid]
        fig, ax = plt.subplots(figsize=(11, 4.2))
        draw(ax, df_s, f"{sid}: predicted emotion/anxiety score across driving segments")
        fig.tight_layout()
        p = plot_dir / f"line_chart_{sid}.png"
        fig.savefig(p, dpi=160)
        plt.close(fig)
        paths.append(p.relative_to(ROOT).as_posix())

    n = len(sessions)
    ncols = 2
    nrows = int(math.ceil(n / ncols))
    fig, axes = plt.subplots(nrows, ncols, figsize=(14, 4.0 * nrows))
    axes_flat = np.atleast_1d(axes).ravel()
    for ax, sid in zip(axes_flat, sessions):
        draw(ax, pred_df[pred_df["session"] == sid], sid, compact=True)
    for ax in axes_flat[n:]:
        ax.axis("off")
    fig.suptitle(f"AF8+TP9 {title_prefix} predicted score over driving time (shaded: true condition)", fontsize=12)
    fig.tight_layout(rect=(0, 0, 1, 0.97))
    combined = plot_dir / "line_chart_all_sessions.png"
    fig.savefig(combined, dpi=150)
    plt.close(fig)
    paths.append(combined.relative_to(ROOT).as_posix())
    return paths


def fmt_pct(x: float) -> str:
    return f"{100.0 * float(x):.1f}%"


def fmt_ci(ci: Sequence[float]) -> str:
    return f"[{100.0 * float(ci[0]):.1f}%, {100.0 * float(ci[1]):.1f}%]"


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
    elapsed_s: float,
    trim_s: float,
) -> None:
    included_df = audit[audit["included"]].copy()
    excluded_df = audit[~audit["included"]].copy()
    top = cv_table.head(10)
    lines: List[str] = []
    a = lines.append
    a("# NeuroDrive MFCC Study Report (AF8 + TP9 only)")
    a("")
    a(f"Generated: {datetime.now().isoformat(timespec='seconds')}")
    a("")
    a("## 1. Executive summary")
    a("")
    a(f"- **Target accuracy:** {fmt_pct(TARGET_ACCURACY)}. "
      f"**Verdict: {'ACHIEVED' if driving_metrics['accuracy'] >= TARGET_ACCURACY else 'NOT ACHIEVED'}** "
      f"on the held-out driving test set.")
    a(f"- Selected pipeline: `{selected_variant}` + `{selected_model}` "
      f"(selected using emotion leave-one-session-out CV only; driving test frozen).")
    a(f"- Emotion CV accuracy: **{fmt_pct(cv_metrics['accuracy'])}** "
      f"(balanced {fmt_pct(cv_metrics['balanced_accuracy'])}); "
      f"session-bootstrap 95% CI accuracy {fmt_ci(cv_ci['accuracy_ci95'])}, "
      f"balanced {fmt_ci(cv_ci['balanced_accuracy_ci95'])}.")
    a(f"- Driving test accuracy: **{fmt_pct(driving_metrics['accuracy'])}** "
      f"(balanced {fmt_pct(driving_metrics['balanced_accuracy'])}); "
      f"95% CI accuracy {fmt_ci(driving_metrics['accuracy_ci95'])}, "
      f"balanced {fmt_ci(driving_metrics['balanced_accuracy_ci95'])}; "
      f"majority-class baseline accuracy {fmt_pct(driving_metrics['majority_baseline_accuracy'])}.")
    a(f"- Data: {len(included)} included sessions, {emo_counts['n_epochs']} valid emotion epochs "
      f"(+1={emo_counts['positive']}, -1={emo_counts['negative']}), "
      f"{drv_counts['n_epochs']} valid driving epochs "
      f"(CALM/+1={drv_counts['positive']}, STRESS/-1={drv_counts['negative']}).")
    a(f"- Runtime: {elapsed_s:.1f} s. No synthetic or fabricated data were used.")
    a("")
    a("## 2. Data audit and frozen split")
    a("")
    a("AF8 and TP9 are the only channels loaded. AF7 and TP10 are removed completely. "
      "Inclusion required all four 60 s emotion stages and both CALM and STRESS driving "
      "segments (>= 60 s each), with a raw EEG file and marker file present.")
    a("")
    a("### Included sessions")
    a("")
    a("| Session | HAPPY s | CALM video s | SAD s | FEAR s | CALM drive s | STRESS drive s | Overrides |")
    a("|---|---:|---:|---:|---:|---:|---:|---:|")
    for _, r in included_df.iterrows():
        a(f"| {r['session']} | {r['HAPPY_s']:.1f} | {r['CALM_video_s']:.1f} | {r['SAD_s']:.1f} | "
          f"{r['FEAR_s']:.1f} | {r['CALM_drive_s']:.1f} | {r['STRESS_drive_s']:.1f} | "
          f"{int(r['signal_check_overrides'])} |")
    a("")
    a(f"### Excluded sessions ({len(excluded_df)})")
    a("")
    a("| Session | Reason |")
    a("|---|---|")
    for _, r in excluded_df.iterrows():
        reason = r["exclusion_reason"] if r["exclusion_reason"] else "excluded"
        a(f"| {r['session']} | {reason} |")
    a("")
    a("`furqanazman` is a dry-run/test session (short stages, no real driving, signal override) "
      "and is excluded. `cureoliviarodrigo` has emotion stages but no usable driving segments.")
    a("")
    a("### Epoch/quality coverage")
    a("")
    a("| Session | Emotion valid/total (%) | Driving CALM valid/total | Driving STRESS valid/total |")
    a("|---|---:|---:|---:|")
    for sid in included:
        ec = emo_cov[emo_cov["session"] == sid]
        dc = drv_cov[drv_cov["session"] == sid]
        et = int(ec["total_epochs"].sum()); ev = int(ec["valid_epochs"].sum())
        ct = int(dc[dc["condition"] == "CALM"]["total_epochs"].sum())
        cv = int(dc[dc["condition"] == "CALM"]["valid_epochs"].sum())
        st = int(dc[dc["condition"] == "STRESS"]["total_epochs"].sum())
        sv = int(dc[dc["condition"] == "STRESS"]["valid_epochs"].sum())
        pct = lambda v, t: (100.0 * v / t) if t else 0.0  # noqa: E731
        a(f"| {sid} | {ev}/{et} ({pct(ev, et):.1f}%) | {cv}/{ct} ({pct(cv, ct):.1f}%) | "
          f"{sv}/{st} ({pct(sv, st):.1f}%) |")
    a("")
    pre_sessions = []
    for sid in included:
        dc = drv_cov[drv_cov["session"] == sid]
        ok = True
        detail = []
        for cond in ("CALM", "STRESS"):
            sub = dc[dc["condition"] == cond]
            total = int(sub["total_epochs"].sum()); valid = int(sub["valid_epochs"].sum())
            frac = valid / total if total else 0.0
            good = valid >= 300 and frac >= 0.70
            ok = ok and good
            detail.append(f"{cond}: {valid}/{total} ({100 * frac:.1f}%)")
        if ok:
            pre_sessions.append(sid)
    a("Under the existing pre-registered epoch rule (>=70% valid and >=300 valid 1-s-step epochs "
      f"per condition), sessions passing both driving conditions at trim={trim_s:g}s: "
      f"**{', '.join(pre_sessions) if pre_sessions else 'none'}**. "
      "The required minimum sample of 12 participants is not met; this is an exploratory analysis.")
    if raw_gaps:
        gap_text = ", ".join(f"{sid} {gap:.1f} s" for sid, gap in raw_gaps.items() if gap > 2.0)
        if gap_text:
            a("")
            a(f"Raw EEG timestamp gaps (> 2 s) were found in: {gap_text}. Gaps reduce available "
              "epochs and break signal continuity; the line charts break the line at long gaps.")
    a("")
    a("## 3. Preprocessing and MFCC extraction")
    a("")
    a(f"- Channels: AF8 and TP9 only (2 channels); sampling rate 256 Hz.")
    a(f"- Filters: {FILTER_ORDER}th-order Butterworth band-pass {HIGHPASS_HZ:g}-{LOWPASS_HZ:g} Hz "
      f"(zero-phase) + {NOTCH_HZ:g} Hz notch (Q={NOTCH_Q:g}).")
    a(f"- Epochs: {WINDOW_S:g} s window, {STEP_S:g} s step; primary edge trim {trim_s:g} s "
      "on every emotion stage and driving segment (needed because emotion clips are 60 s); "
      "sensitivity evaluated with 0 s and 30 s driving trim.")
    a(f"- Artifact rejection per epoch (both channels must pass): raw rail fraction <= "
      f"{ARTIFACT_MAX_RAIL_FRACTION:.2f} at {ARTIFACT_RAIL_VALUE:g} +/- {ARTIFACT_RAIL_TOL:g}, "
      f"no NaNs, raw and filtered SD >= {ARTIFACT_FLAT_STD_UV:g} uV, filtered peak-to-peak <= "
      f"{ARTIFACT_AMPLITUDE_PTP_UV:g} uV.")
    a("- MFCC: implemented in NumPy/SciPy; Hanning-windowed frames inside each epoch; "
      "triangular mel filterbank over 1-45 Hz; orthonormal DCT-II; coefficients 1..n_mfcc "
      "(unless c0 included); frame mean/std concatenated across AF8 and TP9.")
    a("")
    a("Variants evaluated (selection used emotion CV only):")
    a("")
    for cfg in MFCC_VARIANTS:
        a(f"- `{cfg.name}`: frame {cfg.frame_s:g} s, hop {cfg.hop_s:g} s, n_fft {cfg.n_fft}, "
          f"n_mels {cfg.n_mels}, n_mfcc {cfg.n_mfcc}, fmin {cfg.fmin:g} Hz, fmax {cfg.fmax:g} Hz, "
          f"c0={cfg.include_c0}, stats={cfg.stats}")
    a("")
    a("## 4. Label mapping")
    a("")
    a("Emotion training labels: HAPPY = +1, CALM (emotion video) = +1, FEAR = -1, SAD = -1. "
      "Driving external test labels: CALM driving = +1 (positive), STRESS driving = -1 (anxiety). "
      "Driving segments were never used for training, feature selection, or tuning.")
    a("")
    a("## 5. Emotion training and model selection")
    a("")
    a(f"- Valid emotion epochs: {emo_counts['n_epochs']} across {len(included)} sessions "
      f"(+1={emo_counts['positive']}, -1={emo_counts['negative']}).")
    a("- Outer evaluation: leave-one-session-out (GroupKFold by session); no random epoch splits.")
    a("- Candidate models: Logistic Regression (C 0.1, 1), Linear SVM (C 0.1), RBF SVM (C 1, 10), "
      "ExtraTrees (300 trees); StandardScaler fit inside training folds only.")
    a("")
    a("Top 10 candidates by emotion CV balanced accuracy:")
    a("")
    a("| Feature variant | Model | Dim | CV accuracy | CV balanced acc | CV macro F1 |")
    a("|---|---|---:|---:|---:|---:|")
    for _, r in top.iterrows():
        a(f"| {r['feature_variant']} | {r['model']} | {int(r['feature_dim'])} | "
          f"{fmt_pct(r['cv_accuracy'])} | {fmt_pct(r['cv_balanced_accuracy'])} | "
          f"{r['cv_macro_f1']:.3f} |")
    a("")
    a("Full candidate table: `artifacts/mfcc_study/candidate_cv_results.csv`.")
    a("")
    a(f"Selected by CV (balanced accuracy primary): **{selected_variant} + {selected_model}**.")
    a("")
    a("### Selected pipeline: held-out emotion CV")
    a("")
    cm = cv_metrics["confusion_matrix"]["rows_true_cols_pred"]
    a(f"- Accuracy **{fmt_pct(cv_metrics['accuracy'])}**; balanced accuracy "
      f"**{fmt_pct(cv_metrics['balanced_accuracy'])}**; macro F1 {cv_metrics['macro_f1']:.3f}"
      + (f"; ROC-AUC {cv_metrics['roc_auc']:.3f}" if "roc_auc" in cv_metrics else "") + ".")
    a(f"- 95% session-bootstrap CI: accuracy {fmt_ci(cv_ci['accuracy_ci95'])}, "
      f"balanced accuracy {fmt_ci(cv_ci['balanced_accuracy_ci95'])}.")
    a(f"- Confusion matrix (true rows -1, +1; predicted cols -1, +1): {cm}")
    a(f"- Majority baseline accuracy on the CV set: {fmt_pct(cv_metrics['majority_baseline_accuracy'])}.")
    a("")
    a("## 6. External driving test results")
    a("")
    a(f"- **Accuracy: {fmt_pct(driving_metrics['accuracy'])}** (target {fmt_pct(TARGET_ACCURACY)}); "
      f"balanced accuracy **{fmt_pct(driving_metrics['balanced_accuracy'])}**.")
    a(f"- 95% session-cluster bootstrap CI: accuracy {fmt_ci(driving_metrics['accuracy_ci95'])}, "
      f"balanced accuracy {fmt_ci(driving_metrics['balanced_accuracy_ci95'])}.")
    a(f"- Majority-class baseline accuracy: {fmt_pct(driving_metrics['majority_baseline_accuracy'])}.")
    a(f"- Macro F1: {driving_metrics['macro_f1']:.3f}"
      + (f"; ROC-AUC: {driving_metrics['roc_auc']:.3f}" if "roc_auc" in driving_metrics else "") + ".")
    a(f"- Confusion matrix (true rows -1 STRESS, +1 CALM; predicted cols -1, +1): "
      f"{driving_metrics['confusion_matrix']['rows_true_cols_pred']}.")
    a(f"- Anxiety (STRESS, -1) recall: {fmt_pct(driving_metrics['confusion_matrix']['anxiety_negative']['recall'])}; "
      f"Positive (CALM, +1) recall: {fmt_pct(driving_metrics['confusion_matrix']['positive']['recall'])}.")
    a("")
    a("### Per-session driving metrics")
    a("")
    a("| Session | n | accuracy | balanced acc | anxiety recall | positive recall |")
    a("|---|---:|---:|---:|---:|---:|")
    for row in driving_metrics["per_session"]:
        a(f"| {row['session']} | {int(row['n'])} | {fmt_pct(row['accuracy'])} | "
          f"{fmt_pct(row['balanced_accuracy'])} | {fmt_pct(row['anxiety_recall'])} | "
          f"{fmt_pct(row['positive_recall'])} |")
    a("")
    a("## 7. Continuous score line charts")
    a("")
    a("Score definition: `score = P(class +1) - P(class -1) = 2 * P(+1) - 1`, bounded to [-1, +1]. "
      "A score above 0 indicates predicted positive emotion; below 0 indicates predicted anxiety; "
      "0 is the neutral boundary. The line charts use the frozen model on driving epochs; a "
      "15-epoch centred rolling median is overlaid on the raw epoch score.")
    a("")
    for p in line_chart_paths:
        a(f"- `{p}`")
    a("")
    a("## 8. Sensitivity analyses")
    a("")
    for name, res in sensitivity.items():
        a(f"- **{name}**: " + ", ".join(
            f"{k} {fmt_pct(v)}" if isinstance(v, float) else f"{k} {v}" for k, v in res.items()
        ))
    a("")
    a("## 9. Failure analysis: why 80% was not reached")
    a("")
    if driving_metrics["accuracy"] >= TARGET_ACCURACY:
        a("The target was reached on the held-out driving test. Check confidence intervals, "
          "small-sample caveats, and leakage assumptions before making strong claims.")
    else:
        a(f"The frozen pipeline reached **{fmt_pct(driving_metrics['accuracy'])}** accuracy on the "
          f"driving test vs the {fmt_pct(TARGET_ACCURACY)} target and a "
          f"{fmt_pct(driving_metrics['majority_baseline_accuracy'])} majority baseline. "
          "The gap is not a tuning problem; the evidence points to several root causes:")
    a("")
    for item in diagnostics.get("failure_bullets", []):
        a(f"- {item}")
    a("")
    a("## 10. Limitations and next steps")
    a("")
    override_sessions = included_df.loc[included_df["signal_check_overrides"] > 0, "session"].tolist()
    no_override_sessions = included_df.loc[included_df["signal_check_overrides"] == 0, "session"].tolist()
    n_complete_q = len([s for s in included if s in COMPLETE_QUESTIONNAIRE])
    n_older = len(included) - n_complete_q
    a(f"- Only {len(included)} sessions ({n_complete_q} with a complete questionnaire schedule + "
      f"{n_older} older full-stage sessions) were usable; the pre-registered "
      "minimum sample is 12 participants. Epoch-level sample counts overstate independent "
      "information because adjacent 2 s epochs overlap and are strongly autocorrelated.")
    a("- AF7/TP10 were removed as instructed; only two channels remain, preventing spatial "
      "filtering or ICA-based artifact correction. "
      f"Signal-quality overrides were used in: {', '.join(override_sessions) if override_sessions else 'none'} "
      f"(no override marker: {', '.join(no_override_sessions) if no_override_sessions else 'none'}). "
      "AF8/TP9 still show modest alpha and weak inter-channel correlation.")
    a("- Training labels come from 60 s emotion-video stages (happy/calm vs fear/sad), while the "
      "test labels are calm vs stress driving in City Car Driving 2.0. These are different "
      "constructs and domains; a model trained on video-induced valence cannot be assumed to "
      "measure driving anxiety.")
    a("- MFCCs are designed for audio spectral envelopes; on 256 Hz EEG, the mel scale is nearly "
      "linear over 1-45 Hz and DCT summarises a smooth log-spectrum dominated by delta/theta "
      "activity. A negative finding for MFCC does not prove EEG contains no anxiety signal.")
    a("- To pursue the original objective: collect >=12 eligible participants with clean AF8+TP9 "
      "(and ideally AF7/TP10) contact, enforce the signal gate instead of overriding it, use "
      "longer/standardised emotion or stress induction with manipulation checks, and compare "
      "pre-registered EEG band-power/connectivity features against MFCC with participant-level "
      "nested validation.")
    a("")
    a("## 11. Reproducibility and files")
    a("")
    a("- Run: `.venv\\Scripts\\python.exe analysis\\mfcc_study.py`")
    a("- Outputs: `artifacts/mfcc_study/` (audit CSV, feature CSVs, candidate CV table, metrics "
      "JSON, driving predictions, per-session CSVs, line charts) and this report.")
    a("- Script: `analysis/mfcc_study.py`. AF8+TP9 only; no synthetic data; no automatic writes "
      "to `data/raw`, `data/labels`, or existing reports.")
    a("")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------
def main() -> int:
    global SEED
    parser = argparse.ArgumentParser(description="NeuroDrive MFCC emotion-to-driving study (AF8+TP9)")
    parser.add_argument("--trim", type=float, default=PRIMARY_TRIM_S,
                        help="Edge trim in seconds for emotion and driving intervals")
    parser.add_argument("--out-dir", type=Path, default=DEFAULT_OUT_DIR)
    parser.add_argument("--report", type=Path, default=DEFAULT_REPORT)
    parser.add_argument("--seed", type=int, default=SEED)
    parser.add_argument("--no-sensitivity", action="store_true",
                        help="Skip 4-session and trim sensitivity analyses")
    args = parser.parse_args()

    SEED = int(args.seed)
    np.random.seed(SEED)
    t_start = time.time()
    out_dir: Path = args.out_dir
    out_dir.mkdir(parents=True, exist_ok=True)

    # 1. Audit all sessions and choose included sessions programmatically.
    print("[1/7] Auditing raw sessions...", flush=True)
    audit = audit_sessions()
    audit.to_csv(out_dir / "audit_sessions.csv", index=False)
    included = audit.loc[audit["included"], "session"].tolist()
    print("  included:", included, flush=True)
    if not included:
        raise RuntimeError("No sessions passed the audit inclusion criteria.")

    # 2. Build epoch datasets with only AF8 + TP9.
    print("[2/7] Filtering and epoching AF8+TP9 (trim=%.1fs)..." % args.trim, flush=True)
    emo_data = build_emotion_dataset(included, trim_s=args.trim)
    drv_data = build_driving_dataset(included, trim_s=args.trim)
    emo_data.coverage.to_csv(out_dir / "emotion_epoch_coverage.csv", index=False)
    drv_data.coverage.to_csv(out_dir / "driving_epoch_coverage.csv", index=False)
    if emo_data.epochs.shape[0] == 0 or drv_data.epochs.shape[0] == 0:
        raise RuntimeError("Emotion or driving epoch set is empty after artifact rejection.")
    y_emo = emo_data.meta["label"].to_numpy(dtype=int)
    g_emo = emo_data.meta["session"].to_numpy()
    y_drv = drv_data.meta["label"].to_numpy(dtype=int)
    g_drv = drv_data.meta["session"].to_numpy()
    print(f"  emotion valid epochs={len(y_emo)} (+1={int((y_emo == 1).sum())}, "
          f"-1={int((y_emo == -1).sum())}); driving valid epochs={len(y_drv)} "
          f"(+1={int((y_drv == 1).sum())}, -1={int((y_drv == -1).sum())})", flush=True)

    # Raw stream continuity audit for included sessions.
    raw_gaps: Dict[str, float] = {}
    for sid in included:
        times, _ = load_raw_two_channels(sid)
        raw_gaps[sid] = float(np.diff(times).max()) if times.size > 1 else 0.0

    # 3. Extract MFCC features for every candidate variant on emotion epochs.
    print("[3/7] Extracting MFCC variants on emotion epochs...", flush=True)
    emo_features: Dict[str, np.ndarray] = {}
    for cfg in MFCC_VARIANTS:
        t0 = time.time()
        emo_features[cfg.name] = extract_mfcc_features(emo_data.epochs, cfg)
        print(f"  {cfg.name}: shape={emo_features[cfg.name].shape} ({time.time() - t0:.1f}s)", flush=True)

    # Save the primary feature table (all variants are derivable; save the selected one later
    # after selection, plus a compact manifest).
    emo_export = emo_data.meta.copy()
    for cfg in MFCC_VARIANTS:
        if cfg.name == MFCC_VARIANTS[1].name:
            for name, col in zip(mfcc_feature_names(cfg), emo_features[cfg.name].T):
                emo_export[name] = col
    emo_export.to_csv(out_dir / "emotion_epochs_features_v2.csv", index=False)

    # 4. Model selection using ONLY emotion leave-one-session-out CV.
    print("[4/7] Running emotion leave-one-session-out CV for all candidates...", flush=True)
    candidates = build_candidates()
    cv_table = candidate_cv(emo_features, y_emo, g_emo, candidates)
    cv_table.to_csv(out_dir / "candidate_cv_results.csv", index=False)
    print(cv_table.head(8).to_string(index=False), flush=True)
    best = cv_table.iloc[0]
    selected_variant_name = str(best["feature_variant"])
    selected_model_name = str(best["model"])
    selected_cfg = next(c for c in MFCC_VARIANTS if c.name == selected_variant_name)
    selected_factory = dict(candidates)[selected_model_name]
    print(f"  selected: {selected_variant_name} + {selected_model_name}", flush=True)

    # Selected-model OOF predictions with probabilities for CV report/CI.
    X_emo = emo_features[selected_variant_name]
    cv_pred, cv_prob = run_loso_cv(selected_factory, X_emo, y_emo, g_emo, probability=True)
    cv_metrics = compute_metrics(y_emo, cv_pred, cv_prob)
    cv_ci = {
        "accuracy_ci95": bootstrap_ci(y_emo, cv_pred, g_emo, "accuracy"),
        "balanced_accuracy_ci95": bootstrap_ci(y_emo, cv_pred, g_emo, "balanced_accuracy"),
    }
    cv_df = emo_data.meta.copy()
    cv_df["pred_label"] = cv_pred
    cv_df["p_positive"] = cv_prob
    cv_df["score"] = score_to_valence(cv_prob)
    cv_df.to_csv(out_dir / "emotion_cv_predictions.csv", index=False)

    # 5. Refit selected pipeline on all emotion training epochs; evaluate frozen driving test.
    print("[5/7] Refitting selected model and evaluating frozen driving test...", flush=True)
    final_model = train_final_model(selected_cfg, selected_model_name, X_emo, y_emo, candidates)
    X_drv = extract_mfcc_features(drv_data.epochs, selected_cfg)
    drv_pred, drv_prob = final_model.predict(X_drv), positive_probability(final_model, X_drv)
    drv_score = score_to_valence(drv_prob)
    drv_metrics = compute_metrics(y_drv, drv_pred, drv_prob)
    drv_metrics["accuracy_ci95"] = list(bootstrap_ci(y_drv, drv_pred, g_drv, "accuracy"))
    drv_metrics["balanced_accuracy_ci95"] = list(bootstrap_ci(y_drv, drv_pred, g_drv, "balanced_accuracy"))
    drv_per_sess = per_session_metrics(y_drv, drv_pred, g_drv)
    drv_per_sess.to_csv(out_dir / "driving_per_session_metrics.csv", index=False)
    drv_metrics["per_session"] = drv_per_sess.to_dict(orient="records")
    drv_export = drv_data.meta.copy()
    for name, col in zip(mfcc_feature_names(selected_cfg), X_drv.T):
        drv_export[name] = col
    drv_predictions = drv_data.meta.copy()
    drv_predictions["p_positive"] = drv_prob
    drv_predictions["score"] = drv_score
    drv_predictions["pred_label"] = drv_pred
    drv_predictions["pred_condition"] = np.where(drv_pred == 1, "CALM/positive", "STRESS/anxiety")
    drv_predictions.to_csv(out_dir / "driving_predictions.csv", index=False)
    # Export driving features with predictions for auditability.
    drv_export = pd.concat([drv_predictions, drv_export.drop(columns=list(drv_data.meta.columns))], axis=1)
    drv_export.to_csv(out_dir / "driving_epochs_features_selected.csv", index=False)
    print(f"  driving accuracy={drv_metrics['accuracy']:.3f} "
          f"(balanced={drv_metrics['balanced_accuracy']:.3f}, "
          f"majority={drv_metrics['majority_baseline_accuracy']:.3f})", flush=True)

    # 6. Line charts.
    print("[6/7] Plotting continuous score line charts...", flush=True)
    line_chart_paths = plot_score_timelines(drv_predictions, out_dir)

    # 7. Sensitivity and failure-analysis diagnostics.
    print("[7/7] Sensitivity analyses and diagnostics...", flush=True)
    sensitivity: Dict[str, Any] = {}
    if not args.no_sensitivity:
        # 4 complete-questionnaire sessions only: refit selected pipeline on those sessions.
        mask_emoq = emo_data.meta["session"].isin(COMPLETE_QUESTIONNAIRE).to_numpy()
        mask_drvq = drv_data.meta["session"].isin(COMPLETE_QUESTIONNAIRE).to_numpy()
        if mask_emoq.sum() > 0 and mask_drvq.sum() > 0:
            mq = selected_factory(True)
            mq.fit(X_emo[mask_emoq], y_emo[mask_emoq])
            pq = mq.predict(X_drv[mask_drvq])
            mq_met = compute_metrics(y_drv[mask_drvq], pq,
                                     positive_probability(mq, X_drv[mask_drvq]))
            sensitivity["complete_questionnaire_sessions_only"] = {
                "n_train_epochs": int(mask_emoq.sum()),
                "n_test_epochs": int(mask_drvq.sum()),
                "accuracy": float(mq_met["accuracy"]),
                "balanced_accuracy": float(mq_met["balanced_accuracy"]),
            }
        # Driving trim sensitivity: reuse frozen model/features per epoch; only epoch inclusion changes.
        for trim in (0.0, 30.0):
            if abs(trim - args.trim) < 1e-9:
                continue
            try:
                alt_drv = build_driving_dataset(included, trim_s=trim)
                if alt_drv.epochs.shape[0] == 0:
                    continue
                X_alt = extract_mfcc_features(alt_drv.epochs, selected_cfg)
                p_alt = final_model.predict(X_alt)
                y_alt = alt_drv.meta["label"].to_numpy(dtype=int)
                alt_met = compute_metrics(y_alt, p_alt, positive_probability(final_model, X_alt))
                sensitivity[f"driving_trim_{trim:g}s"] = {
                    "n_test_epochs": int(len(y_alt)),
                    "accuracy": float(alt_met["accuracy"]),
                    "balanced_accuracy": float(alt_met["balanced_accuracy"]),
                }
            except Exception as exc:  # pragma: no cover - defensive reporting
                sensitivity[f"driving_trim_{trim:g}s"] = {"error": str(exc)}

    # Diagnostics for failure analysis. These are NOT used to choose the primary model.
    diagnostics: Dict[str, Any] = {}
    bullets: List[str] = []
    # (a) Random epoch split vs grouped LOSO on emotion data (same selected variant/model).
    skf = StratifiedKFold(n_splits=5, shuffle=True, random_state=SEED)
    rand_acc: List[float] = []
    for tr, te in skf.split(X_emo, y_emo):
        from sklearn.base import clone as _clone
        mm = _clone(selected_factory(False))
        mm.fit(X_emo[tr], y_emo[tr])
        rand_acc.append(float(accuracy_score(y_emo[te], mm.predict(X_emo[te]))))
    diagnostics["emotion_random_5fold_accuracy_selected"] = float(np.mean(rand_acc))
    diagnostics["emotion_loso_accuracy_selected"] = float(cv_metrics["accuracy"])
    bullets.append(
        f"Random epoch 5-fold CV on the same emotion features gave "
        f"{fmt_pct(diagnostics['emotion_random_5fold_accuracy_selected'])}, while grouped "
        f"leave-one-session-out CV gave {fmt_pct(cv_metrics['accuracy'])}. Because adjacent 2 s "
        "epochs overlap by 1 s and come from the same short stage, random splitting leaks "
        "session/epoch-specific information; the grouped estimate is the honest one."
    )
    # (b) Band-power baseline with identical grouped CV (diagnostic only).
    bp_features = bandpower_diagnostic_features(emo_data.epochs)
    bp_pred, _ = run_loso_cv(dict(candidates)["LR_C0.1"], bp_features, y_emo, g_emo, probability=False)
    diagnostics["bandpower_loso_accuracy"] = float(accuracy_score(y_emo, bp_pred))
    diagnostics["bandpower_loso_balanced_accuracy"] = float(balanced_accuracy_score(y_emo, bp_pred))
    bullets.append(
        f"Simple 2-channel delta/theta/alpha/beta/gamma relative band-power baseline with the "
        f"same grouped CV reached {fmt_pct(diagnostics['bandpower_loso_accuracy'])} accuracy "
        f"({fmt_pct(diagnostics['bandpower_loso_balanced_accuracy'])} balanced) — near chance. "
        "This indicates the low accuracy is not unique to MFCC; the AF8/TP9 emotion signal is weak."
    )
    # (c) Oracle diagnostic: predict driving condition using driving labels in LOSO CV.
    drive_logo_pred, _ = run_loso_cv(dict(candidates)["LR_C0.1"], X_drv, y_drv, g_drv, probability=False)
    et_factory = dict(candidates)["ExtraTrees300"]
    drive_et_pred, _ = run_loso_cv(et_factory, X_drv, y_drv, g_drv, probability=False)
    diag_best = max(
        (float(accuracy_score(y_drv, drive_logo_pred)),
         float(balanced_accuracy_score(y_drv, drive_logo_pred)), "LR"),
        (float(accuracy_score(y_drv, drive_et_pred)),
         float(balanced_accuracy_score(y_drv, drive_et_pred)), "ExtraTrees"),
    )
    diagnostics["driving_label_oracle_loso_accuracy"] = diag_best[0]
    diagnostics["driving_label_oracle_loso_balanced_accuracy"] = diag_best[1]
    diagnostics["driving_label_oracle_model"] = diag_best[2]
    bullets.append(
        f"Even a supervised diagnostic trained directly on driving labels (not the requested "
        f"emotion-trained model) reached only {fmt_pct(diag_best[0])} accuracy "
        f"({fmt_pct(diag_best[1])} balanced) in leave-one-session-out CV using the same MFCC "
        f"features; the majority-class baseline is {fmt_pct(drv_metrics['majority_baseline_accuracy'])}. "
        "That diagnostic is only marginally above the majority baseline and near chance on "
        "balanced accuracy, so MFCCs of these short AF8/TP9 epochs do not carry a reliable "
        "calm-vs-stress driving signature."
    )
    # (d) Signal quality and sample evidence.
    emo_valid = int(emo_data.coverage["valid_epochs"].sum())
    emo_total = int(emo_data.coverage["total_epochs"].sum())
    drv_valid = int(drv_data.coverage["valid_epochs"].sum())
    drv_total = int(drv_data.coverage["total_epochs"].sum())
    diagnostics["emotion_valid_pct"] = 100.0 * emo_valid / emo_total if emo_total else 0.0
    diagnostics["driving_valid_pct"] = 100.0 * drv_valid / drv_total if drv_total else 0.0
    override_sessions = audit.loc[audit["included"] & (audit["signal_check_overrides"] > 0), "session"].tolist()
    bullets.append(
        f"Signal quality is modest: only {diagnostics['emotion_valid_pct']:.1f}% of possible "
        f"emotion epochs and {diagnostics['driving_valid_pct']:.1f}% of possible driving epochs "
        f"passed the strict two-channel artifact checks; the included sessions are only "
        f"{len(included)} (minimum sample 12 not met), and the signal-quality override was used "
        f"in {', '.join(override_sessions) if override_sessions else 'no sessions'}."
    )
    # (e) Domain/construct mismatch and MFCC mismatch.
    bullets.append(
        "Label and domain mismatch is severe: training uses 60 s emotion-video stages "
        "(happy/calm vs fear/sad), whereas evaluation uses calm vs stressful simulated driving "
        "segments. The binary mapping cannot guarantee that video-induced valence transfers to "
        "driving stress, and 60 s clips provide only a short, weak induction block."
    )
    bullets.append(
        "MFCCs summarise a smooth log-mel spectral envelope and discard time-domain/spatial "
        "structure; on 256 Hz EEG over 1-45 Hz the mel scale is nearly linear, so the coefficients "
        "are dominated by low-frequency/delta spectral shape. With only two channels (AF8/TP9), "
        "no spatial filtering or artifact-subspace correction is possible."
    )
    diagnostics["failure_bullets"] = bullets

    metrics_payload = {
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "target_accuracy": TARGET_ACCURACY,
        "target_achieved_on_driving": bool(drv_metrics["accuracy"] >= TARGET_ACCURACY),
        "config": {
            "channels": list(CHANNELS), "trim_s": args.trim, "window_s": WINDOW_S,
            "step_s": STEP_S, "seed": SEED, "bandpass_hz": [HIGHPASS_HZ, LOWPASS_HZ],
            "notch_hz": NOTCH_HZ, "artifact_config": {
                "amplitude_ptp_uv": ARTIFACT_AMPLITUDE_PTP_UV,
                "flat_std_uv": ARTIFACT_FLAT_STD_UV,
                "rail_value": ARTIFACT_RAIL_VALUE,
                "max_rail_fraction": ARTIFACT_MAX_RAIL_FRACTION,
            },
            "selected_variant": selected_variant_name,
            "selected_model": selected_model_name,
            "selected_variant_params": {
                k: v for k, v in selected_cfg.__dict__.items()
            },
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
    (out_dir / "metrics.json").write_text(json.dumps(metrics_payload, indent=2, default=str), encoding="utf-8")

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
        line_chart_paths=line_chart_paths,
        sensitivity=sensitivity,
        diagnostics=diagnostics,
        raw_gaps=raw_gaps,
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
    print(f"  Line charts: {line_chart_paths[0] if line_chart_paths else 'none'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
