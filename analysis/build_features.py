#!/usr/bin/env python3
"""Build an epoch-level feature table from a NeuroDrive raw EEG recording.

Inputs:
    data/raw/<session>_eeg_raw.csv
    data/labels/<session>.json   (preferred; researcher-labelled segments)
    data/raw/<session>_markers.csv (fallback when no labels JSON is supplied)

Usage:
    python analysis/build_features.py --session-id P01_S01
    python analysis/build_features.py --session-id P01_S01 --labels data/labels/P01_S01.json
    python analysis/build_features.py --session-id P01_S01 --raw ... --markers ... --output ...

The script:
1. loads and validates the four EEG channels;
2. takes segments from the labels JSON or from CALM/STRESS markers;
3. filters each segment once (1-45 Hz band-pass, 50 Hz notch);
4. extracts 2-second epochs with a 1-second step (trim 30 s at each end);
5. rejects artifacts per epoch and writes quality flags;
6. writes features plus labels to data/processed/<session>_features.csv.

Labels are the experimental condition (CALM/STRESS and the 3-class demand
levels), never the EEG-derived anxiety heuristic.
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import sys
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from neurodrive.artifacts import ArtifactConfig, epoch_quality  # noqa: E402
from neurodrive.features import (  # noqa: E402
    CHANNELS,
    FeatureConfig,
    FeatureExtractor,
    apply_filters,
)

RAW_ALIASES = {
    "af7": ("af7", "eeg_af7", "eegaf7"),
    "af8": ("af8", "eeg_af8", "eegaf8"),
    "tp9": ("tp9", "eeg_tp9", "eegtp9"),
    "tp10": ("tp10", "eeg_tp10", "eegtp10"),
}
TIME_ALIASES = ("lsl_time_s", "timestamp", "time", "timestamp_epoch")
TAXONOMY_PATH = ROOT / "config" / "labels.json"
SEGMENT_CONDITION_ALIASES = {"CUSTOM": "OTHER", "SEGMENT": "OTHER"}


def _norm(text: str) -> str:
    return text.strip().lower().replace(" ", "_").replace("-", "_")


def load_raw(path: Path) -> Tuple[np.ndarray, np.ndarray, Dict[str, str]]:
    with path.open("r", newline="", encoding="utf-8", errors="replace") as handle:
        reader = csv.DictReader(handle)
        if not reader.fieldnames:
            raise ValueError(f"No header in {path}")
        field_map = {_norm(name): name for name in reader.fieldnames}
        selected: Dict[str, str] = {}
        for channel, aliases in RAW_ALIASES.items():
            for alias in aliases:
                if alias in field_map:
                    selected[channel] = field_map[alias]
                    break
            if channel not in selected:
                raise ValueError(f"Missing {channel} column in {path}; columns={reader.fieldnames}")
        time_column = None
        for alias in TIME_ALIASES:
            if alias in field_map:
                time_column = field_map[alias]
                break
        if time_column is None:
            raise ValueError(f"Missing time column in {path}; columns={reader.fieldnames}")

        times: List[float] = []
        channels: List[List[float]] = [[] for _ in CHANNELS]
        for row in reader:
            try:
                timestamp = float(row[time_column])
            except (TypeError, ValueError):
                continue
            values = []
            valid = True
            for channel in CHANNELS:
                try:
                    value = float(row[selected[channel.lower()]])
                except (TypeError, ValueError):
                    value = float("nan")
                if not math.isfinite(value):
                    valid = False
                values.append(value)
            if not valid:
                continue
            times.append(timestamp)
            for index, value in enumerate(values):
                channels[index].append(value)

    if len(times) < 10:
        raise ValueError(f"Too few valid samples in {path}: {len(times)}")
    order = np.argsort(np.asarray(times))
    time_array = np.asarray(times, dtype=float)[order]
    data = np.asarray([np.asarray(channel, dtype=float) for channel in channels])[:, order]
    return time_array, data, selected


def load_markers(path: Path) -> List[Tuple[float, str]]:
    if not path.exists():
        return []
    with path.open("r", newline="", encoding="utf-8", errors="replace") as handle:
        reader = csv.DictReader(handle)
        if not reader.fieldnames:
            return []
        field_map = {_norm(name): name for name in reader.fieldnames}
        marker_column = field_map.get("marker") or field_map.get("event") or field_map.get("code")
        time_column = None
        for alias in ("lsl_time_s", "timestamp", "time", "timestamp_epoch"):
            if alias in field_map:
                time_column = field_map[alias]
                break
        if marker_column is None or time_column is None:
            return []
        markers: List[Tuple[float, str]] = []
        for row in reader:
            try:
                timestamp = float(row[time_column])
            except (TypeError, ValueError):
                continue
            text = str(row[marker_column]).strip()
            if text:
                markers.append((timestamp, text))
    markers.sort(key=lambda item: item[0])
    return markers


def first_marker(markers: Sequence[Tuple[float, str]], name: str) -> float | None:
    for timestamp, marker in markers:
        if marker == name:
            return timestamp
    return None


def last_marker(markers: Sequence[Tuple[float, str]], name: str) -> float | None:
    for timestamp, marker in reversed(markers):
        if marker == name:
            return timestamp
    return None


def interval_from_markers(
    markers: Sequence[Tuple[float, str]], start_name: str, end_name: str
) -> Tuple[float, float] | None:
    start = first_marker(markers, start_name)
    end = last_marker(markers, end_name)
    if start is None or end is None or end <= start:
        return None
    return start, end


def slice_epochs(
    times: np.ndarray,
    data: np.ndarray,
    start: float,
    end: float,
    sample_rate: float,
    window_s: float,
    step_s: float,
    trim_s: float,
) -> Iterable[Tuple[int, float, float, np.ndarray]]:
    start_trimmed = start + trim_s
    end_trimmed = end - trim_s
    if end_trimmed - start_trimmed < window_s:
        return
    window_samples = int(round(window_s * sample_rate))
    step_samples = max(1, int(round(step_s * sample_rate)))
    start_index = int(np.searchsorted(times, start_trimmed, side="left"))
    end_index = int(np.searchsorted(times, end_trimmed, side="right"))
    index = start_index
    epoch_index = 0
    while index + window_samples <= end_index:
        epoch_times = times[index:index + window_samples]
        epoch = data[:, index:index + window_samples]
        yield epoch_index, float(epoch_times[0]), float(epoch_times[-1]), epoch
        epoch_index += 1
        index += step_samples


def infer_sample_rate(times: np.ndarray) -> float:
    diffs = np.diff(times)
    positive = diffs[diffs > 0]
    if positive.size == 0:
        raise ValueError("Cannot infer sample rate from timestamps")
    return float(1.0 / np.median(positive))


def load_taxonomy(path: Path = TAXONOMY_PATH) -> Dict[str, Any]:
    if path.exists():
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                return data
        except Exception:
            pass
    return {"stress_moderate_seconds": 60, "conditions": []}


def _map_condition(value: str, taxonomy: Dict[str, Any]) -> str:
    text = str(value or "").strip().upper()
    text = SEGMENT_CONDITION_ALIASES.get(text, text)
    known = {item.get("id") for item in taxonomy.get("conditions", []) if isinstance(item, dict)}
    if known and text not in known:
        return "OTHER"
    return text or "OTHER"


def _intervals_from_labels(
    labels: Dict[str, Any], taxonomy: Dict[str, Any], stress_moderate_s: float
) -> List[Dict[str, Any]]:
    intervals: List[Dict[str, Any]] = []
    segments = labels.get("segments") or []
    for index, segment in enumerate(segments):
        if not isinstance(segment, dict):
            continue
        try:
            start = float(segment.get("start_lsl_s"))
            end = float(segment.get("end_lsl_s"))
        except (TypeError, ValueError):
            continue
        if end <= start + 1.0:
            continue
        condition = _map_condition(str(segment.get("condition") or ""), taxonomy)
        label_2class = condition if condition in ("CALM", "STRESS") else ""
        intervals.append(
            {
                "segment_id": str(segment.get("id") or f"seg-{index + 1}"),
                "condition": condition,
                "label_2class": label_2class,
                "start": start,
                "end": end,
                "stress_start": start if condition == "STRESS" else None,
                "stress_moderate_s": stress_moderate_s,
            }
        )
    intervals.sort(key=lambda item: item["start"])
    return intervals


def _intervals_from_markers(
    markers: Sequence[Tuple[float, str]],
    taxonomy: Dict[str, Any],
    include_baseline: bool,
    stress_moderate_s: float,
) -> List[Dict[str, Any]]:
    intervals: List[Dict[str, Any]] = []
    calm = interval_from_markers(markers, "CALM_START", "CALM_END")
    stress = interval_from_markers(markers, "STRESS_START", "STRESS_END")
    baseline = interval_from_markers(markers, "BASELINE_START", "BASELINE_END")
    practice = interval_from_markers(markers, "PRACTICE_START", "PRACTICE_END")
    if calm:
        intervals.append(
            {
                "segment_id": "markers-CALM",
                "condition": "CALM",
                "label_2class": "CALM",
                "start": calm[0],
                "end": calm[1],
                "stress_start": None,
                "stress_moderate_s": stress_moderate_s,
            }
        )
    if stress:
        intervals.append(
            {
                "segment_id": "markers-STRESS",
                "condition": "STRESS",
                "label_2class": "STRESS",
                "start": stress[0],
                "end": stress[1],
                "stress_start": stress[0],
                "stress_moderate_s": stress_moderate_s,
            }
        )
    if include_baseline and baseline:
        intervals.append(
            {
                "segment_id": "markers-BASELINE",
                "condition": "BASELINE",
                "label_2class": "",
                "start": baseline[0],
                "end": baseline[1],
                "stress_start": None,
                "stress_moderate_s": stress_moderate_s,
            }
        )
    if practice:
        intervals.append(
            {
                "segment_id": "markers-PRACTICE",
                "condition": "PRACTICE",
                "label_2class": "",
                "start": practice[0],
                "end": practice[1],
                "stress_start": None,
                "stress_moderate_s": stress_moderate_s,
            }
        )
    intervals.sort(key=lambda item: item["start"])
    return intervals


def _labels_for_epoch(interval: Dict[str, Any], epoch_start: float) -> Tuple[str, str]:
    condition = interval["condition"]
    label_2class = interval.get("label_2class", "")
    if condition == "CALM":
        return "CALM", "CALM"
    if condition == "STRESS":
        stress_start = interval.get("stress_start")
        threshold = (stress_start if stress_start is not None else interval["start"]) + float(
            interval.get("stress_moderate_s", 60.0)
        )
        label_3class = "STRESS_MODERATE" if epoch_start < threshold else "STRESS_HIGH"
        return "STRESS", label_3class
    return label_2class, ""


def build_session_features(
    session_id: str,
    raw_path: Path,
    output_path: Path,
    markers_path: Optional[Path] = None,
    labels: Optional[Dict[str, Any]] = None,
    taxonomy: Optional[Dict[str, Any]] = None,
    window: float = 2.0,
    step: float = 1.0,
    trim: float = 30.0,
    include_baseline: bool = False,
    artifact_scale: float = 1.0,
) -> Dict[str, Any]:
    """Extract epochs for one session and write the feature CSV.

    Raises ValueError when inputs are missing or no usable segments exist.
    """
    taxonomy = taxonomy or load_taxonomy()
    stress_moderate_s = float(taxonomy.get("stress_moderate_seconds", 60))
    if not raw_path.exists():
        raise ValueError(f"raw file not found: {raw_path}")

    labels_segments = []
    if isinstance(labels, dict):
        labels_segments = labels.get("segments") or []

    if labels_segments:
        intervals = _intervals_from_labels(labels, taxonomy, stress_moderate_s)
        if not intervals:
            raise ValueError("labels JSON has no valid segments")
    else:
        if markers_path is None or not markers_path.exists():
            raise ValueError(
                "No labelled segments and no marker file. Label the session in the review dashboard "
                "or pass --markers."
            )
        markers = load_markers(markers_path)
        if not markers:
            raise ValueError(f"no markers parsed from {markers_path}")
        intervals = _intervals_from_markers(
            markers, taxonomy, include_baseline, stress_moderate_s
        )
        if not intervals:
            raise ValueError(
                "No CALM or STRESS intervals found in markers. Expected CALM_START/CALM_END and "
                "STRESS_START/STRESS_END, or use --labels."
            )

    times, data, selected = load_raw(raw_path)
    sample_rate = infer_sample_rate(times)

    extractor = FeatureExtractor(FeatureConfig())
    base_artifact = ArtifactConfig()
    artifact_config = ArtifactConfig(
        amplitude_uv_peak_to_peak=base_artifact.amplitude_uv_peak_to_peak * float(artifact_scale)
    )
    fieldnames = [
        "session_id",
        "condition",
        "label_2class",
        "label_3class",
        "segment_id",
        "segment_label",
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
    ] + extractor.primary_names

    output_path.parent.mkdir(parents=True, exist_ok=True)
    rows_written = 0
    stats: Dict[str, Any] = {
        "session_id": session_id,
        "raw_path": str(raw_path),
        "sample_rate": round(sample_rate, 2),
        "channels": selected,
        "intervals": [],
        "rows_written": 0,
        "valid_rows": 0,
    }

    with output_path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        for interval in intervals:
            condition = interval["condition"]
            start = float(interval["start"])
            end = float(interval["end"])
            start_index = int(np.searchsorted(times, start, side="left"))
            end_index = int(np.searchsorted(times, end, side="right"))
            raw_condition = data[:, start_index:end_index]
            interval_rows = 0
            interval_valid = 0
            if raw_condition.shape[1] < int(window * sample_rate):
                stats["intervals"].append(
                    {
                        "segment_id": interval.get("segment_id"),
                        "condition": condition,
                        "duration_s": round(end - start, 1),
                        "epochs": 0,
                        "valid_epochs": 0,
                        "skipped": "interval too short",
                    }
                )
                continue
            filtered_condition = apply_filters(raw_condition, sample_rate)
            filtered_index_offset = start_index
            for epoch_index, epoch_start, epoch_end, raw_epoch in slice_epochs(
                times[start_index:end_index],
                raw_condition,
                start,
                end,
                sample_rate,
                window,
                step,
                trim,
            ):
                raw_start = int(np.searchsorted(times, epoch_start, side="left"))
                raw_end = raw_start + raw_epoch.shape[1]
                filtered_epoch = filtered_condition[
                    :, raw_start - filtered_index_offset : raw_end - filtered_index_offset
                ]
                if filtered_epoch.shape[1] != raw_epoch.shape[1]:
                    continue
                # Artifact checks run on the filtered epoch for amplitude and on the
                # raw epoch for rail/saturation/flatline/NaN checks.
                quality = epoch_quality(
                    filtered_epoch,
                    CHANNELS,
                    artifact_config,
                    raw_epoch=raw_epoch,
                )
                features = extractor.extract(filtered_epoch, sample_rate, filtered=True)
                label_2class, label_3class = _labels_for_epoch(interval, epoch_start)
                artifact_flag = bool(quality["artifact_flag"])
                row = {
                    "session_id": session_id,
                    "condition": condition,
                    "label_2class": label_2class,
                    "label_3class": label_3class,
                    "segment_id": interval.get("segment_id", ""),
                    "segment_label": condition,
                    "epoch_index": epoch_index,
                    "epoch_start_lsl_s": f"{epoch_start:.6f}",
                    "epoch_end_lsl_s": f"{epoch_end:.6f}",
                    "epoch_length_s": f"{epoch_end - epoch_start:.6f}",
                    "segment_start_lsl_s": f"{start:.6f}",
                    "segment_end_lsl_s": f"{end:.6f}",
                    "valid_channel_count": quality["valid_channel_count"],
                    "bad_channels": ";".join(quality["bad_channels"]),
                    "artifact_flag": str(artifact_flag),
                    "quality_score": f"{float(quality['quality_score']):.3f}",
                }
                for name in extractor.primary_names:
                    row[name] = f"{float(features[name]):.10g}"
                writer.writerow(row)
                rows_written += 1
                interval_rows += 1
                if not artifact_flag:
                    interval_valid += 1
            stats["intervals"].append(
                {
                    "segment_id": interval.get("segment_id"),
                    "condition": condition,
                    "duration_s": round(end - start, 1),
                    "epochs": interval_rows,
                    "valid_epochs": interval_valid,
                }
            )

    stats["rows_written"] = rows_written
    stats["valid_rows"] = sum(item["valid_epochs"] for item in stats["intervals"])
    return stats


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--session-id", required=True)
    parser.add_argument("--raw", type=Path, default=None)
    parser.add_argument("--markers", type=Path, default=None)
    parser.add_argument("--labels", type=Path, default=None, help="labels JSON (preferred over markers)")
    parser.add_argument("--output", type=Path, default=None)
    parser.add_argument("--window", type=float, default=2.0)
    parser.add_argument("--step", type=float, default=1.0)
    parser.add_argument("--trim", type=float, default=30.0, help="Trim seconds at each end of a segment")
    parser.add_argument("--include-baseline", action="store_true")
    parser.add_argument(
        "--artifact-scale",
        type=float,
        default=1.0,
        help="multiply the amplitude artifact threshold (sensitivity analysis, e.g. 0.8 or 1.2)",
    )
    args = parser.parse_args()

    raw_path = args.raw or Path("data") / "raw" / f"{args.session_id}_eeg_raw.csv"
    marker_path = args.markers
    if marker_path is None:
        candidates = [
            Path("data") / "raw" / f"{args.session_id}_events.csv",
            Path("data") / "raw" / f"{args.session_id}_markers.csv",
        ]
        marker_path = next((path for path in candidates if path.exists()), candidates[0])
    output_path = args.output or Path("data") / "processed" / f"{args.session_id}_features.csv"

    labels = None
    if args.labels is not None:
        if not args.labels.exists():
            print(f"ERROR: labels file not found: {args.labels}")
            return 1
        labels = json.loads(args.labels.read_text(encoding="utf-8"))

    try:
        stats = build_session_features(
            session_id=args.session_id,
            raw_path=raw_path,
            output_path=output_path,
            markers_path=marker_path if labels is None else None,
            labels=labels,
            window=args.window,
            step=args.step,
            trim=args.trim,
            include_baseline=args.include_baseline,
            artifact_scale=args.artifact_scale,
        )
    except ValueError as exc:
        print(f"ERROR: {exc}")
        return 1

    print(f"Raw: {raw_path} ({stats['sample_rate']} Hz)")
    for interval in stats["intervals"]:
        print(
            f"  {interval['condition']}: {interval['duration_s']} s, "
            f"{interval['epochs']} epochs ({interval['valid_epochs']} valid)"
            + (f" - {interval['skipped']}" if interval.get("skipped") else "")
        )
    print(f"\nWrote {stats['rows_written']} epochs ({stats['valid_rows']} valid) to {output_path}")
    print("Labels are experimental conditions, not EEG-derived anxiety scores.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
