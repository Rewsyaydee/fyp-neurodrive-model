#!/usr/bin/env python3
"""External emotion-data study and combined training experiment.

Uses anonymised external CSVs produced by ``analysis/external_eeg_ingest.py``
(emotion stages only: HAPPY/CALM=+1, FEAR/SAD=-1) plus the local NeuroDrive
emotion and driving data.

Three tracks per feature family (qEEG, MFCC, wavelet):
  1. external-only emotion LOSO CV (participant-grouped);
  2. combined external+local emotion LOSO CV, then the selected model is frozen
     and evaluated on the local NeuroDrive driving test;
  3. local-only baseline numbers are read from the separate reports.

Driving data is never used for model/variant selection. External data has no
driving segments and is never added to the driving test set.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import Any, Callable, Dict, List, Sequence, Tuple

import matplotlib

matplotlib.use("Agg")
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from analysis import mfcc_study as base  # noqa: E402
from analysis import qeeg_study as qeeg  # noqa: E402
from analysis import wavelet_study as wavelet  # noqa: E402

DEFAULT_OUT = ROOT / "artifacts" / "external_study"
DEFAULT_REPORT = ROOT / "reports" / "external_study_report.md"
EXTERNAL_RAW = ROOT / "data" / "external" / "raw"
EXTERNAL_AUDIT = ROOT / "reports" / "external_eeg_audit.csv"

EMOTION_STAGES = {
    "emotion_happy": "+1",
    "emotion_calm": "+1",
    "emotion_fear": "-1",
    "emotion_sad": "-1",
}


def external_emotion_ids(audit_path: Path = EXTERNAL_AUDIT) -> List[str]:
    frame = pd.read_csv(audit_path)
    cols = {c.lower(): c for c in frame.columns}
    mask = frame[cols["emotion_complete"]].astype(str).str.lower().isin({"true", "1", "yes"})
    return sorted(frame.loc[mask, cols["external_id"]].astype(str).tolist())


def build_external_emotion_dataset(
    ids: Sequence[str],
    *,
    raw_dir: Path = EXTERNAL_RAW,
    trim_s: float = base.PRIMARY_TRIM_S,
    cap_s: float = 60.0,
    artifact_ptp_uv: float = 100.0,
) -> base.EpochData:
    all_epochs: List[np.ndarray] = []
    meta_rows: List[Dict[str, Any]] = []
    coverage_rows: List[Dict[str, Any]] = []
    for ext_id in ids:
        for stage, _sign in EMOTION_STAGES.items():
            path = raw_dir / ext_id / f"{ext_id}_{stage}.csv"
            if not path.exists():
                continue
            df = pd.read_csv(path, usecols=["lsl_time_s", "af8", "tp9"])
            for col in ("lsl_time_s", "af8", "tp9"):
                df[col] = pd.to_numeric(df[col], errors="coerce")
            df = df.dropna().sort_values("lsl_time_s")
            if len(df) < 100:
                continue
            times = df["lsl_time_s"].to_numpy(dtype=float)
            data = df[["af8", "tp9"]].to_numpy(dtype=float).T
            label = base.EMOTION_LABELS[stage.replace("emotion_", "").upper()]
            seg_end = min(float(times[-1]), float(cap_s)) if cap_s > 0 else float(times[-1])
            old_ptp = base.ARTIFACT_AMPLITUDE_PTP_UV
            base.ARTIFACT_AMPLITUDE_PTP_UV = float(artifact_ptp_uv)
            try:
                eps, spans, total, valid, cov = base.slice_interval_epochs(
                    times, data, 0.0, seg_end, trim_s=trim_s
                )
            finally:
                base.ARTIFACT_AMPLITUDE_PTP_UV = old_ptp
            coverage_rows.append({
                "dataset": "external_emotion",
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
    return base.EpochData(
        epochs=np.stack(all_epochs) if all_epochs else np.zeros((0, 2, int(base.WINDOW_S * base.FS)), dtype=np.float32),
        meta=pd.DataFrame(meta_rows),
        coverage=pd.DataFrame(coverage_rows),
    )


def combine_epochs(parts: Sequence[base.EpochData]) -> base.EpochData:
    epochs = np.concatenate([part.epochs for part in parts], axis=0)
    meta = pd.concat([part.meta for part in parts], ignore_index=True)
    coverage = pd.concat([part.coverage for part in parts], ignore_index=True)
    return base.EpochData(epochs=epochs, meta=meta, coverage=coverage)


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
                "cv_accuracy": float(base.accuracy_score(y, oof_pred)),
                "cv_balanced_accuracy": float(base.balanced_accuracy_score(y, oof_pred)),
                "cv_macro_f1": float(base.f1_score(y, oof_pred, average="macro", labels=[-1, 1], zero_division=0)),
            })
    df = pd.DataFrame(rows)
    return df.sort_values(
        ["cv_balanced_accuracy", "cv_accuracy", "model", "feature_variant"],
        ascending=[False, False, True, True],
    ).reset_index(drop=True)


def evaluate_cv(
    X: np.ndarray,
    y: np.ndarray,
    groups: np.ndarray,
    factory: Callable[[bool], Any],
) -> Tuple[Dict[str, Any], Dict[str, Any], pd.DataFrame]:
    pred, prob = base.run_loso_cv(factory, X, y, groups, probability=True)
    metrics = base.compute_metrics(y, pred, prob)
    ci = {
        "accuracy_ci95": list(base.bootstrap_ci(y, pred, groups, "accuracy")),
        "balanced_accuracy_ci95": list(base.bootstrap_ci(y, pred, groups, "balanced_accuracy")),
    }
    per = base.per_session_metrics(y, pred, groups)
    metrics["per_session"] = per.to_dict(orient="records")
    df = pd.DataFrame({
        "session": groups,
        "label": y,
        "pred_label": pred,
        "p_positive": prob,
        "score": base.score_to_valence(prob),
    })
    return metrics, ci, df


def family_spec(family: str):
    if family == "qeeg":
        return (
            qeeg.QEEG_VARIANTS,
            [v.name for v in qeeg.QEEG_VARIANTS],
            lambda epochs, cfg: qeeg.extract_qeeg_features(epochs, cfg),
            qeeg.qeeg_feature_names,
        )
    if family == "mfcc":
        return (
            base.MFCC_VARIANTS,
            [v.name for v in base.MFCC_VARIANTS],
            lambda epochs, cfg: base.extract_mfcc_features(epochs, cfg),
            base.mfcc_feature_names,
        )
    if family == "wavelet":
        return (
            wavelet.WAVELET_VARIANTS,
            [v.name for v in wavelet.WAVELET_VARIANTS],
            lambda epochs, cfg: wavelet.extract_wavelet_features(epochs, cfg),
            wavelet.wavelet_feature_names,
        )
    raise ValueError(f"Unknown family: {family}")


def run_family(
    family: str,
    *,
    external_data: base.EpochData,
    ext_ids: Sequence[str],
    local_emo: base.EpochData,
    drv_data: base.EpochData,
    out_root: Path,
    trim_s: float,
    cap_s: float,
    external_ptp_uv: float = 100.0,
) -> Dict[str, Any]:
    out_dir = out_root / family
    out_dir.mkdir(parents=True, exist_ok=True)
    variants, variant_names, extract, name_fn = family_spec(family)
    candidates = base.build_candidates()
    n_ext = len(external_data.epochs)
    combined = combine_epochs([external_data, local_emo])
    y_all = combined.meta["label"].to_numpy(dtype=int)
    groups_all = combined.meta["session"].to_numpy()
    y_ext = external_data.meta["label"].to_numpy(dtype=int)
    groups_ext = external_data.meta["session"].to_numpy()

    print(f"[{family}] extracting features for {len(combined.epochs)} combined epochs "
          f"({n_ext} external + {len(local_emo.epochs)} local)...", flush=True)
    features_all: Dict[str, np.ndarray] = {}
    for cfg in variants:
        t0 = time.time()
        X = extract(combined.epochs, cfg)
        if X.shape[1] != len(name_fn(cfg)):
            raise RuntimeError(f"{cfg.name}: feature dimension mismatch")
        features_all[cfg.name] = np.asarray(X, dtype=float)
        print(f"  {cfg.name}: {X.shape} ({time.time() - t0:.1f}s)", flush=True)

    # External-only CV features = first n_ext rows.
    features_ext = {name: X[:n_ext] for name, X in features_all.items()}

    print(f"[{family}] external-only emotion LOSO CV...", flush=True)
    t0 = time.time()
    cv_ext = candidate_cv(features_ext, variant_names, y_ext, groups_ext, candidates)
    cv_ext.to_csv(out_dir / "external_candidate_cv_results.csv", index=False)
    best_ext = cv_ext.iloc[0]
    ext_var, ext_model = str(best_ext["feature_variant"]), str(best_ext["model"])
    ext_factory = dict(candidates)[ext_model]
    ext_metrics, ext_ci, ext_pred = evaluate_cv(features_ext[ext_var], y_ext, groups_ext, ext_factory)
    ext_pred.to_csv(out_dir / "external_cv_predictions.csv", index=False)
    print(f"  external-only selected {ext_var} + {ext_model}: "
          f"acc={ext_metrics['accuracy']:.3f} bal={ext_metrics['balanced_accuracy']:.3f} "
          f"({time.time() - t0:.0f}s)", flush=True)

    print(f"[{family}] combined emotion LOSO CV...", flush=True)
    t0 = time.time()
    cv_all = candidate_cv(features_all, variant_names, y_all, groups_all, candidates)
    cv_all.to_csv(out_dir / "combined_candidate_cv_results.csv", index=False)
    best_all = cv_all.iloc[0]
    all_var, all_model = str(best_all["feature_variant"]), str(best_all["model"])
    all_factory = dict(candidates)[all_model]
    all_metrics, all_ci, all_pred = evaluate_cv(features_all[all_var], y_all, groups_all, all_factory)
    all_pred.to_csv(out_dir / "combined_cv_predictions.csv", index=False)
    print(f"  combined selected {all_var} + {all_model}: "
          f"acc={all_metrics['accuracy']:.3f} bal={all_metrics['balanced_accuracy']:.3f} "
          f"({time.time() - t0:.0f}s)", flush=True)

    # Refit on all combined emotion epochs and evaluate the frozen local driving test.
    print(f"[{family}] evaluating frozen local driving test...", flush=True)
    selected_cfg = next(v for v in variants if v.name == all_var)
    final_model = all_factory(True)
    final_model.fit(features_all[all_var], y_all)
    X_drv = extract(drv_data.epochs, selected_cfg)
    y_drv = drv_data.meta["label"].to_numpy(dtype=int)
    g_drv = drv_data.meta["session"].to_numpy()
    drv_pred = final_model.predict(X_drv)
    drv_prob = base.positive_probability(final_model, X_drv)
    drv_metrics = base.compute_metrics(y_drv, drv_pred, drv_prob)
    drv_metrics["accuracy_ci95"] = list(base.bootstrap_ci(y_drv, drv_pred, g_drv, "accuracy"))
    drv_metrics["balanced_accuracy_ci95"] = list(base.bootstrap_ci(y_drv, drv_pred, g_drv, "balanced_accuracy"))
    drv_per = base.per_session_metrics(y_drv, drv_pred, g_drv)
    drv_per.to_csv(out_dir / "combined_driving_per_session_metrics.csv", index=False)
    drv_metrics["per_session"] = drv_per.to_dict(orient="records")
    drv_pred_df = drv_data.meta.copy()
    drv_pred_df["p_positive"] = drv_prob
    drv_pred_df["score"] = base.score_to_valence(drv_prob)
    drv_pred_df["pred_label"] = drv_pred
    drv_pred_df["pred_condition"] = np.where(drv_pred == 1, "CALM/positive", "STRESS/anxiety")
    drv_pred_df.to_csv(out_dir / "combined_driving_predictions.csv", index=False)
    charts = base.plot_score_timelines(
        drv_pred_df, out_dir, title_prefix=f"External-combined {family.upper()}"
    )
    print(f"  driving acc={drv_metrics['accuracy']:.3f} bal={drv_metrics['balanced_accuracy']:.3f} "
          f"majority={drv_metrics['majority_baseline_accuracy']:.3f}", flush=True)

    metrics = {
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "family": family,
        "protocol": {
            "trim_s": trim_s,
            "external_stage_cap_s": cap_s,
            "external_artifact_ptp_uv": external_ptp_uv,
            "local_artifact_ptp_uv": 100.0,
            "channels": ["AF8", "TP9"],
            "external_ids": list(ext_ids),
            "local_emotion_epochs": int(len(local_emo.epochs)),
            "external_emotion_epochs": int(n_ext),
            "combined_emotion_epochs": int(len(combined.epochs)),
            "driving_epochs": int(len(drv_data.epochs)),
        },
        "external_only": {
            "selected_variant": ext_var,
            "selected_model": ext_model,
            "cv": ext_metrics,
            "cv_ci95": ext_ci,
        },
        "combined": {
            "selected_variant": all_var,
            "selected_model": all_model,
            "emotion_cv": all_metrics,
            "emotion_cv_ci95": all_ci,
            "driving_test": drv_metrics,
            "target_80_reached": bool(drv_metrics["accuracy"] >= 0.80),
            "line_chart_paths": charts,
        },
    }
    (out_dir / "metrics.json").write_text(
        json.dumps(metrics, indent=2, default=str), encoding="utf-8"
    )
    # Save per-family compact summary CSV for comparison.
    pd.DataFrame([{
        "family": family,
        "external_ids_n": len(ext_ids),
        "external_epochs": n_ext,
        "local_emotion_epochs": int(len(local_emo.epochs)),
        "combined_emotion_epochs": int(len(combined.epochs)),
        "driving_epochs": int(len(drv_data.epochs)),
        "external_variant": ext_var,
        "external_model": ext_model,
        "external_cv_acc": ext_metrics["accuracy"],
        "external_cv_bal": ext_metrics["balanced_accuracy"],
        "combined_variant": all_var,
        "combined_model": all_model,
        "combined_emotion_cv_acc": all_metrics["accuracy"],
        "combined_emotion_cv_bal": all_metrics["balanced_accuracy"],
        "driving_acc": drv_metrics["accuracy"],
        "driving_bal": drv_metrics["balanced_accuracy"],
        "driving_majority": drv_metrics["majority_baseline_accuracy"],
        "driving_acc_ci_low": drv_metrics["accuracy_ci95"][0],
        "driving_acc_ci_high": drv_metrics["accuracy_ci95"][1],
        "target_80": bool(drv_metrics["accuracy"] >= 0.80),
    }]).to_csv(out_dir / "summary.csv", index=False)
    return metrics


def _pct(value: Any) -> str:
    try:
        return f"{float(value) * 100.0:.1f}%"
    except (TypeError, ValueError):
        return "—"


def _ci(ci: Any) -> str:
    try:
        return f"{float(ci[0]) * 100.0:.1f}–{float(ci[1]) * 100.0:.1f}%"
    except (TypeError, ValueError, IndexError):
        return "—"


def write_report(path: Path, results: Dict[str, Any], args: argparse.Namespace) -> None:
    local_metrics: Dict[str, Dict[str, Any]] = {}
    for family, folder in (("qeeg", "qeeg_study"), ("mfcc", "mfcc_study"), ("wavelet", "wavelet_study")):
        p = ROOT / "artifacts" / folder / "metrics.json"
        if p.exists():
            try:
                local_metrics[family] = json.loads(p.read_text(encoding="utf-8"))
            except Exception:
                pass
    lines: List[str] = []
    add = lines.append
    add("# External EEG Emotion Training & Combined Study Report")
    add("")
    add(f"Generated: {datetime.now().isoformat(timespec='seconds')}")
    add("")
    add("External archives were anonymised (EXT01–EXT31) and audited separately in "
        "`reports/external_eeg_audit_report.md`. This report uses only the external "
        "emotion stages (HAPPY/CALM=+1, FEAR/SAD=-1) as additional emotion training data. "
        "The external dataset has no calm-vs-stress driving segments, so the frozen local "
        "NeuroDrive driving test is unchanged and never used for model/variant selection.")
    add("")
    add("## Protocol")
    add("")
    add(f"- Channels: AF8 + TP9; 1–45 Hz band-pass + 50 Hz notch; trim {args.trim:g} s; "
        f"2 s epochs / 1 s step; external stage cap {args.cap:g} s.")
    add(f"- Local artifact amplitude threshold: 100 µV peak-to-peak. "
        f"External artifact amplitude threshold: **{args.external_ptp_uv:g} µV** "
        "(local and external epochs are each filtered with the same pipeline; external "
        "recordings are noisier).")
    add("- External labels: HAPPY=+1, CALM=+1, FEAR=-1, SAD=-1. Local driving test: CALM=+1, STRESS=-1.")
    add("- Model/variant selection: emotion leave-one-session-out CV only; driving test is untouched.")
    add("- Questionnaires from the external dataset (DASS-21/concentration) are not used as features or labels.")
    add("")
    add("## Summary comparison")
    add("")
    add("| Feature family | Track | Selected variant + model | Emotion epochs | Emotion CV acc (bal) | Emotion 95% CI | Driving acc (bal) | Driving 95% CI | Majority | 80%? |")
    add("|---|---|---|---:|---:|---|---:|---|---:|---|")
    for family in ("qeeg", "mfcc", "wavelet"):
        if family not in results:
            continue
        res = results[family]
        proto = res["protocol"]
        local = local_metrics.get(family)
        if local:
            lcv = local["emotion_cv_selected"]
            ldrv = local["driving_test"]
            add(f"| {family} | local-only | `{local['config'].get('selected_variant')}` + "
                f"`{local['config'].get('selected_model')}` | "
                f"{local['data']['emotion_counts']['n_epochs']} | "
                f"{_pct(lcv['accuracy'])} ({_pct(lcv['balanced_accuracy'])}) | "
                f"{_ci(local['emotion_cv_ci95']['accuracy_ci95'])} | "
                f"{_pct(ldrv['accuracy'])} ({_pct(ldrv['balanced_accuracy'])}) | "
                f"{_ci(ldrv.get('accuracy_ci95'))} | {_pct(ldrv['majority_baseline_accuracy'])} | "
                f"{'YES' if ldrv['accuracy'] >= 0.8 else 'NO'} |")
        ext = res["external_only"]
        add(f"| {family} | external-only emotion | `{ext['selected_variant']}` + `{ext['selected_model']}` | "
            f"{proto['external_emotion_epochs']} | {_pct(ext['cv']['accuracy'])} ({_pct(ext['cv']['balanced_accuracy'])}) | "
            f"{_ci(ext['cv_ci95']['accuracy_ci95'])} | — | — | {_pct(ext['cv']['majority_baseline_accuracy'])} | — |")
        comb = res["combined"]
        add(f"| {family} | combined emotion training | `{comb['selected_variant']}` + `{comb['selected_model']}` | "
            f"{proto['combined_emotion_epochs']} | {_pct(comb['emotion_cv']['accuracy'])} "
            f"({_pct(comb['emotion_cv']['balanced_accuracy'])}) | "
            f"{_ci(comb['emotion_cv_ci95']['accuracy_ci95'])} | "
            f"{_pct(comb['driving_test']['accuracy'])} ({_pct(comb['driving_test']['balanced_accuracy'])}) | "
            f"{_ci(comb['driving_test'].get('accuracy_ci95'))} | "
            f"{_pct(comb['driving_test']['majority_baseline_accuracy'])} | "
            f"{'YES' if comb['target_80_reached'] else 'NO'} |")
    add("")
    add("## Data counts")
    add("")
    add("| Family | External IDs | External epochs | Local emotion epochs | Combined epochs | Driving test epochs |")
    add("|---|---:|---:|---:|---:|---:|")
    for family, res in results.items():
        p = res["protocol"]
        add(f"| {family} | {len(p['external_ids'])} | {p['external_emotion_epochs']} | "
            f"{p['local_emotion_epochs']} | {p['combined_emotion_epochs']} | {p['driving_epochs']} |")
    add("")
    add("## Interpretation")
    add("")
    add("- The external data adds emotion-video training epochs but no driving epochs. Driving results "
        "therefore test cross-dataset transfer from external/local emotion training to local calm-vs-stress driving.")
    add("- Only external participants/stages passing the configured artifact threshold contribute epochs. "
        "With the strict 100 µV external threshold, most external epochs are rejected because the classic "
        "Muse recordings contain large slow/line-noise excursions.")
    best_drive = max((r["combined"]["driving_test"]["accuracy"] for r in results.values()), default=float("nan"))
    add(f"- Best combined driving accuracy in this run: **{_pct(best_drive)}**; "
        f"80% target {'was reached' if best_drive >= 0.8 else 'was NOT reached'}. "
        "No driving-tuned threshold or post-hoc test selection was applied.")
    add("- External emotion CV is participant-grouped and should be treated as exploratory because the "
        "valid external epoch count is small after artifact rejection.")
    add("")
    add("## Output files")
    add("")
    try:
        out_rel = Path(args.out_dir).resolve().relative_to(ROOT).as_posix()
    except ValueError:
        out_rel = Path(args.out_dir).as_posix()
    add(f"- Artifacts: `{out_rel}/`")
    add("- `reports/external_eeg_audit_report.md` and `.csv`")
    add("")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(description="External emotion + combined training study")
    parser.add_argument("--families", nargs="+", default=["qeeg", "mfcc", "wavelet"],
                        choices=["qeeg", "mfcc", "wavelet"])
    parser.add_argument("--trim", type=float, default=base.PRIMARY_TRIM_S)
    parser.add_argument("--cap", type=float, default=60.0,
                        help="Cap each external emotion stage to this many seconds (0 = full)")
    parser.add_argument("--external-ptp-uv", type=float, default=100.0,
                        help="External-only epoch amplitude threshold in uV (local stays at 100)")
    parser.add_argument("--out-dir", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--report", type=Path, default=DEFAULT_REPORT)
    parser.add_argument("--seed", type=int, default=base.SEED)
    args = parser.parse_args()
    base.SEED = int(args.seed)
    np.random.seed(base.SEED)
    args.out_dir = (args.out_dir if args.out_dir.is_absolute() else (ROOT / args.out_dir)).resolve()
    args.report = (args.report if args.report.is_absolute() else (ROOT / args.report)).resolve()
    t_start = time.time()

    audit = base.audit_sessions()
    local_included = audit.loc[audit["included"], "session"].tolist()
    print("Local included:", local_included, flush=True)
    local_emo = base.build_emotion_dataset(local_included, trim_s=args.trim)
    drv_data = base.build_driving_dataset(local_included, trim_s=args.trim)
    ext_ids = external_emotion_ids()
    external_data = build_external_emotion_dataset(
        ext_ids, trim_s=args.trim, cap_s=args.cap, artifact_ptp_uv=args.external_ptp_uv
    )
    print(f"Local emotion={len(local_emo.epochs)}, external emotion={len(external_data.epochs)} "
          f"across {external_data.meta['session'].nunique()} external participants; "
          f"driving={len(drv_data.epochs)}", flush=True)
    if len(external_data.epochs) == 0:
        raise RuntimeError("No external emotion epochs were loaded.")

    args.out_dir.mkdir(parents=True, exist_ok=True)
    external_data.coverage.to_csv(args.out_dir / "external_emotion_epoch_coverage.csv", index=False)
    results: Dict[str, Any] = {}
    for family in args.families:
        results[family] = run_family(
            family,
            external_data=external_data,
            ext_ids=ext_ids,
            local_emo=local_emo,
            drv_data=drv_data,
            out_root=args.out_dir,
            trim_s=args.trim,
            cap_s=args.cap,
            external_ptp_uv=args.external_ptp_uv,
        )
    (args.out_dir / "metrics.json").write_text(
        json.dumps({"generated_at": datetime.now().isoformat(timespec="seconds"),
                    "families": results, "runtime_s": round(time.time() - t_start, 1)},
                   indent=2, default=str),
        encoding="utf-8",
    )
    write_report(args.report, results, args)
    print(f"Wrote {args.report}")
    print("DONE", args.out_dir, f"({time.time() - t_start:.0f}s)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
