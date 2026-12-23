#!/usr/bin/env python3
"""Export a frozen, de-identified training dataset from Ready sessions.

Reads:
    data/raw/<session>_*          (immutable recordings)
    data/labels/<session>.json    (researcher labels + questionnaires)
    data/labels/aliases.json      (private raw-name -> alias map)

Writes (default data/processed/study_v1/):
    dataset.csv              one row per 2-s epoch with 29 features + labels
    questionnaires.csv       STAI-6 / SAM / NASA-TLX / SSQ / ratings per timepoint
    driving_metrics.csv      G29-based metrics per participant and condition
    manifest.json            hash, counts, exclusions, settings
    per_session/*_features.csv

Only sessions with status "ready" in the session catalog are exported. Raw
participant names never appear in any exported file.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import sys
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from analysis.build_features import build_session_features  # noqa: E402
from neurodrive import session_catalog as catalog  # noqa: E402
from neurodrive.features import primary_feature_names  # noqa: E402
from neurodrive.questionnaires import flatten_questionnaires  # noqa: E402

FEATURE_NAMES: List[str] = primary_feature_names()
DATASET_COLUMNS: List[str] = [
    "participant_alias",
    "condition_order",
    "segment_id",
    "condition",
    "label_2class",
    "label_3class",
    "epoch_index",
    "epoch_start_lsl_s",
    "epoch_end_lsl_s",
    "epoch_length_s",
    "segment_start_lsl_s",
    "segment_end_lsl_s",
    "valid_channel_count",
    "bad_channels",
    "artifact_flag",
    "quality_score",
] + FEATURE_NAMES
QUESTIONNAIRE_COLUMNS: List[str] = [
    "participant_alias",
    "condition_order",
    "timepoint",
    "status",
    "source",
    "administered_at_iso",
    "skip_reason",
    "stai6_raw",
    "stai6_normalized",
    "sam_valence",
    "sam_arousal",
    "nasa_tlx_mean",
    "ssq_total",
    "ssq_any_flag",
    "stress_rating",
    "demand_vs_normal",
    "realism",
    "engagement",
    "control",
    "monitoring",
    "calm_stress_reason",
    "attention_factors",
    "other_comments",
    "overall",
    "comfort",
    "tired",
    "motivation",
    "symptoms",
    "which_more_stressful",
    "difference_from_description",
    "manage_demands",
    "improvements",
    "other_feedback",
    "pre_age",
    "pre_gender",
    "pre_gender_self",
    "pre_licence_years",
    "pre_drive_frequency",
    "pre_annual_distance",
    "pre_transmission",
    "pre_sim_experience",
    "pre_wheel_experience",
    "pre_motion_sickness",
    "pre_caffeine",
    "pre_sleep_hours",
    "pre_sleep_quality",
    "pre_health_change",
    "pre_health_change_detail",
    "pre_glasses",
    "pre_discomfort",
    "pre_discomfort_detail",
    "pre_consent_ack",
]
DRIVING_COLUMNS: List[str] = [
    "participant_alias",
    "condition",
    "duration_s",
    "telemetry_rows",
    "telemetry_coverage",
    "steering_reversal_rate_per_min",
    "throttle_mean",
    "throttle_sd",
    "brake_mean",
    "brake_sd",
    "hard_brake_count",
    "steer_reversal_count",
    "throttle_drop_count",
]


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _is_valid_artifact(value: Any) -> bool:
    return str(value).strip().lower() not in ("true", "1", "yes")


def _condition_summary(rows: Sequence[Dict[str, str]], step_s: float) -> Dict[str, Any]:
    total = len(rows)
    valid = sum(1 for row in rows if _is_valid_artifact(row.get("artifact_flag")))
    pct = (valid / total * 100.0) if total else 0.0
    valid_seconds = valid * step_s
    return {
        "epochs": total,
        "valid_epochs": valid,
        "valid_pct": round(pct, 1),
        "valid_seconds": round(valid_seconds, 1),
        "passes_quality": bool(total and pct >= 70.0 and valid_seconds >= 300.0),
    }


def _driving_rows_for_condition(
    telemetry: Sequence[Dict[str, Any]],
    events: Sequence[Dict[str, Any]],
    segments: Sequence[Dict[str, Any]],
) -> Dict[str, Any]:
    valid_segments = [
        seg for seg in segments if float(seg.get("end_lsl_s", 0)) > float(seg.get("start_lsl_s", 0))
    ]
    duration = sum(
        max(0.0, float(seg["end_lsl_s"]) - float(seg["start_lsl_s"])) for seg in valid_segments
    )
    rows = [
        item
        for item in telemetry
        if any(
            float(seg["start_lsl_s"]) <= item["timestamp_lsl_s"] <= float(seg["end_lsl_s"])
            for seg in valid_segments
        )
    ]
    event_counts: Dict[str, int] = {}
    for event in events:
        timestamp = event["timestamp_lsl_s"]
        if any(
            float(seg["start_lsl_s"]) <= timestamp <= float(seg["end_lsl_s"])
            for seg in valid_segments
        ):
            event_counts[event["event_type"]] = event_counts.get(event["event_type"], 0) + 1

    result: Dict[str, Any] = {
        "duration_s": round(duration, 1),
        "telemetry_rows": len(rows),
        "telemetry_coverage": 0.0,
        "steering_reversal_rate_per_min": None,
        "throttle_mean": None,
        "throttle_sd": None,
        "brake_mean": None,
        "brake_sd": None,
        "hard_brake_count": event_counts.get("HARD_BRAKE", 0),
        "steer_reversal_count": event_counts.get("STEER_REVERSAL", 0),
        "throttle_drop_count": event_counts.get("THROTTLE_DROP", 0),
    }
    if len(rows) < 2 or duration <= 0:
        return result
    times = [item["timestamp_lsl_s"] for item in rows]
    diffs = sorted(b - a for a, b in zip(times, times[1:]) if b > a)
    median_dt = diffs[len(diffs) // 2] if diffs else 0.0
    expected = duration / median_dt if median_dt > 0 else 0.0
    if expected > 0:
        result["telemetry_coverage"] = round(min(1.0, len(rows) / expected), 3)

    side = 0
    reversals = 0
    for item in rows:
        value = float(item.get("steering_raw") or 0.0)
        if value >= 0.15:
            new_side = 1
        elif value <= -0.15:
            new_side = -1
        else:
            continue
        if side != 0 and new_side != side:
            reversals += 1
        side = new_side
    minutes = duration / 60.0
    result["steering_reversal_rate_per_min"] = round(reversals / minutes, 2) if minutes > 0 else None

    def _stats(key: str):
        values = [float(item.get(key) or 0.0) for item in rows]
        if not values:
            return None, None
        mean = sum(values) / len(values)
        variance = sum((value - mean) ** 2 for value in values) / len(values)
        return round(mean, 2), round(math.sqrt(variance), 2)

    result["throttle_mean"], result["throttle_sd"] = _stats("throttle_pct")
    result["brake_mean"], result["brake_sd"] = _stats("brake_pct")
    return result


def export_study_dataset(
    out_dir: Path,
    data_dir: Path = catalog.DATA_DIR,
    version: str = "v1",
    window_s: float = 2.0,
    step_s: float = 1.0,
    trim_s: float = 30.0,
    artifact_scale: float = 1.0,
) -> Dict[str, Any]:
    """Build the study dataset. Raises RuntimeError if no Ready sessions exist."""
    raw_dir = data_dir / "raw"
    labels_dir = data_dir / "labels"
    out_dir = Path(out_dir)
    taxonomy = catalog.load_taxonomy()
    manifest = catalog.build_manifest(data_dir=data_dir, write=True)
    aliases = catalog.ensure_aliases(catalog.sorted_session_ids(raw_dir), labels_dir)
    sessions = manifest["sessions"]
    ready = [item for item in sessions if item["status"] == "ready" and item.get("include", True)]
    if not ready:
        raise RuntimeError(
            "No Ready sessions to export. Label sessions and complete the required questionnaires "
            "(or review the quality flags) first."
        )

    out_dir.mkdir(parents=True, exist_ok=True)
    per_session_dir = out_dir / "per_session"
    per_session_dir.mkdir(parents=True, exist_ok=True)
    for stale in per_session_dir.glob("*_features.csv"):
        stale.unlink()

    dataset_rows: List[Dict[str, Any]] = []
    questionnaire_rows: List[Dict[str, Any]] = []
    driving_rows: List[Dict[str, Any]] = []
    included: List[Dict[str, Any]] = []
    label_counts_2: Dict[str, int] = {}
    label_counts_3: Dict[str, int] = {}

    for summary in sorted(ready, key=lambda item: item["alias"]):
        session_id = summary["id"]
        alias = summary["alias"]
        labels = catalog.load_labels(session_id, labels_dir)
        raw_path = raw_dir / f"{session_id}_eeg_raw.csv"
        session_out = per_session_dir / f"{alias}_features.csv"
        stats = build_session_features(
            session_id=session_id,
            raw_path=raw_path,
            output_path=session_out,
            labels=labels,
            taxonomy=taxonomy,
            window=window_s,
            step=step_s,
            trim=trim_s,
            artifact_scale=artifact_scale,
        )
        rows = catalog._read_csv(session_out)
        condition_order = str(labels.get("condition_order") or "")
        for row in rows:
            row["participant_alias"] = alias
            row["condition_order"] = condition_order
            label2 = row.get("label_2class") or ""
            label3 = row.get("label_3class") or ""
            if label2:
                label_counts_2[label2] = label_counts_2.get(label2, 0) + 1
            if label3:
                label_counts_3[label3] = label_counts_3.get(label3, 0) + 1
            dataset_rows.append(row)

        by_condition: Dict[str, List[Dict[str, str]]] = {}
        for row in rows:
            by_condition.setdefault(row.get("condition") or "", []).append(row)
        condition_stats = {
            condition: _condition_summary(condition_rows, step_s)
            for condition, condition_rows in by_condition.items()
        }
        primary_eligible = bool(
            condition_stats.get("CALM", {}).get("passes_quality")
            and condition_stats.get("STRESS", {}).get("passes_quality")
        )

        for qrow in flatten_questionnaires(labels.get("questionnaires") or {}, labels.get("questionnaire_meta") or {}):
            if all(
                value is None or value == ""
                for key, value in qrow.items()
                if key not in ("timepoint", "status", "source", "administered_at_iso", "skip_reason")
            ) and qrow.get("status") == "missing":
                continue
            qrow = dict(qrow)
            qrow["participant_alias"] = alias
            qrow["condition_order"] = condition_order
            questionnaire_rows.append(qrow)

        telemetry = catalog.load_telemetry(session_id, raw_dir)
        events = catalog.load_game_events(session_id, raw_dir)
        segments = labels.get("segments") or []
        for condition in ("CALM", "STRESS"):
            condition_segments = [seg for seg in segments if str(seg.get("condition")).upper() == condition]
            if not condition_segments:
                continue
            metrics = _driving_rows_for_condition(telemetry, events, condition_segments)
            driving_rows.append({"participant_alias": alias, "condition": condition, **metrics})

        included.append(
            {
                "alias": alias,
                "condition_order": condition_order,
                "rows": len(rows),
                "valid_rows": sum(1 for row in rows if _is_valid_artifact(row.get("artifact_flag"))),
                "conditions": condition_stats,
                "primary_eligible": primary_eligible,
                "questionnaire_required_complete": bool(summary.get("questionnaire_complete")),
                "segment_count": len(segments),
                "session_tags": labels.get("session_tags") or [],
            }
        )

    def _write_csv(path: Path, columns: List[str], rows: List[Dict[str, Any]]) -> None:
        with path.open("w", newline="", encoding="utf-8") as handle:
            writer = csv.DictWriter(handle, fieldnames=columns, extrasaction="ignore")
            writer.writeheader()
            for row in rows:
                writer.writerow({column: row.get(column, "") for column in columns})

    dataset_path = out_dir / "dataset.csv"
    questionnaire_path = out_dir / "questionnaires.csv"
    driving_path = out_dir / "driving_metrics.csv"
    _write_csv(dataset_path, DATASET_COLUMNS, dataset_rows)
    _write_csv(questionnaire_path, QUESTIONNAIRE_COLUMNS, questionnaire_rows)
    _write_csv(driving_path, DRIVING_COLUMNS, driving_rows)

    eligible_count = sum(1 for item in included if item["primary_eligible"])
    excluded = [
        {
            "alias": item["alias"],
            "status": item["status"],
            "reasons": [flag["code"] for flag in item["flags"]],
        }
        for item in sessions
        if item["status"] != "ready" or not item.get("include", True)
    ]

    export_manifest = {
        "version": version,
        "created_at": datetime.now().isoformat(timespec="seconds"),
        "n_sessions_included": len(included),
        "n_participants_primary_eligible": eligible_count,
        "below_minimum_sample": eligible_count < 12,
        "n_rows": len(dataset_rows),
        "n_valid_rows": sum(1 for row in dataset_rows if _is_valid_artifact(row.get("artifact_flag"))),
        "feature_names": FEATURE_NAMES,
        "label_counts": {"label_2class": label_counts_2, "label_3class": label_counts_3},
        "settings": {
            "window_s": window_s,
            "step_s": step_s,
            "trim_s": trim_s,
            "artifact_scale": artifact_scale,
            "min_valid_epoch_pct": 70.0,
            "min_condition_seconds": 300.0,
        },
        "sessions": included,
        "excluded_sessions": excluded,
        "files": {
            "dataset.csv": {"rows": len(dataset_rows), "sha256": _sha256(dataset_path)},
            "questionnaires.csv": {"rows": len(questionnaire_rows), "sha256": _sha256(questionnaire_path)},
            "driving_metrics.csv": {"rows": len(driving_rows), "sha256": _sha256(driving_path)},
        },
    }
    (out_dir / "manifest.json").write_text(
        json.dumps(export_manifest, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    return export_manifest


def main() -> int:
    parser = argparse.ArgumentParser(description="Export the frozen NeuroDrive study dataset")
    parser.add_argument("--out", type=Path, default=ROOT / "data" / "processed" / "study_v1")
    parser.add_argument("--data-dir", type=Path, default=ROOT / "data")
    parser.add_argument("--version", default="v1")
    parser.add_argument("--window", type=float, default=2.0)
    parser.add_argument("--step", type=float, default=1.0)
    parser.add_argument("--trim", type=float, default=30.0)
    parser.add_argument("--artifact-scale", type=float, default=1.0)
    args = parser.parse_args()

    try:
        manifest = export_study_dataset(
            out_dir=args.out,
            data_dir=args.data_dir,
            version=args.version,
            window_s=args.window,
            step_s=args.step,
            trim_s=args.trim,
            artifact_scale=args.artifact_scale,
        )
    except Exception as exc:
        print(f"ERROR: {exc}")
        return 1

    print("=" * 64)
    print("NeuroDrive study dataset exported")
    print("=" * 64)
    print(f"Output      : {args.out}")
    print(f"Sessions    : {manifest['n_sessions_included']}")
    print(f"Primary elig: {manifest['n_participants_primary_eligible']}")
    print(f"Rows        : {manifest['n_rows']} ({manifest['n_valid_rows']} artifact-free)")
    print(f"Labels 2cl  : {manifest['label_counts']['label_2class']}")
    print(f"Labels 3cl  : {manifest['label_counts']['label_3class']}")
    if manifest["below_minimum_sample"]:
        print("WARNING: fewer than 12 primary-eligible participants; results are descriptive/exploratory.")
    for item in manifest["sessions"]:
        conditions = ", ".join(
            f"{name}: {info['valid_epochs']}/{info['epochs']} valid ({info['valid_pct']}%)"
            for name, info in item["conditions"].items()
        )
        print(f"  {item['alias']}: {item['rows']} rows | {conditions} | eligible={item['primary_eligible']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
