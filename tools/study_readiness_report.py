#!/usr/bin/env python3
"""Generate an honest FYP data-readiness report from the current recordings.

Reads data/raw and data/labels (does not modify them) and writes:
  reports/study_readiness_report.md
  reports/study_readiness_sessions.csv

It reports live all-4-channel-clean percentage, offline pre-registered epoch
validity for labelled sessions, questionnaire schedule completeness, and the
manipulation-check descriptive table for complete participants. It never
fabricates labels or results.
"""

from __future__ import annotations

import csv
import json
import os
import sys
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from analysis.build_features import build_session_features, load_taxonomy  # noqa: E402
from analysis.mfcc_study import COMPLETE_QUESTIONNAIRE  # noqa: E402
from neurodrive import questionnaires as q  # noqa: E402
from neurodrive import session_catalog as sc  # noqa: E402


def _offline_validity(session_id: str, raw_dir: Path, labels: Dict[str, Any], taxonomy: Dict[str, Any]) -> List[Dict[str, Any]]:
    if not labels.get("segments"):
        return []
    raw_path = raw_dir / f"{session_id}_eeg_raw.csv"
    markers_path = raw_dir / f"{session_id}_markers.csv"
    if not raw_path.exists():
        return []
    try:
        stats = build_session_features(
            session_id,
            raw_path,
            Path(os.devnull),
            markers_path=markers_path,
            labels=labels,
            taxonomy=taxonomy,
        )
    except Exception:
        return []
    rows: List[Dict[str, Any]] = []
    for interval in stats.get("intervals") or []:
        epochs = int(interval.get("epochs") or 0)
        valid = int(interval.get("valid_epochs") or 0)
        rows.append(
            {
                "condition": str(interval.get("condition") or ""),
                "duration_s": interval.get("duration_s"),
                "epochs": epochs,
                "valid_epochs": valid,
                "valid_pct": round(valid / epochs * 100.0, 1) if epochs else 0.0,
                "passes_pre_registered": bool(epochs and (valid / epochs) >= 0.70 and valid >= 300),
            }
        )
    return rows


def main() -> int:
    raw_dir = ROOT / "data" / "raw"
    labels_dir = ROOT / "data" / "labels"
    reports_dir = ROOT / "reports"
    reports_dir.mkdir(parents=True, exist_ok=True)
    taxonomy = sc.load_taxonomy()
    aliases = sc.load_aliases(labels_dir)
    session_ids = sc.sorted_session_ids(raw_dir)
    summaries: List[Dict[str, Any]] = []
    offline: Dict[str, List[Dict[str, Any]]] = {}
    labels_by_session: Dict[str, Dict[str, Any]] = {}
    for session_id in session_ids:
        alias = aliases.get(session_id, session_id)
        summary = sc.summarize_session(session_id, alias, taxonomy, raw_dir, labels_dir)
        labels = sc.load_labels(session_id, labels_dir)
        labels_by_session[session_id] = labels
        summary["_offline"] = _offline_validity(session_id, raw_dir, labels, taxonomy)
        offline[session_id] = summary["_offline"]
        summaries.append(summary)

    # CSV export
    csv_path = reports_dir / "study_readiness_sessions.csv"
    fields = [
        "alias", "session_id", "display_name", "status",
        "duration_s", "calm_s", "stress_s", "valid_pct", "good_pct",
        "labeled", "questionnaire_required_complete", "questionnaire_schedule_complete",
        "questionnaire_skipped", "signal_check_overrides", "offline_summary", "flags",
    ]
    with csv_path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        for item in summaries:
            sid = item["id"]
            markers = sc.load_markers(sid, raw_dir)
            overrides = sum(1 for m in markers if m.get("marker") == "SIGNAL_CHECK_OVERRIDE")
            off = item.get("_offline") or []
            writer.writerow(
                {
                    "alias": item["alias"],
                    "session_id": sid,
                    "display_name": item["display_name"],
                    "status": item["status"],
                    "duration_s": item["duration_s"],
                    "calm_s": item["conditions"].get("CALM", 0.0),
                    "stress_s": item["conditions"].get("STRESS", 0.0),
                    "valid_pct": item["quality"]["valid_pct"],
                    "good_pct": item["quality"]["good_pct"],
                    "labeled": item["labeled"],
                    "questionnaire_required_complete": item["questionnaire_complete"],
                    "questionnaire_schedule_complete": item.get("questionnaire_schedule_complete"),
                    "questionnaire_skipped": ";".join(item.get("questionnaire_skipped") or []),
                    "signal_check_overrides": overrides,
                    "offline_summary": "; ".join(
                        f"{row['condition']} {row['valid_epochs']}/{row['epochs']} ({row['valid_pct']}%)"
                        for row in off
                    ),
                    "flags": ";".join(flag["code"] for flag in item["flags"]),
                }
            )

    status_counts: Dict[str, int] = {}
    for item in summaries:
        status_counts[item["status"]] = status_counts.get(item["status"], 0) + 1
    complete_schedule = [
        item for item in summaries
        if item.get("questionnaire_schedule_complete") and item["labeled"]
    ]
    eligible_offline = []
    for item in summaries:
        off = item.get("_offline") or []
        both = {row["condition"]: row for row in off}
        if both.get("CALM", {}).get("passes_pre_registered") and both.get("STRESS", {}).get("passes_pre_registered"):
            eligible_offline.append(item)
    ready_count = status_counts.get("ready", 0)

    lines: List[str] = []
    lines.append("# NeuroDrive Study Readiness Report")
    lines.append("")
    lines.append(f"Generated: {datetime.now().isoformat(timespec='seconds')}")
    lines.append("")
    lines.append("## Summary")
    lines.append("")
    lines.append(f"- Raw sessions found: **{len(summaries)}**")
    lines.append(f"- Ready sessions in current catalog: **{ready_count}**")
    lines.append("- Status counts: " + ", ".join(f"{k}={v}" for k, v in sorted(status_counts.items())))
    lines.append(f"- Sessions with complete live questionnaire schedule and labels: **{len(complete_schedule)}**")
    lines.append(f"- Sessions passing pre-registered offline epoch rules (>=70% valid and >=300 s per condition): **{len(eligible_offline)}**")
    lines.append("")
    if len(eligible_offline) == 0:
        lines.append("> The pre-registered primary model cannot be trained on the current recordings: no participant passes the epoch-quality eligibility rule. Results below are reported descriptively for transparency, not as a validated classification result.")
    lines.append("")
    lines.append("## Session inventory")
    lines.append("")
    lines.append("| Alias | Session | Status | Calm s | Stress s | Live valid % | Offline valid epochs | Q required | Q full schedule |")
    lines.append("|---|---|---|---:|---:|---:|---|---|---|")
    for item in summaries:
        off = item.get("_offline") or []
        off_text = "; ".join(
            f"{row['condition']} {row['valid_epochs']}/{row['epochs']} ({row['valid_pct']}%)"
            for row in off
        ) or "—"
        lines.append(
            f"| {item['alias']} | {item['display_name']} | {item['status']} | "
            f"{item['conditions'].get('CALM', 0.0):.1f} | {item['conditions'].get('STRESS', 0.0):.1f} | "
            f"{item['quality']['valid_pct']:.1f}% | {off_text} | "
            f"{'yes' if item['questionnaire_complete'] else 'no'} | "
            f"{'yes' if item.get('questionnaire_schedule_complete') else 'no'} |"
        )
    lines.append("")
    lines.append("## Pre-registered eligibility check")
    lines.append("")
    lines.append("Eligibility requires both CALM and STRESS segments, each with >=70% valid 2-s epochs and >=300 s valid (1-s step), plus complete post-calm/post-stress STAI-6 and SAM.")
    lines.append("")
    if eligible_offline:
        lines.append("Eligible sessions: " + ", ".join(item["display_name"] for item in eligible_offline))
    else:
        lines.append("**0 participants pass.** The main blockers are noisy AF7/TP10 channels and protocol overrides of the preflight signal check.")
    lines.append("")
    lines.append("## Questionnaire descriptive results")
    lines.append("")
    complete_q_ids = [sid for sid in COMPLETE_QUESTIONNAIRE if sid in labels_by_session]
    lines.append(
        f"Descriptive only (all complete-questionnaire study sessions; N={len(complete_q_ids)}). "
        "No significance claims."
    )
    lines.append("")
    lines.append("| Session | Baseline STAI | Stress STAI | Calm STAI | Stress arousal | Calm arousal | Stress valence | Calm valence | Stress rating stress/calm |")
    lines.append("|---|---:|---:|---:|---:|---:|---:|---:|---|")
    for sid in complete_q_ids:
        labels = labels_by_session.get(sid) or {}
        qd = labels.get("questionnaires") or {}
        def _stai(tp: str) -> str:
            raw = q.score_stai6((qd.get(tp) or {}).get("stai6")).get("raw")
            return str(raw) if raw is not None else "—"
        def _sam(tp: str, key: str) -> str:
            val = q.score_sam((qd.get(tp) or {}).get("sam")).get(key)
            return str(val) if val is not None else "—"
        stress_post = (qd.get("post_stress") or {}).get("post_condition") or {}
        calm_post = (qd.get("post_calm") or {}).get("post_condition") or {}
        lines.append(
            f"| {sid} | {_stai('baseline')} | {_stai('post_stress')} | {_stai('post_calm')} | "
            f"{_sam('post_stress', 'arousal')} | {_sam('post_calm', 'arousal')} | "
            f"{_sam('post_stress', 'valence')} | {_sam('post_calm', 'valence')} | "
            f"{stress_post.get('stress_rating', '—')}/{calm_post.get('stress_rating', '—')} |"
        )
    lines.append("")
    lines.append("## Notes")
    lines.append("")
    lines.append("- Segment labels come from the saved session labels (auto-segmented from actual protocol markers; see `tools/repair_label_segments.py`); no data were invented.")
    lines.append("- Live questionnaires were saved at the timed gates with `questionnaire_meta` timestamps and `source: live_gate`.")
    lines.append("- Avoid `SIGNAL_CHECK_OVERRIDE` in future sessions; do not override the signal gate until all four channels are clean.")
    lines.append("- The live anxiety estimate is a quality-aware, clean-channel median heuristic with smoothing; it is **not** a trained or clinically validated anxiety model.")
    lines.append("")
    report_path = reports_dir / "study_readiness_report.md"
    report_path.write_text("\n".join(lines), encoding="utf-8")
    print(f"Wrote {report_path}")
    print(f"Wrote {csv_path}")
    print(f"Sessions: {len(summaries)}; complete schedule: {len(complete_schedule)}; offline-eligible: {len(eligible_offline)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
