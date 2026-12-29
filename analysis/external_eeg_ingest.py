#!/usr/bin/env python3
"""Ingest and audit the external EEG dataset without exposing participant PII.

The external folder contains zipped per-participant, per-stage Muse CSV files
(classic muselsl format: timestamps, TP9, AF7, AF8, TP10, Right AUX). It is a
different protocol from NeuroDrive (emotion videos, attention tasks and eyes
open/closed baselines; no calm-vs-stress driving segments).

This script:
- maps each archive/person to a pseudonymous ID EXT01..EXTNN (mapping stays in
  git-ignored data/metadata/);
- normalises split filename prefixes and duplicate stage files;
- validates sampling rate, continuity, duration and amplifier clipping;
- safely repairs only isolated single-row timestamp glitches;
- writes anonymised CSV copies under git-ignored data/external/;
- writes reports/external_eeg_audit_report.md and .csv with NO names/emails.
"""

from __future__ import annotations

import argparse
import csv
import io
import json
import math
import re
import sys
import zipfile
from collections import defaultdict
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from neurodrive.signal_health import analyze_signal_diagnostics  # noqa: E402

DEFAULT_SOURCE = Path(r"C:\Users\Rusyaidi\Downloads\EEG data-20261229T023030Z-1-001\EEG data")
DEFAULT_OUT_DIR = ROOT / "data" / "external"
DEFAULT_MAPPING = ROOT / "data" / "metadata" / "external_eeg_mapping.json"
DEFAULT_REPORT = ROOT / "reports" / "external_eeg_audit_report.md"
DEFAULT_CSV = ROOT / "reports" / "external_eeg_audit.csv"

STAGE_RE = re.compile(
    r"(.+?)_(Emotion_Happy|Emotion_Sad|Emotion_Calm|Emotion_Fear|"
    r"Attention_NumStroop|Attention_Stroop|EC_Post|EO_Post|EC|EO)(\d*)\.csv$",
    re.IGNORECASE,
)
STAGE_CANON = {
    "emotion_happy": "emotion_happy",
    "emotion_sad": "emotion_sad",
    "emotion_calm": "emotion_calm",
    "emotion_fear": "emotion_fear",
    "attention_numstroop": "attention_numstroop",
    "attention_stroop": "attention_stroop",
    "ec_post": "ec_post",
    "eo_post": "eo_post",
    "ec": "ec",
    "eo": "eo",
}
STAGES = (
    "emotion_happy",
    "emotion_sad",
    "emotion_calm",
    "emotion_fear",
    "attention_stroop",
    "attention_numstroop",
    "ec",
    "eo",
    "ec_post",
    "eo_post",
)
EMOTION_STAGES = ("emotion_happy", "emotion_sad", "emotion_calm", "emotion_fear")
ATTENTION_STAGES = ("attention_stroop", "attention_numstroop")
CHANNEL_ORDER = ("AF7", "AF8", "TP9", "TP10")


def normalize_stage(raw: str) -> Optional[str]:
    key = str(raw or "").strip().lower()
    return STAGE_CANON.get(key)


def parse_stage_filename(filename: str) -> Tuple[str, Optional[str]]:
    match = STAGE_RE.match(Path(filename).name)
    if not match:
        return Path(filename).stem, None
    prefix = match.group(1).strip()
    stage = normalize_stage(match.group(2))
    return prefix, stage


def iter_zip_csvs(data: bytes) -> List[Tuple[str, bytes, str]]:
    """Return (file name, bytes, nested path) recursively from zip bytes."""
    out: List[Tuple[str, bytes, str]] = []
    with zipfile.ZipFile(io.BytesIO(data)) as zf:
        for name in zf.namelist():
            if name.lower().endswith(".zip"):
                out.extend(iter_zip_csvs(zf.read(name)))
            elif name.lower().endswith(".csv"):
                out.append((Path(name).name, zf.read(name), name))
    return out


def load_raw_csv_bytes(data: bytes) -> Optional[Dict[str, Any]]:
    """Parse a Muse CSV into numeric columns with basic validation."""
    text = io.TextIOWrapper(io.BytesIO(data), encoding="utf-8-sig", errors="replace", newline="")
    reader = csv.reader(text)
    try:
        header = [h.strip() for h in next(reader)]
    except StopIteration:
        return None
    lower = {h.lower(): i for i, h in enumerate(header)}
    if "timestamps" not in lower:
        return None
    channel_indices: Dict[str, int] = {}
    for channel in CHANNEL_ORDER:
        if channel.lower() not in lower:
            return None
        channel_indices[channel] = lower[channel.lower()]
    timestamps: List[float] = []
    cols: Dict[str, List[float]] = {ch: [] for ch in CHANNEL_ORDER}
    for row in reader:
        if not row:
            continue
        try:
            timestamp = float(row[0])
        except (TypeError, ValueError, IndexError):
            continue
        timestamps.append(timestamp)
        for channel, index in channel_indices.items():
            try:
                value = float(row[index])
            except (TypeError, ValueError, IndexError):
                value = float("nan")
            cols[channel].append(value)
    if len(timestamps) < 10:
        return {"error": "too few rows", "rows": len(timestamps)}
    return {"timestamps": np.asarray(timestamps, dtype=float), "cols": cols, "header": header}


def evaluate_timing(timestamps: np.ndarray) -> Dict[str, Any]:
    """Audit timestamps and safely repair only isolated single-row clock glitches."""
    ts = np.asarray(timestamps, dtype=float)
    n = len(ts)
    if n < 2:
        return {"ok": False, "reason": "too few rows", "rows": n}
    diffs = np.diff(ts)
    normal = diffs[(diffs > 0.001) & (diffs < 0.02)]
    if normal.size < max(10, int(0.5 * len(diffs))):
        return {"ok": False, "reason": "no stable 256 Hz timing", "rows": n}
    median_dt = float(np.median(normal))
    if median_dt <= 0:
        return {"ok": False, "reason": "invalid timing", "rows": n}
    fs = 1.0 / median_dt
    if not (200.0 <= fs <= 300.0):
        return {
            "ok": False,
            "reason": f"median sampling rate {fs:.1f} Hz outside 200-300 Hz",
            "rows": n,
            "fs": round(fs, 1),
        }
    # Identify isolated single-row clock glitches: the rows before and after the
    # suspect point still form a normal two-step interval.
    outliers: List[int] = []
    normal_tol = max(0.01, median_dt * 6.0)
    for index in range(1, n - 1):
        before = ts[index] - ts[index - 1]
        after = ts[index + 1] - ts[index]
        if (
            not (0.001 < before < 0.02)
            and not (0.001 < after < 0.02)
            and abs((ts[index + 1] - ts[index - 1]) - 2.0 * median_dt) <= normal_tol
        ):
            outliers.append(index)
    if len(outliers) > max(2, int(0.005 * n)):
        return {
            "ok": False,
            "reason": "unstable timestamps or excessive gaps",
            "rows": n,
            "fs": round(fs, 1),
        }
    cleaned = np.delete(ts, outliers) if outliers else ts
    clean_diffs = np.diff(cleaned)
    bad_steps = int(np.sum((clean_diffs <= 0) | (clean_diffs > max(0.05, median_dt * 8))))
    bad_fraction = bad_steps / max(1, len(clean_diffs))
    large_gaps = int(np.sum(clean_diffs > 0.05))
    gap_seconds = float(np.sum(clean_diffs[clean_diffs > 0.05])) if large_gaps else 0.0
    if bad_fraction > 0.005 or large_gaps > 5 or gap_seconds > 0.5:
        return {
            "ok": False,
            "reason": "unstable timestamps or excessive gaps",
            "rows": n,
            "fs": round(fs, 1),
            "gaps": large_gaps,
            "gap_seconds": round(gap_seconds, 2),
        }
    repaired = bool(outliers) or bad_steps > 0 or not np.all(np.diff(cleaned) > 0)
    duration = float((n - 1) * median_dt)
    return {
        "ok": True,
        "rows": n,
        "fs": round(fs, 1),
        "duration_s": round(duration, 2),
        "repaired_timestamps": repaired,
        "bad_timestamp_steps": bad_steps + 2 * len(outliers),
        "gaps": large_gaps,
        "gap_seconds": round(gap_seconds, 2),
    }


def signal_metrics(cols: Dict[str, List[float]], fs: float, duration_s: float) -> Dict[str, Any]:
    """Clip fraction and line-noise diagnostics from sampled windows."""
    matrix = np.asarray([cols[ch] for ch in CHANNEL_ORDER], dtype=float)
    finite = np.isfinite(matrix)
    total = int(finite.sum())
    if total == 0:
        return {"clip_pct": None, "line_ratio": None, "line_hz": None, "issue": "no data"}
    clip_pct = 100.0 * float(np.sum(np.abs(matrix[finite]) >= 995.0) / total)
    # Use up to 8 evenly spaced 512-sample windows for line-noise diagnostics.
    n = matrix.shape[1]
    window = 512
    issues = []
    ratios = []
    hz_list = []
    if n >= window and fs > 0:
        positions = np.linspace(0, n - window, 8).astype(int)
        for pos in positions:
            segment = matrix[:, pos:pos + window]
            if np.all(np.isfinite(segment)):
                diag = analyze_signal_diagnostics(segment, fs)
                ratios.append(float(diag["line_noise_ratio"]))
                if diag.get("line_noise_hz"):
                    hz_list.append(float(diag["line_noise_hz"]))
                if diag.get("issue") != "ok":
                    issues.append(str(diag["issue"]))
    return {
        "clip_pct": round(clip_pct, 1),
        "line_ratio": round(float(np.median(ratios)), 1) if ratios else None,
        "line_hz": max(set(hz_list), key=hz_list.count) if hz_list else None,
        "issue": ",".join(sorted(set(issues))) if issues else "ok",
    }


def analyze_candidate(data: bytes) -> Dict[str, Any]:
    parsed = load_raw_csv_bytes(data)
    if not parsed or parsed.get("error"):
        return {
            "valid": False,
            "reason": (parsed or {}).get("error", "unreadable CSV"),
            "rows": (parsed or {}).get("rows", 0),
        }
    timing = evaluate_timing(parsed["timestamps"])
    if not timing.get("ok"):
        return {"valid": False, **timing}
    metrics = signal_metrics(parsed["cols"], float(timing["fs"]), float(timing["duration_s"]))
    valid = timing["duration_s"] >= 30.0 and timing["rows"] >= 1000
    reason = "" if valid else "stage shorter than 30 s"
    return {
        "valid": bool(valid),
        "reason": reason,
        **timing,
        **metrics,
        "data": parsed["cols"],
    }


def write_anonymous_csv(path: Path, cols: Dict[str, List[float]], duration_s: float) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    n = len(cols["AF7"])
    dt = duration_s / max(1, n - 1) if n > 1 else 0.0
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["lsl_time_s", "tp9", "af7", "af8", "tp10"])
        for index in range(n):
            writer.writerow([
                f"{index * dt:.6f}",
                f"{cols['TP9'][index]:.6f}",
                f"{cols['AF7'][index]:.6f}",
                f"{cols['AF8'][index]:.6f}",
                f"{cols['TP10'][index]:.6f}",
            ])


def _clean_num(value: Any) -> Any:
    if isinstance(value, float) and (math.isnan(value) or math.isinf(value)):
        return None
    return value


def main() -> int:
    parser = argparse.ArgumentParser(description="Anonymise and audit the external EEG dataset")
    parser.add_argument("--source", type=Path, default=DEFAULT_SOURCE)
    parser.add_argument("--out-dir", type=Path, default=DEFAULT_OUT_DIR)
    parser.add_argument("--mapping", type=Path, default=DEFAULT_MAPPING)
    parser.add_argument("--report", type=Path, default=DEFAULT_REPORT)
    parser.add_argument("--csv", type=Path, default=DEFAULT_CSV)
    args = parser.parse_args()

    source = Path(args.source)
    if not source.exists():
        print(f"ERROR: source folder not found: {source}")
        return 1
    zips = sorted(source.rglob("*.zip"))
    if not zips:
        print("ERROR: no zip archives found.")
        return 1

    # Deterministic pseudonymous IDs based on sorted archive paths.
    mapping: Dict[str, Dict[str, str]] = {}
    archive_to_id: Dict[str, str] = {}
    for index, zpath in enumerate(zips, start=1):
        ext_id = f"EXT{index:02d}"
        rel = zpath.relative_to(source).as_posix()
        archive_to_id[rel] = ext_id
        mapping[ext_id] = {
            "archive_path": rel,
            "archive_name": zpath.name,
            "source_folder": zpath.parent.name,
        }
    args.mapping.parent.mkdir(parents=True, exist_ok=True)
    args.mapping.write_text(json.dumps(mapping, indent=2, ensure_ascii=False), encoding="utf-8")

    out_raw = args.out_dir / "raw"
    audit_rows: List[Dict[str, Any]] = []
    csv_records: List[Dict[str, Any]] = []

    for zpath in zips:
        ext_id = archive_to_id[zpath.relative_to(source).as_posix()]
        entries = iter_zip_csvs(zpath.read_bytes())
        by_stage: Dict[str, List[Tuple[str, bytes]]] = defaultdict(list)
        unmatched: List[str] = []
        for filename, data, nested in entries:
            prefix, stage = parse_stage_filename(filename)
            if stage is None:
                unmatched.append(filename)
                continue
            by_stage[stage].append((f"{prefix}|{Path(nested).name}", data))

        selected: Dict[str, Dict[str, Any]] = {}
        stage_notes: List[str] = []
        for stage in STAGES:
            candidates = []
            for source_name, data in by_stage.get(stage, []):
                result = analyze_candidate(data)
                result["source_name"] = source_name
                candidates.append(result)
            valid_candidates = [c for c in candidates if c.get("valid")]
            if valid_candidates:
                best = max(valid_candidates, key=lambda c: (float(c.get("duration_s", 0)), -float(c.get("clip_pct") or 0)))
                selected[stage] = best
                write_anonymous_csv(
                    out_raw / ext_id / f"{ext_id}_{stage}.csv",
                    best["data"],
                    float(best["duration_s"]),
                )
                if len(candidates) > 1:
                    stage_notes.append(f"{stage}: selected 1 of {len(candidates)} candidate file(s)")
            else:
                if candidates:
                    reasons = sorted({str(c.get("reason") or "invalid") for c in candidates})
                    stage_notes.append(f"{stage}: no valid file ({'; '.join(reasons)})")
                else:
                    stage_notes.append(f"{stage}: missing")
            for cand in candidates:
                csv_records.append({
                    "external_id": ext_id,
                    "stage": stage,
                    "source_file_ref": cand.get("source_name", ""),
                    "valid": bool(cand.get("valid")),
                    "reason": cand.get("reason", ""),
                    "rows": cand.get("rows", 0),
                    "duration_s": cand.get("duration_s"),
                    "fs_hz": cand.get("fs"),
                    "repaired_timestamps": cand.get("repaired_timestamps", False),
                    "bad_timestamp_steps": cand.get("bad_timestamp_steps"),
                    "gaps": cand.get("gaps"),
                    "clip_pct": cand.get("clip_pct"),
                    "line_ratio": cand.get("line_ratio"),
                    "line_hz": cand.get("line_hz"),
                    "signal_issue": cand.get("issue", ""),
                })

        emotion_ok = all(s in selected for s in EMOTION_STAGES)
        attention_ok = all(s in selected for s in ATTENTION_STAGES)
        total_selected_dur = sum(float(selected[s]["duration_s"]) for s in EMOTION_STAGES if s in selected)
        clip_values = [float(selected[s]["clip_pct"]) for s in EMOTION_STAGES if s in selected and selected[s].get("clip_pct") is not None]
        line_values = [float(selected[s]["line_ratio"]) for s in EMOTION_STAGES if s in selected and selected[s].get("line_ratio") is not None]
        audit_rows.append({
            "external_id": ext_id,
            "emotion_complete": emotion_ok,
            "attention_complete": attention_ok,
            "emotion_stages_valid": sum(1 for s in EMOTION_STAGES if s in selected),
            "attention_stages_valid": sum(1 for s in ATTENTION_STAGES if s in selected),
            "selected_stages": ";".join(s for s in STAGES if s in selected),
            "emotion_selected_seconds": round(total_selected_dur, 1),
            "emotion_median_clip_pct": round(float(np.median(clip_values)), 1) if clip_values else None,
            "emotion_median_line_ratio": round(float(np.median(line_values)), 1) if line_values else None,
            "emotion_high_clip_flag": bool(clip_values and max(clip_values) >= 10.0),
            "notes": "; ".join(stage_notes + ([f"unmatched files: {len(unmatched)}"] if unmatched else [])),
        })
        print(
            f"{ext_id}: emotion={audit_rows[-1]['emotion_stages_valid']}/4 "
            f"attention={audit_rows[-1]['attention_stages_valid']}/2 "
            f"selected={audit_rows[-1]['selected_stages']}",
            flush=True,
        )

    # Write audit CSV + report (no names).
    args.csv.parent.mkdir(parents=True, exist_ok=True)
    with args.csv.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(audit_rows[0].keys()))
        writer.writeheader()
        writer.writerows(audit_rows)
    with (args.out_dir / "candidate_stage_audit.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(csv_records[0].keys()))
        writer.writeheader()
        writer.writerows(csv_records)

    n = len(audit_rows)
    n_emo = sum(1 for r in audit_rows if r["emotion_complete"])
    n_att = sum(1 for r in audit_rows if r["attention_complete"])
    n_both = sum(1 for r in audit_rows if r["emotion_complete"] and r["attention_complete"])
    n_emo_lowclip = sum(1 for r in audit_rows if r["emotion_complete"] and not r["emotion_high_clip_flag"])
    lines = [
        "# External EEG Dataset Audit Report",
        "",
        f"Generated: {datetime.now().isoformat(timespec='seconds')}",
        "",
        "Anonymised audit of the external EEG dataset. No participant names, emails or questionnaire answers are included. The dataset uses a different protocol from NeuroDrive (emotion videos, Stroop/numerical Stroop attention tasks, eyes-open/closed baselines; no driving segments).",
        "",
        "## Summary",
        "",
        f"- Archives/participants: **{n}** (pseudonymous IDs EXT01–EXT{n:02d})",
        f"- Participants with all four valid emotion stages (>=30 s, stable 200–300 Hz): **{n_emo}**",
        f"- Participants with all four emotion stages and no selected stage >=10% clipped: **{n_emo_lowclip}**",
        f"- Participants with both attention tasks valid: **{n_att}**",
        f"- Participants with complete emotion + attention: **{n_both}**",
        "- Raw CSV format: classic Muse/muselsl `timestamps, TP9, AF7, AF8, TP10, Right AUX`; raw values centred around 0.",
        "- No driving CALM/STRESS labels exist in this dataset; it is usable only as additional emotion-training data (and optionally a separate attention analysis).",
        "",
        "## Per-participant audit",
        "",
        "| ID | Emotion stages | Attention stages | Selected stages | Emotion seconds | Median clip % | Max-clip flag | Notes |",
        "|---|---:|---:|---|---:|---:|---|---|",
    ]
    for row in audit_rows:
        lines.append(
            f"| {row['external_id']} | {row['emotion_stages_valid']}/4 | {row['attention_stages_valid']}/2 | "
            f"{row['selected_stages'] or '—'} | {row['emotion_selected_seconds']} | "
            f"{row['emotion_median_clip_pct'] if row['emotion_median_clip_pct'] is not None else '—'} | "
            f"{'YES' if row['emotion_high_clip_flag'] else 'no'} | {row['notes']} |"
        )
    lines += [
        "",
        "## Cleaning rules",
        "",
        "- Split filename prefixes inside one archive are grouped under that participant ID.",
        "- Duplicate stage candidates are resolved deterministically: valid candidates first, then longest duration, then lower clipping.",
        "- Isolated single-row timestamp glitches are repaired only when the rest of the file is stable at 200–300 Hz and gaps are minimal; otherwise the file is rejected.",
        "- Files with median sampling rate outside 200–300 Hz, excessive timestamp gaps, <30 s duration or unreadable CSV are rejected.",
        "- ≥10% clipping is flagged for sensitivity analysis; it does not automatically delete a participant from training.",
        "",
        "## Files",
        "",
        f"- Anonymised stage CSVs: `{out_raw.relative_to(ROOT).as_posix()}/EXTxx/` (local/git-ignored)",
        f"- Audit table: `{args.csv.relative_to(ROOT).as_posix()}`",
        f"- Candidate stage audit: `{(args.out_dir / 'candidate_stage_audit.csv').relative_to(ROOT).as_posix()}`",
        f"- Private ID mapping: `{args.mapping.relative_to(ROOT).as_posix()}` (git-ignored; do not publish)",
        "",
    ]
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"Wrote {args.report}")
    print(f"Wrote {args.csv}")
    print(f"Emotion-complete: {n_emo}/{n}; attention-complete: {n_att}/{n}; low-clip emotion: {n_emo_lowclip}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
