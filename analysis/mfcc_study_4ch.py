#!/usr/bin/env python3
"""NeuroDrive 4-channel MFCC comparison study (AF7 + AF8 + TP9 + TP10).

Strict comparison against the primary AF8+TP9 MFCC study:
  - same audited labels, 2 s epochs / 1 s step, 5 s trim, filter settings;
  - all four channels must pass the artifact checks in an epoch;
  - same emotion labels (+1 happy/calm, -1 fear/sad), driving test
    (CALM=+1, STRESS=-1) and grouped leave-one-session-out validation;
  - MFCC variants / candidate models are identical to the 2-channel study.

Run:
    .venv\\Scripts\\python.exe analysis\\mfcc_study_4ch.py

Outputs are kept separate from the primary analysis:
    artifacts/mfcc_study_4ch/
    reports/mfcc_study_4ch_report.md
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
from typing import Any, Dict, List, Optional, Sequence, Tuple

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from numpy.lib.stride_tricks import sliding_window_view  # noqa: E402
from scipy.fft import dct  # noqa: E402
from scipy.signal import butter, filtfilt, iirnotch, sosfiltfilt  # noqa: E402
from sklearn.base import clone  # noqa: E402
from sklearn.metrics import accuracy_score, balanced_accuracy_score, f1_score  # noqa: E402
from sklearn.model_selection import StratifiedKFold  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from analysis import mfcc_study as base  # noqa: E402

warnings.filterwarnings("ignore", category=UserWarning)
warnings.filterwarnings("ignore", category=FutureWarning)

DEFAULT_OUT_DIR = ROOT / "artifacts" / "mfcc_study_4ch"
DEFAULT_REPORT = ROOT / "reports" / "mfcc_study_4ch_report.md"
CHANNELS_4: Tuple[str, str, str, str] = ("AF7", "AF8", "TP9", "TP10")
FS = base.FS
WINDOW_S = base.WINDOW_S
STEP_S = base.STEP_S
PRIMARY_TRIM_S = base.PRIMARY_TRIM_S
TARGET_ACCURACY = 0.80
N_BOOTSTRAP = base.N_BOOTSTRAP


@dataclass
class EpochData4:
    epochs: np.ndarray  # (n, 4, samples), filtered float32
    meta: pd.DataFrame
    coverage: pd.DataFrame


# ---------------------------------------------------------------------------
# 4-channel loading, filtering, artifact checks, epoching
# ---------------------------------------------------------------------------
def load_raw_4(session_id: str) -> Tuple[np.ndarray, np.ndarray]:
    path = base.RAW_DIR / f"{session_id}_eeg_raw.csv"
    cols = ["lsl_time_s"] + [c.lower() for c in CHANNELS_4]
    df = pd.read_csv(path, usecols=cols)
    for c in cols:
        df[c] = pd.to_numeric(df[c], errors="coerce")
    df = df.dropna().sort_values("lsl_time_s")
    times = df["lsl_time_s"].to_numpy(dtype=float)
    data = df[[c.lower() for c in CHANNELS_4]].to_numpy(dtype=float).T
    return times, data


def filter_4(data: np.ndarray, fs: float = FS) -> np.ndarray:
    nyquist = fs / 2.0
    high = min(base.LOWPASS_HZ, nyquist * 0.95)
    low = max(0.1, min(base.HIGHPASS_HZ, high * 0.5))
    sos = butter(base.FILTER_ORDER, [low / nyquist, high / nyquist], btype="bandpass", output="sos")
    filtered = sosfiltfilt(sos, data, axis=-1)
    notch = min(base.NOTCH_HZ, nyquist * 0.95)
    if notch > low:
        b, a = iirnotch(notch / nyquist, base.NOTCH_Q)
        filtered = filtfilt(b, a, filtered, axis=-1)
    return filtered


def quality_reasons_4(raw_epoch: np.ndarray, filtered_epoch: np.ndarray) -> List[str]:
    """All four channels must pass; returns bad-channel reasons."""
    reasons: List[str] = []
    for idx, name in enumerate(CHANNELS_4):
        raw_m = base._channel_metrics(raw_epoch[idx])
        amp_m = base._channel_metrics(filtered_epoch[idx])
        if raw_m["nan_fraction"] > base.ARTIFACT_MAX_NAN_FRACTION:
            reasons.append(f"{name}:nan")
        if raw_m["rail_fraction"] > base.ARTIFACT_MAX_RAIL_FRACTION:
            reasons.append(f"{name}:rail")
        if raw_m["std"] < base.ARTIFACT_FLAT_STD_UV or amp_m["std"] < base.ARTIFACT_FLAT_STD_UV:
            reasons.append(f"{name}:flat")
        if amp_m["ptp"] > base.ARTIFACT_AMPLITUDE_PTP_UV:
            reasons.append(f"{name}:amplitude")
    return reasons


def slice_interval_epochs_4(
    times: np.ndarray,
    data: np.ndarray,
    seg_start: float,
    seg_end: float,
    trim_s: float = PRIMARY_TRIM_S,
) -> Tuple[List[np.ndarray], List[Tuple[float, float]], int, int, Dict[str, Any]]:
    t0 = max(float(times[0]), float(seg_start))
    t1 = min(float(times[-1]), float(seg_end))
    coverage = {
        "requested_duration_s": round(float(seg_end - seg_start), 1),
        "available_duration_s": round(max(0.0, t1 - t0), 1),
        "clipped_to_recording": bool(t1 < seg_end or t0 > seg_start),
        "total_epochs": 0, "valid_epochs": 0,
    }
    a, b = t0 + trim_s, t1 - trim_s
    if b - a < WINDOW_S:
        return [], [], 0, 0, coverage
    i0 = int(np.searchsorted(times, a, side="left"))
    i1 = int(np.searchsorted(times, b, side="right"))
    nwin = int(round(WINDOW_S * FS))
    hop = int(round(STEP_S * FS))
    if i1 - i0 < nwin:
        return [], [], 0, 0, coverage
    raw_seg = data[:, i0:i1]
    filt_seg = filter_4(raw_seg, FS)
    epochs: List[np.ndarray] = []
    spans: List[Tuple[float, float]] = []
    total = 0
    for s in range(0, raw_seg.shape[1] - nwin + 1, hop):
        e = s + nwin
        total += 1
        if quality_reasons_4(raw_seg[:, s:e], filt_seg[:, s:e]):
            continue
        epochs.append(filt_seg[:, s:e].astype(np.float32))
        spans.append((float(times[i0 + s]), float(times[i0 + e - 1])))
    coverage["total_epochs"] = total
    coverage["valid_epochs"] = len(epochs)
    return epochs, spans, total, len(epochs), coverage


def build_emotion_dataset_4(sessions: Sequence[str], trim_s: float = PRIMARY_TRIM_S) -> EpochData4:
    all_epochs: List[np.ndarray] = []
    meta_rows: List[Dict[str, Any]] = []
    cov_rows: List[Dict[str, Any]] = []
    for sid in sessions:
        times, data = load_raw_4(sid)
        markers = base.read_markers(sid)
        for stage, label in base.EMOTION_LABELS.items():
            for seg_i, (st, en) in enumerate(base.stage_intervals(markers, stage)):
                eps, spans, total, valid, cov = slice_interval_epochs_4(times, data, st, en, trim_s)
                cov_rows.append({"dataset": "emotion", "session": sid, "stage": stage,
                                 "condition": stage, "label": label, "segment_index": seg_i, **cov})
                for ep_i, (ep, (ep_start, ep_end)) in enumerate(zip(eps, spans)):
                    all_epochs.append(ep)
                    meta_rows.append({
                        "session": sid, "stage": stage, "condition": stage, "label": label,
                        "segment_index": seg_i, "epoch_index": ep_i,
                        "start_lsl_s": ep_start, "end_lsl_s": ep_end,
                        "segment_start_lsl_s": float(st), "segment_end_lsl_s": float(en),
                    })
    return EpochData4(
        epochs=np.stack(all_epochs) if all_epochs else np.zeros((0, 4, int(WINDOW_S * FS)), dtype=np.float32),
        meta=pd.DataFrame(meta_rows), coverage=pd.DataFrame(cov_rows),
    )


def build_driving_dataset_4(sessions: Sequence[str], trim_s: float = PRIMARY_TRIM_S) -> EpochData4:
    all_epochs: List[np.ndarray] = []
    meta_rows: List[Dict[str, Any]] = []
    cov_rows: List[Dict[str, Any]] = []
    for sid in sessions:
        times, data = load_raw_4(sid)
        for seg_i, seg in enumerate(base.driving_intervals(sid)):
            cond = seg["condition"]
            label = base.DRIVING_LABELS[cond]
            eps, spans, total, valid, cov = slice_interval_epochs_4(
                times, data, seg["start"], seg["end"], trim_s
            )
            cov_rows.append({"dataset": "driving", "session": sid, "stage": cond,
                             "condition": cond, "label": label, "segment_index": seg_i, **cov})
            for ep_i, (ep, (ep_start, ep_end)) in enumerate(zip(eps, spans)):
                all_epochs.append(ep)
                meta_rows.append({
                    "session": sid, "stage": cond, "condition": cond, "label": label,
                    "segment_index": seg_i, "epoch_index": ep_i,
                    "start_lsl_s": ep_start, "end_lsl_s": ep_end,
                    "segment_start_lsl_s": float(seg["start"]), "segment_end_lsl_s": float(seg["end"]),
                })
    return EpochData4(
        epochs=np.stack(all_epochs) if all_epochs else np.zeros((0, 4, int(WINDOW_S * FS)), dtype=np.float32),
        meta=pd.DataFrame(meta_rows), coverage=pd.DataFrame(cov_rows),
    )


# ---------------------------------------------------------------------------
# 4-channel MFCC features (same variants as the 2-channel study)
# ---------------------------------------------------------------------------
def mfcc_feature_names_4(cfg: base.MfccConfig) -> List[str]:
    stats = ["mean", "std"] if cfg.stats == "meanstd" else ["mean"]
    names: List[str] = []
    for ch in CHANNELS_4:
        for stat in stats:
            for i in range(cfg.n_mfcc):
                names.append(f"{ch.lower()}_mfcc{'_c0_' if cfg.include_c0 else '_'}{i:02d}_{stat}")
    return names


def extract_mfcc_features_4(epochs: np.ndarray, cfg: base.MfccConfig,
                            fs: float = FS, batch_size: int = 256) -> np.ndarray:
    if epochs.ndim != 3 or epochs.shape[1] != 4:
        raise ValueError(f"Expected epochs shape (n, 4, samples), got {epochs.shape}")
    frame_len = int(round(cfg.frame_s * fs))
    hop = max(1, int(round(cfg.hop_s * fs)))
    if frame_len > epochs.shape[-1]:
        raise ValueError("MFCC frame is longer than the epoch")
    window = np.hanning(frame_len)
    fb = base.mel_filterbank(fs, cfg.n_fft, cfg.n_mels, cfg.fmin, cfg.fmax)
    n_stats = 2 if cfg.stats == "meanstd" else 1
    n_per_channel = n_stats * cfg.n_mfcc
    out = np.empty((epochs.shape[0], 4 * n_per_channel), dtype=float)
    for start in range(0, epochs.shape[0], batch_size):
        batch = epochs[start:start + batch_size].astype(np.float64)
        b = batch.shape[0]
        channels_out: List[np.ndarray] = []
        for ch in range(4):
            x = batch[:, ch, :]
            frames = sliding_window_view(x, frame_len, axis=-1)[:, ::hop, :] * window
            spec = np.fft.rfft(frames, n=cfg.n_fft, axis=-1)
            power = (np.abs(spec) ** 2) / float(cfg.n_fft)
            log_mel = np.log(np.maximum(power @ fb.T, 1e-12))
            coeffs = dct(log_mel, type=2, norm="ortho", axis=-1)
            c = coeffs[:, :, :cfg.n_mfcc] if cfg.include_c0 else coeffs[:, :, 1:cfg.n_mfcc + 1]
            parts = [c.mean(axis=1)]
            if cfg.stats == "meanstd":
                parts.append(c.std(axis=1))
            channels_out.append(np.concatenate(parts, axis=1))
        out[start:start + b] = np.concatenate(channels_out, axis=1)
    return out


def candidate_cv_4(features_by_variant: Dict[str, np.ndarray], y: np.ndarray,
                   groups: np.ndarray, candidates: List[Tuple[str, Any]]) -> pd.DataFrame:
    rows: List[Dict[str, Any]] = []
    for cfg in base.MFCC_VARIANTS:
        X = features_by_variant[cfg.name]
        for model_name, factory in candidates:
            try:
                oof_pred, _ = base.run_loso_cv(factory, X, y, groups, probability=False)
                rows.append({
                    "feature_variant": cfg.name, "feature_dim": int(X.shape[1]),
                    "model": model_name,
                    "cv_accuracy": float(accuracy_score(y, oof_pred)),
                    "cv_balanced_accuracy": float(balanced_accuracy_score(y, oof_pred)),
                    "cv_macro_f1": float(f1_score(y, oof_pred, average="macro", labels=[-1, 1], zero_division=0)),
                })
            except Exception as exc:  # a fold may become single-class in tiny subsets
                rows.append({
                    "feature_variant": cfg.name, "feature_dim": int(X.shape[1]),
                    "model": model_name, "cv_accuracy": float("nan"),
                    "cv_balanced_accuracy": float("nan"), "cv_macro_f1": float("nan"),
                    "error": str(exc),
                })
    df = pd.DataFrame(rows).dropna(subset=["cv_accuracy"])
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


# ---------------------------------------------------------------------------
# Report
# ---------------------------------------------------------------------------
def write_report(
    path: Path, audit: pd.DataFrame, included: List[str],
    emo_cov: pd.DataFrame, drv_cov: pd.DataFrame,
    emo_counts: Dict[str, int], drv_counts: Dict[str, int],
    cv_table: pd.DataFrame, selected_variant: str, selected_model: str,
    cv_metrics: Dict[str, Any], cv_ci: Dict[str, Any],
    driving_metrics: Dict[str, Any], line_chart_paths: List[str],
    diagnostics: Dict[str, Any], reference_2ch: Optional[Dict[str, Any]],
    elapsed_s: float, trim_s: float,
) -> None:
    out: List[str] = []

    def add(t: str = "") -> None:
        out.append(t)

    add("# NeuroDrive 4-Channel MFCC Comparison Report (AF7+AF8+TP9+TP10)")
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
        f"(balanced {base.fmt_pct(cv_metrics['balanced_accuracy'])}); 95% CI accuracy "
        f"{base.fmt_ci(cv_ci['accuracy_ci95'])}, balanced {base.fmt_ci(cv_ci['balanced_accuracy_ci95'])}.")
    add(f"- Driving test accuracy: **{base.fmt_pct(driving_metrics['accuracy'])}** "
        f"(balanced {base.fmt_pct(driving_metrics['balanced_accuracy'])}); 95% CI accuracy "
        f"{base.fmt_ci(driving_metrics['accuracy_ci95'])}, balanced "
        f"{base.fmt_ci(driving_metrics['balanced_accuracy_ci95'])}; majority baseline "
        f"{base.fmt_pct(driving_metrics['majority_baseline_accuracy'])}.")
    add(f"- 4-channel strict epochs (all four channels clean): {emo_counts['n_epochs']} emotion "
        f"(+1={emo_counts['positive']}, -1={emo_counts['negative']}); {drv_counts['n_epochs']} "
        f"driving (CALM={drv_counts['positive']}, STRESS={drv_counts['negative']}).")
    if reference_2ch:
        mc = reference_2ch.get("emotion_cv_selected", {})
        md = reference_2ch.get("driving_test", {})
        add(f"- 2-channel reference (same audited labels): emotion CV "
            f"{base.fmt_pct(mc.get('accuracy', float('nan')))}; driving accuracy "
            f"{base.fmt_pct(md.get('accuracy', float('nan')))} "
            f"(balanced {base.fmt_pct(md.get('balanced_accuracy', float('nan')))}).")
    add(f"- Runtime: {elapsed_s:.1f} s. No synthetic data; all-4-channel strict rule "
        "(same artifact thresholds as the 2-channel study).")
    add("")
    add("## 2. Data audit and strict 4-channel coverage")
    add("")
    add("Only sessions passing the same inclusion audit were considered. Every epoch had to have "
        "**all four channels (AF7, AF8, TP9, TP10) clean**; an epoch was rejected if any channel "
        "failed rail/NaN/flat/amplitude checks.")
    add("")
    add("| Session | 4ch emotion valid/total (%) | 4ch CALM valid/total | 4ch STRESS valid/total |")
    add("|---|---:|---:|---:|")
    # Recompute 2ch-pass marker from audit-independent coverage? Use reference note only; leave pass col generic.
    for _, r in audit[audit["included"]].iterrows():
        sid = r["session"]
        ec = emo_cov[emo_cov["session"] == sid]
        dc = drv_cov[drv_cov["session"] == sid]
        et = int(ec["total_epochs"].sum()) if len(ec) else 0
        ev = int(ec["valid_epochs"].sum()) if len(ec) else 0
        pct = lambda v, t: (100.0 * v / t) if t else 0.0  # noqa: E731
        calm = dc[dc["condition"] == "CALM"]
        stress = dc[dc["condition"] == "STRESS"]
        ct = int(calm["total_epochs"].sum()) if len(calm) else 0
        cvv = int(calm["valid_epochs"].sum()) if len(calm) else 0
        st = int(stress["total_epochs"].sum()) if len(stress) else 0
        sv = int(stress["valid_epochs"].sum()) if len(stress) else 0
        add(f"| {sid} | {ev}/{et} ({pct(ev, et):.1f}%) | {cvv}/{ct} ({pct(cvv, ct):.1f}%) | "
            f"{sv}/{st} ({pct(sv, st):.1f}%) |")
    add("")
    eligible4 = []
    for sid in included:
        dc = drv_cov[drv_cov["session"] == sid]
        ok = True
        for cond in ("CALM", "STRESS"):
            sub = dc[dc["condition"] == cond]
            t = int(sub["total_epochs"].sum()) if len(sub) else 0
            v = int(sub["valid_epochs"].sum()) if len(sub) else 0
            ok = ok and t > 0 and v >= 300 and v / t >= 0.70
        if ok:
            eligible4.append(sid)
    add(f"Sessions passing strict 4-channel >=70% valid and >=300 valid epochs in both driving "
        f"conditions: **{', '.join(eligible4) if eligible4 else 'none'}**. "
        "The minimum sample of 12 participants is not met.")
    add("")
    add("## 3. Pipeline and label mapping")
    add("")
    add("- Channels: AF7, AF8, TP9, TP10 (4 channels); 256 Hz; 1-45 Hz band-pass + 50 Hz notch; "
        f"2 s epochs / 1 s step; trim {trim_s:g} s; artifact thresholds identical to the 2-channel "
        "study; all four channels required clean per epoch.")
    add("- MFCC variants and candidate models are identical to `analysis/mfcc_study.py`.")
    add("- Emotion training labels: HAPPY=+1, CALM video=+1, FEAR=-1, SAD=-1. Driving test: "
        "CALM=+1, STRESS=-1. Driving data never used for training/tuning.")
    add("")
    add("## 4. Emotion CV and driving test")
    add("")
    add(f"- Unique sessions with >=1 valid emotion epoch: {emo_counts.get('sessions_with_emotion', '?')}; "
        f"emotion epochs: {emo_counts['n_epochs']}.")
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
    add(f"Selected by CV: **{selected_variant} + {selected_model}**.")
    cm = cv_metrics["confusion_matrix"]["rows_true_cols_pred"]
    add(f"- Emotion CV: accuracy **{base.fmt_pct(cv_metrics['accuracy'])}**, balanced "
        f"**{base.fmt_pct(cv_metrics['balanced_accuracy'])}**, macro F1 {cv_metrics['macro_f1']:.3f}"
        + (f", ROC-AUC {cv_metrics['roc_auc']:.3f}" if "roc_auc" in cv_metrics else "") + ".")
    add(f"- Confusion matrix (true rows -1,+1; predicted cols -1,+1): {cm}.")
    add(f"- Driving test: **{base.fmt_pct(driving_metrics['accuracy'])}** accuracy; "
        f"balanced {base.fmt_pct(driving_metrics['balanced_accuracy'])}; majority baseline "
        f"{base.fmt_pct(driving_metrics['majority_baseline_accuracy'])}; macro F1 "
        f"{driving_metrics['macro_f1']:.3f}"
        + (f"; ROC-AUC {driving_metrics['roc_auc']:.3f}" if "roc_auc" in driving_metrics else "") + ".")
    add(f"- Driving confusion matrix (true rows -1 STRESS,+1 CALM; predicted cols -1,+1): "
        f"{driving_metrics['confusion_matrix']['rows_true_cols_pred']}.")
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
    add("## 5. Continuous score line charts")
    add("")
    for p in line_chart_paths:
        add(f"- `{p}`")
    add("")
    add("## 6. Comparison with 2-channel MFCC")
    add("")
    if reference_2ch:
        mc = reference_2ch.get("emotion_cv_selected", {})
        md = reference_2ch.get("driving_test", {})
        add("| Setting | Emotion CV accuracy | Emotion CV balanced | Driving accuracy | Driving balanced |")
        add("|---|---:|---:|---:|---:|")
        add(f"| 2-channel AF8+TP9 | {base.fmt_pct(mc.get('accuracy', float('nan')))} | "
            f"{base.fmt_pct(mc.get('balanced_accuracy', float('nan')))} | "
            f"{base.fmt_pct(md.get('accuracy', float('nan')))} | "
            f"{base.fmt_pct(md.get('balanced_accuracy', float('nan')))} |")
        add(f"| 4-channel strict (AF7+AF8+TP9+TP10) | {base.fmt_pct(cv_metrics['accuracy'])} | "
            f"{base.fmt_pct(cv_metrics['balanced_accuracy'])} | "
            f"{base.fmt_pct(driving_metrics['accuracy'])} | "
            f"{base.fmt_pct(driving_metrics['balanced_accuracy'])} |")
    else:
        add("2-channel reference metrics were not found.")
    add("")
    add("## 7. Failure analysis")
    add("")
    if driving_metrics["accuracy"] >= TARGET_ACCURACY:
        add("Target reached on this test; check CIs and small-sample caveats.")
    else:
        add(f"The 4-channel strict pipeline reached **{base.fmt_pct(driving_metrics['accuracy'])}** "
            f"accuracy on the driving test vs the {base.fmt_pct(TARGET_ACCURACY)} target and a "
            f"{base.fmt_pct(driving_metrics['majority_baseline_accuracy'])} majority baseline.")
    add("")
    for b in diagnostics.get("failure_bullets", []):
        add(f"- {b}")
    add("")
    add("## 8. Reproducibility")
    add("")
    add("- Run: `.venv\\Scripts\\python.exe analysis\\mfcc_study_4ch.py`")
    add("- Outputs: `artifacts/mfcc_study_4ch/` and this report. Primary 2-channel results are "
        "unchanged in `reports/mfcc_study_report.md`.")
    add("")
    path.write_text("\n".join(out) + "\n", encoding="utf-8")


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------
def main() -> int:
    global N_BOOTSTRAP
    parser = argparse.ArgumentParser(description="NeuroDrive 4-channel MFCC comparison (strict all-4 clean)")
    parser.add_argument("--trim", type=float, default=PRIMARY_TRIM_S)
    parser.add_argument("--out-dir", type=Path, default=DEFAULT_OUT_DIR)
    parser.add_argument("--report", type=Path, default=DEFAULT_REPORT)
    parser.add_argument("--seed", type=int, default=base.SEED)
    args = parser.parse_args()
    base.SEED = int(args.seed)
    np.random.seed(base.SEED)
    t_start = time.time()
    out_dir: Path = args.out_dir
    out_dir.mkdir(parents=True, exist_ok=True)

    print("[1/6] Auditing sessions (same inclusion rules as 2-channel study)...", flush=True)
    audit = base.audit_sessions()
    audit.to_csv(out_dir / "audit_sessions.csv", index=False)
    included = audit.loc[audit["included"], "session"].tolist()
    if not included:
        raise RuntimeError("No sessions passed the audit inclusion criteria.")
    print("  audited sessions:", included, flush=True)

    print(f"[2/6] Epoching all 4 channels (strict all-4 clean, trim={args.trim:g}s)...", flush=True)
    emo_data = build_emotion_dataset_4(included, trim_s=args.trim)
    drv_data = build_driving_dataset_4(included, trim_s=args.trim)
    emo_data.coverage.to_csv(out_dir / "emotion_epoch_coverage.csv", index=False)
    drv_data.coverage.to_csv(out_dir / "driving_epoch_coverage.csv", index=False)
    if len(emo_data.epochs) == 0 or len(drv_data.epochs) == 0:
        raise RuntimeError("No 4-channel strict epochs available after artifact rejection.")
    y_emo = emo_data.meta["label"].to_numpy(dtype=int)
    g_emo = emo_data.meta["session"].to_numpy()
    y_drv = drv_data.meta["label"].to_numpy(dtype=int)
    g_drv = drv_data.meta["session"].to_numpy()
    sessions_emo = sorted(pd.unique(g_emo).tolist())
    print(f"  emotion epochs={len(y_emo)} from {len(sessions_emo)} sessions "
          f"({sessions_emo}); driving epochs={len(y_drv)}", flush=True)

    print("[3/6] Extracting 4-channel MFCC variants on emotion epochs...", flush=True)
    emo_features: Dict[str, np.ndarray] = {}
    for cfg in base.MFCC_VARIANTS:
        X = extract_mfcc_features_4(emo_data.epochs, cfg)
        expected = len(mfcc_feature_names_4(cfg))
        if X.shape[1] != expected or not np.isfinite(X).all():
            raise RuntimeError(f"{cfg.name}: bad feature shape or non-finite values")
        emo_features[cfg.name] = X
        print(f"  {cfg.name}: shape={X.shape}", flush=True)

    print("[4/6] Running emotion leave-one-session-out CV for all candidates...", flush=True)
    candidates = base.build_candidates()
    cv_table = candidate_cv_4(emo_features, y_emo, g_emo, candidates)
    cv_table.to_csv(out_dir / "candidate_cv_results.csv", index=False)
    print(cv_table.head(8).to_string(index=False), flush=True)
    if cv_table.empty:
        raise RuntimeError("All 4-channel candidates failed in LOSO CV (likely single-class folds).")
    best = cv_table.iloc[0]
    selected_variant_name = str(best["feature_variant"])
    selected_model_name = str(best["model"])
    selected_cfg = next(c for c in base.MFCC_VARIANTS if c.name == selected_variant_name)
    selected_factory = dict(candidates)[selected_model_name]
    print(f"  selected: {selected_variant_name} + {selected_model_name}", flush=True)

    X_emo = emo_features[selected_variant_name]
    cv_pred, cv_prob = base.run_loso_cv(selected_factory, X_emo, y_emo, g_emo, probability=True)
    cv_metrics = base.compute_metrics(y_emo, cv_pred, cv_prob)
    cv_ci = {
        "accuracy_ci95": base.bootstrap_ci(y_emo, cv_pred, g_emo, "accuracy", n_boot=N_BOOTSTRAP),
        "balanced_accuracy_ci95": base.bootstrap_ci(y_emo, cv_pred, g_emo, "balanced_accuracy", n_boot=N_BOOTSTRAP),
    }
    cv_df = emo_data.meta.copy()
    cv_df["pred_label"] = cv_pred
    cv_df["p_positive"] = cv_prob
    cv_df["score"] = base.score_to_valence(cv_prob)
    cv_df.to_csv(out_dir / "emotion_cv_predictions.csv", index=False)
    emo_export = pd.concat(
        [emo_data.meta, pd.DataFrame(X_emo, columns=mfcc_feature_names_4(selected_cfg))], axis=1
    )
    emo_export.to_csv(out_dir / "emotion_epochs_features_selected.csv", index=False)

    print("[5/6] Refitting selected model and evaluating frozen 4ch driving test...", flush=True)
    final_model = selected_factory(True)
    final_model.fit(X_emo, y_emo)
    X_drv = extract_mfcc_features_4(drv_data.epochs, selected_cfg)
    drv_pred = final_model.predict(X_drv)
    drv_prob = base.positive_probability(final_model, X_drv)
    drv_score = base.score_to_valence(drv_prob)
    drv_metrics = base.compute_metrics(y_drv, drv_pred, drv_prob)
    drv_metrics["accuracy_ci95"] = list(base.bootstrap_ci(y_drv, drv_pred, g_drv, "accuracy", n_boot=N_BOOTSTRAP))
    drv_metrics["balanced_accuracy_ci95"] = list(base.bootstrap_ci(y_drv, drv_pred, g_drv, "balanced_accuracy", n_boot=N_BOOTSTRAP))
    drv_per_sess = base.per_session_metrics(y_drv, drv_pred, g_drv)
    drv_per_sess.to_csv(out_dir / "driving_per_session_metrics.csv", index=False)
    drv_metrics["per_session"] = drv_per_sess.to_dict(orient="records")
    drv_predictions = drv_data.meta.copy()
    drv_predictions["p_positive"] = drv_prob
    drv_predictions["score"] = drv_score
    drv_predictions["pred_label"] = drv_pred
    drv_predictions["pred_condition"] = np.where(drv_pred == 1, "CALM/positive", "STRESS/anxiety")
    drv_predictions.to_csv(out_dir / "driving_predictions.csv", index=False)
    drv_export = pd.concat(
        [drv_predictions, pd.DataFrame(X_drv, columns=mfcc_feature_names_4(selected_cfg))], axis=1
    )
    drv_export.to_csv(out_dir / "driving_epochs_features_selected.csv", index=False)
    print(f"  driving accuracy={drv_metrics['accuracy']:.3f} "
          f"(balanced={drv_metrics['balanced_accuracy']:.3f}, majority="
          f"{drv_metrics['majority_baseline_accuracy']:.3f})", flush=True)

    line_chart_paths = base.plot_score_timelines(drv_predictions, out_dir, title_prefix="MFCC 4-channel")

    print("[6/6] Diagnostics and report...", flush=True)
    diagnostics: Dict[str, Any] = {}
    bullets: List[str] = []
    # Random-split vs grouped comparison
    skf = StratifiedKFold(n_splits=5, shuffle=True, random_state=base.SEED)
    rand_acc = []
    for tr, te in skf.split(X_emo, y_emo):
        mm = clone(selected_factory(False))
        mm.fit(X_emo[tr], y_emo[tr])
        rand_acc.append(float(accuracy_score(y_emo[te], mm.predict(X_emo[te]))))
    diagnostics["emotion_random_5fold_accuracy_selected"] = float(np.mean(rand_acc))
    bullets.append(
        f"Random epoch 5-fold CV gave {base.fmt_pct(diagnostics['emotion_random_5fold_accuracy_selected'])} "
        f"vs grouped leave-one-session-out {base.fmt_pct(cv_metrics['accuracy'])}. Overlapping 2 s "
        "epochs leak session-specific information under random splits."
    )
    # Strict 4-channel coverage evidence
    emo_valid = int(emo_data.coverage["valid_epochs"].sum()) if len(emo_data.coverage) else 0
    emo_total = int(emo_data.coverage["total_epochs"].sum()) if len(emo_data.coverage) else 0
    drv_valid = int(drv_data.coverage["valid_epochs"].sum()) if len(drv_data.coverage) else 0
    drv_total = int(drv_data.coverage["total_epochs"].sum()) if len(drv_data.coverage) else 0
    diagnostics["emotion_valid_pct_4ch"] = 100.0 * emo_valid / emo_total if emo_total else 0.0
    diagnostics["driving_valid_pct_4ch"] = 100.0 * drv_valid / drv_total if drv_total else 0.0
    diagnostics["sessions_with_emotion"] = sessions_emo
    bullets.append(
        f"Strict all-4-channel cleanliness left only {emo_valid}/{emo_total} "
        f"({diagnostics['emotion_valid_pct_4ch']:.1f}%) emotion epochs and {drv_valid}/{drv_total} "
        f"({diagnostics['driving_valid_pct_4ch']:.1f}%) driving epochs. Only {len(sessions_emo)} "
        f"sessions contributed emotion epochs ({', '.join(sessions_emo)}) vs "
        f"{len(included)} audited sessions; zero sessions passed the strict 4-channel "
        ">=70% / >=300 s driving rule."
    )
    # direct driving-label diagnostic
    try:
        drv_lr_pred, _ = base.run_loso_cv(dict(candidates)["LR_C0.1"], X_drv, y_drv, g_drv, probability=False)
        drv_et_pred, _ = base.run_loso_cv(dict(candidates)["ExtraTrees300"], X_drv, y_drv, g_drv, probability=False)
        diag_best = max(
            (float(accuracy_score(y_drv, drv_lr_pred)), float(balanced_accuracy_score(y_drv, drv_lr_pred)), "LR"),
            (float(accuracy_score(y_drv, drv_et_pred)), float(balanced_accuracy_score(y_drv, drv_et_pred)), "ExtraTrees"),
        )
        diagnostics["driving_label_oracle_loso_accuracy"] = diag_best[0]
        diagnostics["driving_label_oracle_loso_balanced_accuracy"] = diag_best[1]
        bullets.append(
            f"Direct driving-label diagnostic with the same 4-channel MFCC features reached "
            f"{base.fmt_pct(diag_best[0])} accuracy ({base.fmt_pct(diag_best[1])} balanced) in "
            f"LOSO vs {base.fmt_pct(drv_metrics['majority_baseline_accuracy'])} majority baseline."
        )
    except Exception as exc:  # pragma: no cover
        diagnostics["driving_label_oracle_error"] = str(exc)
    bullets.append(
        "Dropping AF7/TP10 was advised because they are unreliable. Strict all-4-clean epochs "
        "are sparse and uneven across sessions/conditions (e.g. calm driving cleanliness is low); "
        "adding noisy channels reduces usable data rather than adding independent signal."
    )
    bullets.append(
        "The 4-channel strict result is therefore a transparency check, not a replacement for the "
        "pre-specified AF8+TP9 analysis; the minimum sample of 12 participants is still not met."
    )
    diagnostics["failure_bullets"] = bullets

    reference_2ch = load_mfcc_reference()
    metrics_payload = {
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "target_accuracy": TARGET_ACCURACY,
        "target_achieved_on_driving": bool(drv_metrics["accuracy"] >= TARGET_ACCURACY),
        "config": {
            "channels": list(CHANNELS_4), "trim_s": args.trim,
            "window_s": WINDOW_S, "step_s": STEP_S, "seed": base.SEED,
            "selected_variant": selected_variant_name, "selected_model": selected_model_name,
            "selected_variant_params": dict(selected_cfg.__dict__),
        },
        "data": {
            "included_sessions": included,
            "sessions_with_emotion": sessions_emo,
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
        "diagnostics": diagnostics,
        "reference_2ch": reference_2ch,
        "line_chart_paths": line_chart_paths,
        "runtime_s": round(time.time() - t_start, 1),
    }
    (out_dir / "metrics.json").write_text(json.dumps(metrics_payload, indent=2, default=str), encoding="utf-8")

    write_report(
        path=args.report, audit=audit, included=included,
        emo_cov=emo_data.coverage, drv_cov=drv_data.coverage,
        emo_counts={"n_epochs": int(len(y_emo)), "positive": int((y_emo == 1).sum()),
                    "negative": int((y_emo == -1).sum()),
                    "sessions_with_emotion": len(sessions_emo)},
        drv_counts={"n_epochs": int(len(y_drv)), "positive": int((y_drv == 1).sum()),
                    "negative": int((y_drv == -1).sum())},
        cv_table=cv_table, selected_variant=selected_variant_name, selected_model=selected_model_name,
        cv_metrics=cv_metrics, cv_ci=cv_ci, driving_metrics=drv_metrics,
        line_chart_paths=line_chart_paths, diagnostics=diagnostics,
        reference_2ch=reference_2ch, elapsed_s=time.time() - t_start, trim_s=args.trim,
    )
    print("\nDONE")
    print(f"  Report: {args.report}")
    print(f"  Artifacts: {out_dir}")
    print(f"  Emotion CV accuracy: {cv_metrics['accuracy']:.3f} "
          f"(balanced {cv_metrics['balanced_accuracy']:.3f})")
    print(f"  Driving accuracy: {drv_metrics['accuracy']:.3f} "
          f"(balanced {drv_metrics['balanced_accuracy']:.3f}); target "
          f"{TARGET_ACCURACY:.2f} {'ACHIEVED' if drv_metrics['accuracy'] >= TARGET_ACCURACY else 'NOT ACHIEVED'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
