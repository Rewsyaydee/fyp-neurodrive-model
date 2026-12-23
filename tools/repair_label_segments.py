#!/usr/bin/env python3
"""Recover missing auto driving segments in label JSON files from real markers.

This repairs only missing protocol-derived segments (for example a CALM drive
that exists in the raw EEG/markers but was omitted from the label JSON by an
older live-save bug). It never invents timing: every added segment uses the
actual marker start/end times. Existing segments (manual or auto) are preserved
and overlapping additions are skipped.

Usage:
    python tools/repair_label_segments.py            # dry run
    python tools/repair_label_segments.py --apply    # write repaired labels
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

ROOT = Path(__file__).resolve().parents[1]


def _marker_intervals(path: Path) -> Dict[str, List[Tuple[float, float]]]:
    if not path.exists():
        return {}
    markers: Dict[str, List[float]] = {}
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        for row in csv.DictReader(handle):
            name = str(row.get("marker") or "").strip()
            if not name:
                continue
            try:
                timestamp = float(row.get("lsl_time_s"))
            except (TypeError, ValueError):
                continue
            markers.setdefault(name, []).append(timestamp)
    result: Dict[str, List[Tuple[float, float]]] = {}
    for condition, start_name, end_name in (
        ("STRESS", "STRESS_START", "STRESS_END"),
        ("CALM", "CALM_START", "CALM_END"),
    ):
        starts = sorted(markers.get(start_name, []))
        ends = sorted(markers.get(end_name, []))
        intervals: List[Tuple[float, float]] = []
        for start, end in zip(starts, ends):
            if end - start > 0.5:
                intervals.append((float(start), float(end)))
        if intervals:
            result[condition] = intervals
    return result


def _overlaps(segment: Dict[str, Any], start: float, end: float) -> bool:
    try:
        a0 = float(segment.get("start_lsl_s"))
        a1 = float(segment.get("end_lsl_s"))
    except (TypeError, ValueError):
        return False
    return a0 < end - 0.5 and a1 > start + 0.5


def repair_file(
    labels_path: Path,
    raw_dir: Path,
    *,
    apply: bool,
) -> List[str]:
    try:
        payload = json.loads(labels_path.read_text(encoding="utf-8", errors="replace"))
    except Exception as exc:
        return [f"skip (unreadable JSON: {exc})"]
    if not isinstance(payload, dict):
        return ["skip (not an object)"]
    session_id = str(payload.get("session_id") or labels_path.stem)
    intervals = _marker_intervals(raw_dir / f"{session_id}_markers.csv")
    if not intervals:
        return []
    segments = [item for item in payload.get("segments", []) if isinstance(item, dict)]
    added: List[str] = []
    used_ids = {str(item.get("id") or "") for item in segments}
    for condition, ranges in intervals.items():
        tags = ["heavy_traffic", "traffic_jam", "rain"] if condition == "STRESS" else ["calm_traffic"]
        for index, (start, end) in enumerate(ranges, start=1):
            if any(_overlaps(segment, start, end) for segment in segments):
                continue
            base_id = f"recovered-{condition.lower()}-{index}"
            new_id = base_id
            suffix = 2
            while new_id in used_ids:
                new_id = f"{base_id}-{suffix}"
                suffix += 1
            segments.append(
                {
                    "id": new_id,
                    "start_lsl_s": round(start, 6),
                    "end_lsl_s": round(end, 6),
                    "condition": condition,
                    "tags": tags,
                    "feeling": "",
                    "notes": "Recovered from actual protocol markers (missing auto segment).",
                    "source": "auto",
                }
            )
            used_ids.add(new_id)
            added.append(f"{condition} {start:.1f}-{end:.1f}s")
    if not added:
        return []
    segments.sort(key=lambda item: float(item.get("start_lsl_s") or 0))
    payload["segments"] = segments
    conditions = [str(item.get("condition") or "").upper() for item in segments]
    if not payload.get("condition_order") and "CALM" in conditions and "STRESS" in conditions:
        payload["condition_order"] = (
            "CALM_STRESS" if conditions.index("CALM") < conditions.index("STRESS") else "STRESS_CALM"
        )
    payload["updated_at"] = datetime.now().isoformat(timespec="seconds")
    if apply:
        temp = labels_path.with_name(labels_path.name + ".tmp")
        temp.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
        temp.replace(labels_path)
    return added


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, default=ROOT / "data")
    parser.add_argument("--apply", action="store_true", help="Write repaired label files")
    args = parser.parse_args()
    labels_dir = args.data_dir / "labels"
    raw_dir = args.data_dir / "raw"
    if not labels_dir.exists():
        print(f"labels directory not found: {labels_dir}", file=sys.stderr)
        return 1
    changes = 0
    for path in sorted(labels_dir.glob("*.json")):
        if path.name == "aliases.json":
            continue
        added = repair_file(path, raw_dir, apply=args.apply)
        if added:
            changes += 1
            action = "ADDED" if args.apply else "WOULD ADD"
            print(f"{path.name}: {action} " + ", ".join(added))
    print(f"{changes} label file(s) {'repaired' if args.apply else 'would change'}.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
