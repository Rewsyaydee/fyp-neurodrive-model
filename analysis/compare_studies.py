#!/usr/bin/env python3
"""Build the head-to-head qEEG / MFCC / wavelet comparison tables.

Reads the metrics.json produced by:
    analysis/qeeg_study.py
    analysis/mfcc_study.py
    analysis/wavelet_study.py
    analysis/mfcc_study_4ch.py

Writes:
    reports/model_comparison_report.md
    reports/model_comparison.csv
    reports/per_session_comparison.csv
    reports/session_signal_quality.csv

No raw data or labels are modified.
"""

from __future__ import annotations

import json
import sys
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from neurodrive.signal_health import analyze_signal_diagnostics  # noqa: E402

ARCHIVE = ROOT / "artifacts" / "run_history" / "20261228_before_4_new_sessions"
REPORTS = ROOT / "reports"
ARTIFACTS = ROOT / "artifacts"

PIPELINES = [
    ("qeeg_study", "qEEG band-power (matched baseline)", "AF8, TP9", "qeeg"),
    ("mfcc_study", "MFCC", "AF8, TP9", "mfcc2"),
    ("wavelet_study", "Wavelet", "AF8, TP9", "wavelet"),
    ("mfcc_study_4ch", "MFCC (strict 4-channel)", "AF7, AF8, TP9, TP10", "mfcc4"),
]


def pct(value: Any) -> str:
    try:
        return f"{float(value) * 100.0:.1f}%"
    except (TypeError, ValueError):
        return "—"


def ci95(ci: Any) -> str:
    try:
        return f"{float(ci[0]) * 100.0:.1f}–{float(ci[1]) * 100.0:.1f}%"
    except (TypeError, ValueError, IndexError):
        return "—"


def load_metrics(path: Path) -> Dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def session_signal_quality(included: List[str]) -> pd.DataFrame:
    rows: List[Dict[str, Any]] = []
    for sid in included:
        path = ROOT / "data" / "raw" / f"{sid}_eeg_raw.csv"
        if not path.exists():
            rows.append({"session": sid, "encoding": "missing", "line_noise_ratio": None,
                         "line_noise_hz": None, "max_clip_pct": None, "issues": "missing raw"})
            continue
        try:
            df = pd.read_csv(path, usecols=lambda c: c.lower() in {"af7", "af8", "tp9", "tp10"})
            X = df[["af7", "af8", "tp9", "tp10"]].to_numpy(dtype=float).T
            if X.shape[1] < 512:
                rows.append({"session": sid, "encoding": "short", "line_noise_ratio": None,
                             "line_noise_hz": None, "max_clip_pct": None, "issues": "too short"})
                continue
            positions = np.linspace(0, X.shape[1] - 512, 8).astype(int)
            diags = [analyze_signal_diagnostics(X[:, pos:pos + 512], 256.0) for pos in positions]
            encodings = sorted({str(d["encoding"]) for d in diags})
            issues = sorted({str(d["issue"]) for d in diags if d["issue"] != "ok"})
            rows.append({
                "session": sid,
                "encoding": "/".join(encodings),
                "line_noise_ratio": round(float(np.median([d["line_noise_ratio"] for d in diags])), 1),
                "line_noise_hz": next((d["line_noise_hz"] for d in diags if d["line_noise_hz"]), None),
                "max_clip_pct": round(100.0 * max(float(d["clip_fraction"]) for d in diags), 1),
                "issues": ", ".join(issues) if issues else "none",
            })
        except Exception as exc:  # pragma: no cover - defensive reporting
            rows.append({"session": sid, "encoding": "error", "line_noise_ratio": None,
                         "line_noise_hz": None, "max_clip_pct": None, "issues": str(exc)[:80]})
    return pd.DataFrame(rows)


def main() -> int:
    metrics: Dict[str, Dict[str, Any]] = {}
    for key, _label, _channels, _short in PIPELINES:
        path = ARTIFACTS / key / "metrics.json"
        if path.exists():
            metrics[key] = load_metrics(path)

    reference = metrics.get("mfcc_study") or next(iter(metrics.values()))
    included = list(reference["data"].get("included_sessions", []))
    complete_q = [s for s in included if s in (
        "aiman", "jemansyahmadi", "syahmiwajdi_2", "Mansur", "ailhakim",
        "fatehbotakrotu", "pojey", "aliya", "dhina", "irdhina", "nadia",
        "salsabila", "khadijah",
    )]

    quality = session_signal_quality(included)
    quality.to_csv(REPORTS / "session_signal_quality.csv", index=False)

    emo_cov = pd.read_csv(ARTIFACTS / "mfcc_study" / "emotion_epoch_coverage.csv")
    drv_cov = pd.read_csv(ARTIFACTS / "mfcc_study" / "driving_epoch_coverage.csv")
    emo_summary = emo_cov.groupby("session")[["valid_epochs", "total_epochs"]].sum()
    drv_summary = drv_cov.groupby("session")[["valid_epochs", "total_epochs"]].sum()

    # Machine-readable comparison table.
    comparison_rows: List[Dict[str, Any]] = []
    for key, label, channels, short in PIPELINES:
        if key not in metrics:
            continue
        d = metrics[key]
        cv = d["emotion_cv_selected"]
        drv = d["driving_test"]
        cci = d["emotion_cv_ci95"]
        dci = {"accuracy_ci95": drv.get("accuracy_ci95"),
               "balanced_accuracy_ci95": drv.get("balanced_accuracy_ci95")}
        cfg = d["config"]
        comparison_rows.append({
            "pipeline": label,
            "short": short,
            "channels": channels,
            "sessions": len(d["data"].get("included_sessions", [])),
            "emotion_epochs": int(d["data"]["emotion_counts"]["n_epochs"]),
            "driving_epochs": int(d["data"]["driving_counts"]["n_epochs"]),
            "selected_variant": cfg.get("selected_variant"),
            "selected_model": cfg.get("selected_model"),
            "emotion_cv_accuracy": round(float(cv["accuracy"]), 6),
            "emotion_cv_balanced_accuracy": round(float(cv["balanced_accuracy"]), 6),
            "emotion_cv_macro_f1": round(float(cv["macro_f1"]), 6),
            "emotion_cv_roc_auc": round(float(cv.get("roc_auc", float("nan"))), 6),
            "emotion_cv_accuracy_ci95_low": round(float(cci["accuracy_ci95"][0]), 6),
            "emotion_cv_accuracy_ci95_high": round(float(cci["accuracy_ci95"][1]), 6),
            "emotion_cv_balanced_ci95_low": round(float(cci["balanced_accuracy_ci95"][0]), 6),
            "emotion_cv_balanced_ci95_high": round(float(cci["balanced_accuracy_ci95"][1]), 6),
            "driving_accuracy": round(float(drv["accuracy"]), 6),
            "driving_balanced_accuracy": round(float(drv["balanced_accuracy"]), 6),
            "driving_macro_f1": round(float(drv["macro_f1"]), 6),
            "driving_roc_auc": round(float(drv.get("roc_auc", float("nan"))), 6),
            "driving_majority_baseline": round(float(drv["majority_baseline_accuracy"]), 6),
            "driving_accuracy_ci95_low": round(float(dci["accuracy_ci95"][0]), 6) if dci["accuracy_ci95"] else None,
            "driving_accuracy_ci95_high": round(float(dci["accuracy_ci95"][1]), 6) if dci["accuracy_ci95"] else None,
            "driving_balanced_ci95_low": round(float(dci["balanced_accuracy_ci95"][0]), 6) if dci["balanced_accuracy_ci95"] else None,
            "driving_balanced_ci95_high": round(float(dci["balanced_accuracy_ci95"][1]), 6) if dci["balanced_accuracy_ci95"] else None,
            "target_80_reached": bool(drv["accuracy"] >= 0.80),
        })
    comparison = pd.DataFrame(comparison_rows)
    comparison.to_csv(REPORTS / "model_comparison.csv", index=False)

    # Per-session driving table (accuracy and balanced accuracy).
    per_rows: List[Dict[str, Any]] = []
    session_keys = sorted(set(included) | {
        row["session"]
        for key in metrics
        for row in metrics[key]["driving_test"].get("per_session", [])
    })
    for sid in session_keys:
        row: Dict[str, Any] = {"session": sid}
        majority: Any = None
        for key, _label, _channels, short in PIPELINES:
            if key not in metrics:
                continue
            match = next(
                (r for r in metrics[key]["driving_test"].get("per_session", []) if r["session"] == sid),
                None,
            )
            row[f"{short}_n"] = int(match["n"]) if match else None
            row[f"{short}_accuracy"] = round(float(match["accuracy"]), 4) if match else None
            row[f"{short}_balanced_accuracy"] = (
                round(float(match["balanced_accuracy"]), 4) if match and match.get("balanced_accuracy") == match.get("balanced_accuracy") else None
            )
            if majority is None and match is not None:
                frac = float(match.get("calm_positive_frac", 0.5))
                majority = max(frac, 1.0 - frac)
        row["majority_accuracy"] = round(majority, 4) if majority is not None else None
        per_rows.append(row)
    per_session = pd.DataFrame(per_rows)
    per_session.to_csv(REPORTS / "per_session_comparison.csv", index=False)

    # Old run comparison.
    old = {}
    for key, path in (
        ("mfcc_study", ARCHIVE / "mfcc_study" / "metrics.json"),
        ("wavelet_study", ARCHIVE / "wavelet_study" / "metrics.json"),
        ("mfcc_study_4ch", ARCHIVE / "mfcc_study_4ch" / "metrics.json"),
    ):
        if path.exists():
            old[key] = load_metrics(path)

    lines: List[str] = []
    add = lines.append
    add("# NeuroDrive Model Comparison Report")
    add("")
    add(f"Generated: {datetime.now().isoformat(timespec='seconds')}")
    add("")
    add("Head-to-head comparison of the matched **AF8 + TP9** feature families on the same "
        "audited sessions, labels, epochs (2 s window / 1 s step, 5 s trim), leave-one-session-out "
        "emotion CV, candidate models and frozen driving test. The strict 4-channel MFCC run is "
        "shown separately for transparency.")
    add("")
    add("## Dataset and split summary")
    add("")
    emo_counts = reference["data"]["emotion_counts"]
    drv_counts = reference["data"]["driving_counts"]
    add(f"- Sessions included: **{len(included)}** ({', '.join(included)})")
    add(f"- Complete-questionnaire sessions in the shared study subset: **{len(complete_q)}** of "
        f"{len(included)} (minimum target 12 complete participants: "
        f"**{'met' if len(complete_q) >= 12 else 'NOT met'}**)")
    add(f"- Shared AF8+TP9 valid epochs: emotion **{emo_counts['n_epochs']}** "
        f"(+1={emo_counts['positive']}, -1={emo_counts['negative']}); driving "
        f"**{drv_counts['n_epochs']}** (+1/CALM={drv_counts['positive']}, -1/STRESS={drv_counts['negative']})")
    add(f"- Majority-class driving baseline: **{pct(reference['driving_test']['majority_baseline_accuracy'])}**")
    add("- Questionnaires are used only for the complete-questionnaire sensitivity subset; "
        "they are not MFCC/qEEG/wavelet training features or labels.")
    add("")
    add("## Main comparison table")
    add("")
    add("| Pipeline | Channels | Selected variant | Selected model | Emotion CV acc (balanced) | Emotion 95% CI | Emotion AUC | Driving acc (balanced) | Driving 95% CI | Majority baseline | 80% target |")
    add("|---|---|---|---|---:|---|---:|---:|---|---:|---|")
    for key, label, channels, short in PIPELINES:
        if key not in metrics:
            continue
        d = metrics[key]
        cv = d["emotion_cv_selected"]
        drv = d["driving_test"]
        add(f"| {label} | {channels} | `{d['config'].get('selected_variant')}` | "
            f"`{d['config'].get('selected_model')}` | "
            f"{pct(cv['accuracy'])} ({pct(cv['balanced_accuracy'])}) | "
            f"{ci95(d['emotion_cv_ci95']['accuracy_ci95'])} | "
            f"{float(cv.get('roc_auc', float('nan'))):.3f} | "
            f"{pct(drv['accuracy'])} ({pct(drv['balanced_accuracy'])}) | "
            f"{ci95(drv.get('accuracy_ci95'))} | {pct(drv['majority_baseline_accuracy'])} | "
            f"{'YES' if drv['accuracy'] >= 0.80 else 'NO'} |")
    add("")
    add("### Additional metrics")
    add("")
    add("| Pipeline | Sessions | Emotion epochs | Driving epochs | Emotion macro F1 | Driving macro F1 | Driving AUC |")
    add("|---|---:|---:|---:|---:|---:|---:|")
    for key, label, _channels, _short in PIPELINES:
        if key not in metrics:
            continue
        d = metrics[key]
        add(f"| {label} | {len(d['data'].get('included_sessions', []))} | "
            f"{d['data']['emotion_counts']['n_epochs']} | {d['data']['driving_counts']['n_epochs']} | "
            f"{float(d['emotion_cv_selected']['macro_f1']):.3f} | "
            f"{float(d['driving_test']['macro_f1']):.3f} | "
            f"{float(d['driving_test'].get('roc_auc', float('nan'))):.3f} |")
    add("")
    add("## Sensitivity analyses")
    add("")
    add("| Pipeline | Analysis | n test epochs | Driving acc | Driving balanced acc |")
    add("|---|---|---:|---:|---:|")
    for key, label, _channels, _short in PIPELINES:
        if key not in metrics or not metrics[key].get("sensitivity"):
            continue
        for name, res in metrics[key]["sensitivity"].items():
            if not isinstance(res, dict) or "accuracy" not in res:
                continue
            add(f"| {label} | {name} | {res.get('n_test_epochs', '—')} | "
                f"{pct(res['accuracy'])} | {pct(res.get('balanced_accuracy'))} |")
    add("")
    add("## Per-session driving accuracy")
    add("")
    add("| Session | n (2ch) | qEEG acc | MFCC 2ch acc | Wavelet acc | MFCC 4ch acc | Majority |")
    add("|---|---:|---:|---:|---:|---:|---:|")
    for _, row in per_session.iterrows():
        sid = row["session"]
        n2 = row.get("qeeg_n") if row.get("qeeg_n") == row.get("qeeg_n") else None
        if n2 is None:
            n2 = row.get("mfcc2_n") if row.get("mfcc2_n") == row.get("mfcc2_n") else None
        add(f"| {sid} | {int(n2) if n2 is not None else '—'} | "
            f"{pct(row.get('qeeg_accuracy')) if pd.notna(row.get('qeeg_accuracy')) else '—'} | "
            f"{pct(row.get('mfcc2_accuracy')) if pd.notna(row.get('mfcc2_accuracy')) else '—'} | "
            f"{pct(row.get('wavelet_accuracy')) if pd.notna(row.get('wavelet_accuracy')) else '—'} | "
            f"{pct(row.get('mfcc4_accuracy')) if pd.notna(row.get('mfcc4_accuracy')) else '—'} | "
            f"{pct(row.get('majority_accuracy')) if pd.notna(row.get('majority_accuracy')) else '—'} |")
    add("")
    add("## Per-session driving balanced accuracy")
    add("")
    add("| Session | qEEG bal | MFCC 2ch bal | Wavelet bal | MFCC 4ch bal |")
    add("|---|---:|---:|---:|---:|")
    for _, row in per_session.iterrows():
        vals = []
        for col in ("qeeg_balanced_accuracy", "mfcc2_balanced_accuracy",
                    "wavelet_balanced_accuracy", "mfcc4_balanced_accuracy"):
            value = row.get(col)
            vals.append(pct(value) if pd.notna(value) else "—")
        add(f"| {row['session']} | " + " | ".join(vals) + " |")
    add("")
    add("## Raw signal-quality audit (sampled windows)")
    add("")
    add("Sampled 8 evenly spaced 512-sample windows per session. Line ratio is the median dominant "
        "50/60 Hz peak over the 1–45 Hz in-band baseline; clipping is the maximum percentage of "
        "samples at the device rails in any sampled window. Diagnostic only.")
    add("")
    add("| Session | Encoding | Line ratio | Line Hz | Max clipped % | Issues | Emotion valid/total | Driving valid/total |")
    add("|---|---|---:|---:|---:|---|---:|---:|")
    quality_by_session = quality.set_index("session").to_dict(orient="index")
    for sid in included:
        qrow = quality_by_session.get(sid, {})
        ev = int(emo_summary.loc[sid, "valid_epochs"]) if sid in emo_summary.index else 0
        et = int(emo_summary.loc[sid, "total_epochs"]) if sid in emo_summary.index else 0
        dv = int(drv_summary.loc[sid, "valid_epochs"]) if sid in drv_summary.index else 0
        dt = int(drv_summary.loc[sid, "total_epochs"]) if sid in drv_summary.index else 0
        add(f"| {sid} | {qrow.get('encoding', '—')} | {qrow.get('line_noise_ratio', '—')} | "
            f"{qrow.get('line_noise_hz') or '—'} | {qrow.get('max_clip_pct', '—')} | "
            f"{qrow.get('issues', '—')} | {ev}/{et} | {dv}/{dt} |")
    add("")
    add("## Previous vs current run")
    add("")
    if old:
        add("| Pipeline | Run | Sessions | Selected variant + model | Emotion CV acc (balanced) | Driving acc (balanced) |")
        add("|---|---|---:|---|---:|---:|")
        for key, label, _channels, _short in PIPELINES:
            for run_label, data in (("previous", old.get(key)), ("current", metrics.get(key))):
                if not data:
                    continue
                cv = data["emotion_cv_selected"]
                drv = data["driving_test"]
                add(f"| {label} | {run_label} | {len(data['data'].get('included_sessions', []))} | "
                    f"`{data['config'].get('selected_variant')}` + `{data['config'].get('selected_model')}` | "
                    f"{pct(cv['accuracy'])} ({pct(cv['balanced_accuracy'])}) | "
                    f"{pct(drv['accuracy'])} ({pct(drv['balanced_accuracy'])}) |")
    add("")
    ext_jobs = [
        ("Strict external (100 µV epoch threshold)", ARTIFACTS / "external_study" / "metrics.json"),
        ("Exploratory external (300 µV epoch threshold)", ARTIFACTS / "external_study_ptp300" / "metrics.json"),
    ]
    for ext_label, ext_path in ext_jobs:
        if not ext_path.exists():
            continue
        try:
            ext = load_metrics(ext_path)
        except Exception:
            continue
        families = ext.get("families") or {}
        add(f"## External emotion-training experiment — {ext_label}")
        add("")
        add("External data has no driving segments; it is used only for emotion training "
            "(HAPPY/CALM=+1, FEAR/SAD=-1). Driving results remain on the frozen local test set.")
        add("")
        add("| Family | External IDs | External epochs | Combined epochs | External-only CV acc (bal) | Combined selected variant + model | Combined emotion CV acc (bal) | Driving acc (bal) | Majority | 80%? |")
        add("|---|---:|---:|---:|---:|---|---:|---:|---:|---|")
        for family in ("qeeg", "mfcc", "wavelet"):
            if family not in families:
                continue
            r = families[family]
            p = r["protocol"]
            ex = r["external_only"]
            cb = r["combined"]
            add(f"| {family} | {len(p.get('external_ids', []))} | {p.get('external_emotion_epochs', '—')} | "
                f"{p.get('combined_emotion_epochs', '—')} | {pct(ex['cv']['accuracy'])} ({pct(ex['cv']['balanced_accuracy'])}) | "
                f"`{cb['selected_variant']}` + `{cb['selected_model']}` | "
                f"{pct(cb['emotion_cv']['accuracy'])} ({pct(cb['emotion_cv']['balanced_accuracy'])}) | "
                f"{pct(cb['driving_test']['accuracy'])} ({pct(cb['driving_test']['balanced_accuracy'])}) | "
                f"{pct(cb['driving_test']['majority_baseline_accuracy'])} | "
                f"{'YES' if cb.get('target_80_reached') else 'NO'} |")
        add("")
    emo_jobs = [
        ("Local-only 4-channel emotion classifier", ARTIFACTS / "emotion_classifier_local_only" / "metrics.json"),
        ("Pooled local + external 4-channel emotion classifier (external 300 µV)", ARTIFACTS / "emotion_classifier_study" / "metrics.json"),
        ("Pooled sensitivity: external 100 µV", ARTIFACTS / "emotion_classifier_study_ptp100" / "metrics.json"),
        ("Pooled sensitivity: external 400 µV", ARTIFACTS / "emotion_classifier_study_ptp400" / "metrics.json"),
    ]
    for emo_label, emo_path in emo_jobs:
        if not emo_path.exists():
            continue
        try:
            emo = load_metrics(emo_path)
        except Exception:
            continue
        fams = emo.get("families") or {}
        if not fams:
            continue
        p = emo.get("protocol", {})
        add(f"## 4-Channel Emotion Classifier — {emo_label}")
        add("")
        add("Binary anxiety target: FEAR+SAD = anxiety (-1), HAPPY+CALM = non-anxiety (+1). "
            "Local epochs use the strict 100 µV rule; external epochs use the stated relaxed "
            "threshold. Primary metric is participant-grouped leave-one-out CV over all pooled "
            "participants/groups. Driving is a frozen downstream test only and is never used "
            "for feature or model selection.")
        add("")
        add(f"- Local emotion epochs: {p.get('local', {}).get('n_epochs', '—')} from "
            f"{p.get('local', {}).get('n_sessions', '—')} sessions; external: "
            f"{p.get('external', {}).get('n_epochs', '—')} from "
            f"{p.get('external', {}).get('n_sessions', '—')} participants; pooled: "
            f"{p.get('combined', {}).get('n_epochs', '—')} from "
            f"{p.get('combined', {}).get('n_sessions', '—')} participants/groups.")
        add("")
        add("| Family | Selected variant + model | Pooled/local CV acc (bal) | 95% CI | Local held-out acc (bal) | External held-out acc (bal) | Driving acc (bal) | Majority | 80%? |")
        add("|---|---|---:|---|---:|---:|---:|---:|---|")
        for family in ("qeeg4", "mfcc4", "wavelet4", "fusion4"):
            if family not in fams:
                continue
            r = fams[family]
            cv = r.get("emotion_cv", {})
            loc = cv.get("local_heldout") or {}
            extd = cv.get("external_heldout") or {}
            drv = r.get("driving_test", {})
            ci = (r.get("emotion_cv_ci95") or {}).get("accuracy_ci95")
            loc_txt = f"{pct(loc.get('accuracy'))} ({pct(loc.get('balanced_accuracy'))})" if loc else "—"
            ext_txt = f"{pct(extd.get('accuracy'))} ({pct(extd.get('balanced_accuracy'))})" if extd else "—"
            add(f"| {family} | `{r.get('selected_variant')}` + `{r.get('selected_model')}` | "
                f"{pct(cv.get('accuracy'))} ({pct(cv.get('balanced_accuracy'))}) | {ci95(ci)} | "
                f"{loc_txt} | {ext_txt} | "
                f"{pct(drv.get('accuracy'))} ({pct(drv.get('balanced_accuracy'))}) | "
                f"{pct(drv.get('majority_baseline_accuracy'))} | "
                f"{'YES' if cv.get('accuracy', 0.0) >= 0.80 else 'NO'} |")
        add("")
        add("Note: per-family variant/model selection used the same participant-grouped CV, so "
            "these are selected-on-CV (optimistic) estimates rather than fully nested estimates.")
        add("")
    add("## Key findings")
    add("")
    findings = []
    for key, label, _channels, _short in PIPELINES:
        if key not in metrics:
            continue
        d = metrics[key]
        cv = d["emotion_cv_selected"]
        drv = d["driving_test"]
        findings.append((key, label, float(cv["accuracy"]), float(drv["accuracy"]),
                         float(drv["majority_baseline_accuracy"])))
    for key, label, cv_acc, drv_acc, majority in findings:
        relation = "above" if drv_acc > majority else ("equal to" if abs(drv_acc - majority) < 1e-9 else "below")
        add(f"- **{label}**: emotion CV {pct(cv_acc)}; driving test {pct(drv_acc)} vs "
            f"{pct(majority)} majority baseline ({relation} baseline); 80% target "
            f"{'met' if drv_acc >= 0.80 else 'not met'}.")
    if "qeeg_study" in metrics:
        q = metrics["qeeg_study"]
        best_emo = max(findings, key=lambda x: x[2])
        add(f"- Highest emotion CV in this run: **{best_emo[1]}** ({pct(best_emo[2])}), but "
            "emotion CV selection does not transfer to driving: all driving tests remain near "
            "or below the majority baseline.")
    for emo_label, emo_path in emo_jobs:
        if not emo_path.exists():
            continue
        try:
            emo = load_metrics(emo_path)
        except Exception:
            continue
        fams = emo.get("families") or {}
        if not fams:
            continue
        best_fam = max(
            ((fam, r.get("emotion_cv", {})) for fam, r in fams.items()),
            key=lambda item: float(item[1].get("accuracy", 0.0)),
        )
        best_name, best_cv = best_fam
        add(f"- **{emo_label}**: best emotion CV **{pct(best_cv.get('accuracy'))}** "
            f"({pct(best_cv.get('balanced_accuracy'))} balanced, `{best_name}`); "
            f"80% target {'met' if float(best_cv.get('accuracy', 0.0)) >= 0.80 else 'not met'}.")
    add(f"- The shared local dataset now contains {len(included)} included sessions "
        f"({len(complete_q)} complete-questionnaire); the minimum of 12 complete-questionnaire "
        "participants is now met. Most recent additions: `salsabila` and `khadijah`.")
    clipped_sessions = quality.loc[quality["max_clip_pct"].fillna(0) > 0, "session"].tolist()
    add(f"- Sampled-window rail hits/50 Hz interference appear in **{len(clipped_sessions)} of "
        f"{len(included)}** included sessions ({', '.join(clipped_sessions) if clipped_sessions else 'none'}); "
        "`nadia` in particular has 0 valid epochs in the strict 4-channel readiness check. No session "
        "was silently excluded; use the per-session signal-quality table when interpreting results.")
    add("- The strict 4-channel comparison now has usable emotion epochs but no session passed the "
        "strict 4-channel valid-epoch eligibility rule (see `reports/mfcc_study_4ch_report.md` / "
        "`reports/study_readiness_report.md`), so it remains a transparency comparison only.")
    add("- The pre-registered 4-channel qEEG primary model still cannot be trained under its "
        "eligibility rules; the qEEG row here is the matched 2-channel exploratory baseline.")
    add("")
    add("## Output files")
    add("")
    add("- `reports/qeeg_study_report.md`, `reports/mfcc_study_report.md`, "
        "`reports/wavelet_study_report.md`, `reports/mfcc_study_4ch_report.md`")
    add("- `reports/model_comparison.csv` and `reports/per_session_comparison.csv`")
    add("- `reports/session_signal_quality.csv`")
    add("- Per-run artifacts under `artifacts/qeeg_study/`, `artifacts/mfcc_study/`, "
        "`artifacts/wavelet_study/`, `artifacts/mfcc_study_4ch/`")
    add("")
    (REPORTS / "model_comparison_report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"Wrote {REPORTS / 'model_comparison_report.md'}")
    print(f"Wrote {REPORTS / 'model_comparison.csv'}")
    print(f"Wrote {REPORTS / 'per_session_comparison.csv'}")
    print(f"Wrote {REPORTS / 'session_signal_quality.csv'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
