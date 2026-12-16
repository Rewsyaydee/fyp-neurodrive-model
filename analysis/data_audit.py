#!/usr/bin/env python3
"""Reproducible data-quality audit for the NeuroDrive FYP2 dataset.

The script is deliberately dependency-free (Python standard library only).
It reads, but never modifies, the session CSVs, the SQLite database, and the
stored model metrics.  It writes:

    reports/data_quality_report.md
    reports/data_quality_summary.json

Usage
-----
    python analysis/data_audit.py
    python analysis/data_audit.py --data-dir data --reports-dir reports

The report deliberately contains no participant names.  Participant labels are
used only in memory to compute aggregate fixture/synthetic-data indicators.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import re
import sqlite3
import statistics
import sys
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable, Sequence

SCHEMA_VERSION = "1.0"
RAW_TIMESTAMP = "Timestamp"
RAW_EEG_CHANNELS = ("EEG_AF7", "EEG_AF8", "EEG_TP9", "EEG_TP10")
BAND_COLUMNS = ("delta", "theta", "alpha", "beta", "gamma")
RAIL_VALUE = 1450.0
RAIL_TOL = 1e-6
GAP_SECONDS = 0.1
LONG_GAP_SECONDS = 1.0
COMMON_DB_FEATURES = ("FAA", "TBR", "alpha_front", "beta_frontal", "temp_asym")
NOMINAL_RATE_CANDIDATES = (512, 256, 250, 200, 128, 125, 100, 86, 64, 60, 50)

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DATA_DIR = Path("data")
DEFAULT_REPORTS_DIR = Path("reports")
DEFAULT_METRICS = Path("artifacts/models/model_metrics.json")

RAW_REQUIRED = {"Timestamp", "EEG_AF7", "EEG_AF8", "EEG_TP9", "EEG_TP10"}
BAND_REQUIRED = {
    "sequence",
    "timestamp_iso",
    "timestamp_epoch",
    "delta",
    "theta",
    "alpha",
    "gamma",
    "anxiety",
    "anxiety_label",
}


# ---------------------------------------------------------------------------
# Small generic helpers
# ---------------------------------------------------------------------------


def parse_float(value: Any) -> float | None:
    """Return a finite float, or None for blanks / non-numeric / NaN / inf."""
    if value is None:
        return None
    text = str(value).strip()
    if not text:
        return None
    try:
        number = float(text)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(number):
        return None
    return number


def parse_iso_utc(value: Any) -> datetime | None:
    """Parse an ISO-8601 timestamp, treating naive values as UTC."""
    if value is None:
        return None
    text = str(value).strip()
    if not text:
        return None
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def iso_to_epoch(value: Any) -> float | None:
    parsed = parse_iso_utc(value)
    if parsed is None:
        return None
    return parsed.timestamp()


def ratio(numerator: float, denominator: float) -> float | None:
    if denominator == 0:
        return None
    return numerator / denominator


def median_or_none(values: Iterable[float]) -> float | None:
    materialised = list(values)
    if not materialised:
        return None
    return statistics.median(materialised)


def quantile(values: Sequence[float], q: float) -> float | None:
    """Linear-interpolation quantile (same definition as numpy's default)."""
    if not values:
        return None
    ordered = sorted(values)
    if len(ordered) == 1:
        return ordered[0]
    position = (len(ordered) - 1) * q
    lower = int(math.floor(position))
    upper = int(math.ceil(position))
    if lower == upper:
        return ordered[lower]
    weight = position - lower
    return ordered[lower] + (ordered[upper] - ordered[lower]) * weight


def describe(values: Iterable[float]) -> dict[str, Any]:
    clean = [float(v) for v in values if v is not None and math.isfinite(float(v))]
    if not clean:
        return {
            "n": 0,
            "min": None,
            "q1": None,
            "median": None,
            "q3": None,
            "max": None,
            "mean": None,
        }
    return {
        "n": len(clean),
        "min": min(clean),
        "q1": quantile(clean, 0.25),
        "median": statistics.median(clean),
        "q3": quantile(clean, 0.75),
        "max": max(clean),
        "mean": statistics.fmean(clean),
    }


def safe_int(value: Any) -> int | None:
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def md_escape(value: Any) -> str:
    text = str(value)
    return text.replace("|", "\\|").replace("\n", " ")


def md_table(headers: Sequence[str], rows: Iterable[Sequence[Any]]) -> str:
    lines = [
        "| " + " | ".join(md_escape(h) for h in headers) + " |",
        "|" + "|".join("---" for _ in headers) + "|",
    ]
    for row in rows:
        lines.append("| " + " | ".join(md_escape(v) for v in row) + " |")
    return "\n".join(lines)


def infer_nominal_rate(median_rate: float | None) -> tuple[int | None, str | None]:
    """Infer a plausible nominal rate from the observed median rate.

    The recorded metadata does not state a sampling rate.  For display, map the
    observed rate to the nearest common device rate within 8%; otherwise fall
    back to rounding the median.  This is an inference, not a recorded fact.
    """
    if median_rate is None or median_rate <= 0:
        return None, None
    best_candidate = min(
        NOMINAL_RATE_CANDIDATES,
        key=lambda candidate: abs(median_rate - candidate) / candidate,
    )
    relative_error = abs(median_rate - best_candidate) / best_candidate
    if relative_error <= 0.08:
        return best_candidate, "nearest_standard_within_8pct"
    return int(round(median_rate)), "rounded_median"


def fmt_fixed(value: Any, digits: int = 4) -> str:
    if value is None:
        return "—"
    try:
        return f"{float(value):.{digits}f}"
    except (TypeError, ValueError):
        return "—"


def fmt_number(value: Any, digits: int = 2) -> str:
    if value is None:
        return "—"
    try:
        number = float(value)
    except (TypeError, ValueError):
        return str(value)
    if not math.isfinite(number):
        return "—"
    if number == 0:
        return "0"
    magnitude = abs(number)
    if magnitude >= 1e6 or magnitude < 1e-3:
        return f"{number:.3g}"
    if float(number).is_integer() and abs(number) < 1e9:
        return f"{int(number):,}"
    return f"{number:,.{digits}f}"


def fmt_pct(value: float | None, digits: int = 1) -> str:
    if value is None:
        return "—"
    return f"{value * 100:.{digits}f}%"


def fmt_dt(value: float | None) -> str:
    if value is None:
        return "—"
    if value < 1.0:
        return f"{value:.3f}"
    return f"{value:.1f}"


def display_path(path: Path) -> str:
    try:
        return path.resolve().relative_to(ROOT).as_posix()
    except ValueError:
        return path.name


def resolve_path(path: Path) -> Path:
    """Resolve a CLI path relative to the repository root, not the shell cwd."""
    return path.resolve() if path.is_absolute() else (ROOT / path).resolve()


def file_stamp(filename: str) -> str:
    """Shorten neurodrive_session_YYYYMMDD_HHMM.csv to YYYYMMDD_HHMM."""
    name = Path(filename).name
    if name.startswith("neurodrive_session_"):
        return name[len("neurodrive_session_") : -4]
    return name


# ---------------------------------------------------------------------------
# Schema / CSV reading
# ---------------------------------------------------------------------------


def clean_header(header: Sequence[str]) -> list[str]:
    return [str(item).replace("\ufeff", "").strip() for item in header]


def classify_schema(header: Sequence[str]) -> tuple[str, str]:
    columns = set(header)
    if not header:
        return "empty", "No header"
    if RAW_REQUIRED.issubset(columns):
        return "raw", f"Raw OpenMuse telemetry ({len(header)} columns)"
    if BAND_REQUIRED.issubset(columns):
        return "bandpower", f"Band-power / anxiety estimate ({len(header)} columns)"
    return "other", f"Unrecognized schema ({len(header)} columns)"


def header_signature(header: Sequence[str]) -> str:
    payload = "\x1f".join(header).encode("utf-8")
    return hashlib.sha1(payload).hexdigest()[:8]


def read_csv_rows(path: Path) -> tuple[list[str], list[list[str]], int]:
    """Read a CSV, returning header, non-blank rows, and ragged-row count."""
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.reader(handle)
        try:
            raw_header = next(reader)
        except StopIteration:
            return [], [], 0
        header = clean_header(raw_header)
        rows: list[list[str]] = []
        ragged = 0
        for raw_row in reader:
            if not raw_row:
                continue
            if len(raw_row) != len(header):
                ragged += 1
                if len(raw_row) < len(header):
                    raw_row = raw_row + [""] * (len(header) - len(raw_row))
                else:
                    raw_row = raw_row[: len(header)]
            if not any(str(cell).strip() for cell in raw_row):
                continue
            rows.append([str(cell) for cell in raw_row])
    return header, rows, ragged


def cell(row: Sequence[str], index: int | None) -> str:
    if index is None or index < 0 or index >= len(row):
        return ""
    return row[index]


@dataclass
class FileAudit:
    name: str
    size_bytes: int
    header: list[str]
    kind: str
    schema_label: str
    signature: str
    rows: int
    ragged_rows: int
    empty: bool
    duplicate_header_columns: list[str]
    payload: dict[str, Any] = field(default_factory=dict)

    def as_summary(self, include_payload: bool = True) -> dict[str, Any]:
        entry: dict[str, Any] = {
            "file": self.name,
            "kind": self.kind,
            "schema": self.schema_label,
            "signature": self.signature,
            "columns": len(self.header),
            "rows": self.rows,
            "ragged_rows": self.ragged_rows,
            "empty": self.empty,
            "size_bytes": self.size_bytes,
            "duplicate_header_columns": self.duplicate_header_columns,
        }
        if include_payload:
            entry.update(self.payload)
        return entry


# ---------------------------------------------------------------------------
# Raw telemetry audit
# ---------------------------------------------------------------------------


def audit_raw(header: Sequence[str], rows: Sequence[Sequence[str]]) -> dict[str, Any]:
    timestamp_index = header.index(RAW_TIMESTAMP) if RAW_TIMESTAMP in header else None
    measurement_indices = [i for i in range(len(header)) if i != timestamp_index]
    eeg_indices = {name: header.index(name) for name in RAW_EEG_CHANNELS if name in header}

    valid_timestamps = 0
    invalid_timestamps = 0
    min_timestamp: float | None = None
    max_timestamp: float | None = None
    previous_timestamp: float | None = None
    positive_diffs: list[float] = []
    gaps_gt_0_1 = 0
    gaps_gt_1 = 0
    max_gap: float | None = None
    nonmonotonic_steps = 0
    duplicate_timestamps = 0

    all_parsed = 0
    all_missing = 0
    all_zero = 0
    all_rail = 0

    channels = {
        name: {
            "parsed": 0,
            "missing": 0,
            "zeros": 0,
            "rails": 0,
            "min": None,
            "max": None,
        }
        for name in RAW_EEG_CHANNELS
    }

    for row in rows:
        timestamp = parse_float(cell(row, timestamp_index))
        if timestamp is None:
            invalid_timestamps += 1
        else:
            valid_timestamps += 1
            if min_timestamp is None or timestamp < min_timestamp:
                min_timestamp = timestamp
            if max_timestamp is None or timestamp > max_timestamp:
                max_timestamp = timestamp
            if previous_timestamp is not None:
                delta = timestamp - previous_timestamp
                if delta > 0:
                    positive_diffs.append(delta)
                    if delta > GAP_SECONDS:
                        gaps_gt_0_1 += 1
                    if delta > LONG_GAP_SECONDS:
                        gaps_gt_1 += 1
                    if max_gap is None or delta > max_gap:
                        max_gap = delta
                elif delta == 0:
                    duplicate_timestamps += 1
                    nonmonotonic_steps += 1
                else:
                    nonmonotonic_steps += 1
            previous_timestamp = timestamp

        for index in measurement_indices:
            value = parse_float(cell(row, index))
            if value is None:
                all_missing += 1
                continue
            all_parsed += 1
            if value == 0.0:
                all_zero += 1
            if abs(abs(value) - RAIL_VALUE) <= RAIL_TOL:
                all_rail += 1

        for channel_name, index in eeg_indices.items():
            channel = channels[channel_name]
            value = parse_float(cell(row, index))
            if value is None:
                channel["missing"] += 1
                continue
            channel["parsed"] += 1
            if value == 0.0:
                channel["zeros"] += 1
            if abs(abs(value) - RAIL_VALUE) <= RAIL_TOL:
                channel["rails"] += 1
            if channel["min"] is None or value < channel["min"]:
                channel["min"] = value
            if channel["max"] is None or value > channel["max"]:
                channel["max"] = value

    median_interval = median_or_none(positive_diffs)
    median_rate = (1.0 / median_interval) if median_interval and median_interval > 0 else None
    nominal_rate, nominal_rate_method = infer_nominal_rate(median_rate)

    for channel_name, channel in channels.items():
        parsed = channel["parsed"]
        denominator = len(rows)
        channel["zero_fraction"] = ratio(channel["zeros"], parsed)
        channel["rail_fraction"] = ratio(channel["rails"], parsed)
        channel["missing_fraction"] = ratio(channel["missing"], denominator) if denominator else None

    eeg_parsed = sum(channel["parsed"] for channel in channels.values())
    eeg_missing = sum(channel["missing"] for channel in channels.values())
    eeg_zeros = sum(channel["zeros"] for channel in channels.values())
    eeg_rails = sum(channel["rails"] for channel in channels.values())
    eeg_cells = len(rows) * len(channels)

    total_cells = len(rows) * len(measurement_indices)
    return {
        "rows": len(rows),
        "duration_s": (max_timestamp - min_timestamp)
        if min_timestamp is not None and max_timestamp is not None
        else None,
        "start_timestamp_s": min_timestamp,
        "end_timestamp_s": max_timestamp,
        "valid_timestamps": valid_timestamps,
        "invalid_timestamps": invalid_timestamps,
        "median_sample_interval_s": median_interval,
        "median_rate_hz": median_rate,
        "nominal_rate_hz": nominal_rate,
        "nominal_rate_method": nominal_rate_method,
        "gaps_gt_0_1s": gaps_gt_0_1,
        "gaps_gt_1s": gaps_gt_1,
        "max_gap_s": max_gap,
        "nonmonotonic_steps": nonmonotonic_steps,
        "duplicate_timestamps": duplicate_timestamps,
        "all_numeric_parsed_cells": all_parsed,
        "all_numeric_missing_cells": all_missing,
        "all_numeric_zero_fraction": ratio(all_zero, all_parsed),
        "all_numeric_rail_fraction": ratio(all_rail, all_parsed),
        "all_numeric_missing_fraction": ratio(all_missing, total_cells) if total_cells else None,
        "eeg_parsed_cells": eeg_parsed,
        "eeg_missing_cells": eeg_missing,
        "eeg_zero_fraction": ratio(eeg_zeros, eeg_parsed),
        "eeg_rail_fraction": ratio(eeg_rails, eeg_parsed),
        "eeg_missing_fraction": ratio(eeg_missing, eeg_cells) if eeg_cells else None,
        "eeg_totals": {
            "parsed": eeg_parsed,
            "missing": eeg_missing,
            "zeros": eeg_zeros,
            "rails": eeg_rails,
            "zero_fraction": ratio(eeg_zeros, eeg_parsed),
            "rail_fraction": ratio(eeg_rails, eeg_parsed),
            "missing_fraction": ratio(eeg_missing, eeg_cells) if eeg_cells else None,
        },
        "channels": channels,
    }


# ---------------------------------------------------------------------------
# Band-power audit
# ---------------------------------------------------------------------------


def clamp_value(value: float, lower: float = 0.0, upper: float = 100.0) -> float:
    return max(lower, min(upper, value))


def linear_score(value: float, low: float, high: float) -> float:
    if high <= low:
        return 0.0
    return clamp_value(((value - low) / (high - low)) * 100.0)


def reconstruct_anxiety_score(
    delta: float,
    theta: float,
    alpha: float,
    beta: float,
    gamma: float,
) -> float:
    """Mirror the production formula in utils/anxiety_calculator.py.

    The formula is intentionally reproduced here so the audit can quantify
    whether the recorded ``anxiety`` target is independent of the recorded
    band-power features.  It is a *reconstruction check*, not a model.
    """
    delta_power = max(delta, 0.0)
    theta_power = max(theta, 0.0)
    alpha_power = max(alpha, 0.0)
    beta_power = max(beta, 0.0)
    gamma_power = max(gamma, 0.0)

    if not any((delta_power, theta_power, alpha_power, beta_power, gamma_power)):
        return 0.0

    high_power = beta_power if beta_power > 0.0 else gamma_power
    total_power = delta_power + theta_power + alpha_power + high_power
    theta_beta_ratio = theta_power / (high_power + 1e-6)
    alpha_sum_ratio = alpha_power / (total_power + 1e-6)
    high_freq_ratio = high_power / (alpha_power + high_power + 1e-6)
    slow_wave_ratio = (delta_power + theta_power) / (total_power + 1e-6)

    tbr_score = linear_score(theta_beta_ratio, 0.6, 2.8)
    alpha_score = clamp_value((1.0 - (alpha_sum_ratio / 0.48)) * 100.0)
    high_freq_score = linear_score(high_freq_ratio, 0.28, 0.72)
    slow_wave_score = linear_score(slow_wave_ratio, 0.28, 0.72)

    return clamp_value(
        (0.35 * tbr_score)
        + (0.35 * alpha_score)
        + (0.20 * high_freq_score)
        + (0.10 * slow_wave_score)
    )


def expected_anxiety_label(score: float) -> str:
    if score < 33.0:
        return "low"
    if score < 66.0:
        return "medium"
    return "high"


def audit_bandpower(
    header: Sequence[str], rows: Sequence[Sequence[str]]
) -> tuple[dict[str, Any], dict[str, Any]]:
    index = {name: i for i, name in enumerate(header)}
    available_bands = [name for name in BAND_COLUMNS if name in index]
    band_indices = {name: index[name] for name in available_bands}

    label_counts: Counter[str] = Counter()
    missing_labels = 0
    no_signal_rows = 0
    signal_rows = 0
    band_values_all: dict[str, list[float]] = defaultdict(list)
    band_values_signal: dict[str, list[float]] = defaultdict(list)
    anxiety_all: list[float] = []
    anxiety_signal: list[float] = []
    heart_rate_nonzero = 0
    band_parsed_signal = 0
    band_zero_signal = 0
    recon_errors: list[float] = []
    label_mismatches = 0
    label_checks = 0

    sequence_values: list[int] = []
    iso_values: list[float] = []
    epoch_values: list[float] = []
    epoch_iso_pairs: list[tuple[float, float]] = []

    for row in rows:
        raw_label = cell(row, index.get("anxiety_label"))
        label = raw_label.strip().lower()
        if not label:
            missing_labels += 1
            label = "(missing)"
        label_counts[label] += 1
        is_no_signal = label == "no signal"
        is_signal = bool(label) and label not in {"no signal", "(missing)"}
        if is_no_signal:
            no_signal_rows += 1
        if is_signal:
            signal_rows += 1

        sequence = safe_int(cell(row, index.get("sequence")))
        if sequence is not None:
            sequence_values.append(sequence)

        iso_epoch = iso_to_epoch(cell(row, index.get("timestamp_iso")))
        if iso_epoch is not None:
            iso_values.append(iso_epoch)
        epoch = parse_float(cell(row, index.get("timestamp_epoch")))
        if epoch is not None:
            epoch_values.append(epoch)
        if epoch is not None and iso_epoch is not None:
            epoch_iso_pairs.append((epoch, iso_epoch))

        band_numbers: dict[str, float] = {}
        for band_name, band_index in band_indices.items():
            value = parse_float(cell(row, band_index))
            if value is None:
                continue
            band_numbers[band_name] = value
            band_values_all[band_name].append(value)
            if is_signal:
                band_values_signal[band_name].append(value)
                band_parsed_signal += 1
                if value == 0.0:
                    band_zero_signal += 1

        anxiety = parse_float(cell(row, index.get("anxiety")))
        if anxiety is not None:
            anxiety_all.append(anxiety)
            if is_signal:
                anxiety_signal.append(anxiety)
                if all(name in band_numbers for name in ("delta", "theta", "alpha")):
                    beta = band_numbers.get("beta", 0.0)
                    gamma = band_numbers.get("gamma", 0.0)
                    reconstructed = reconstruct_anxiety_score(
                        band_numbers["delta"],
                        band_numbers["theta"],
                        band_numbers["alpha"],
                        beta,
                        gamma,
                    )
                    recon_errors.append(abs(anxiety - reconstructed))
                label_checks += 1
                if label != expected_anxiety_label(anxiety):
                    label_mismatches += 1

        heart_rate = parse_float(cell(row, index.get("heart_rate")))
        if heart_rate is not None and heart_rate != 0.0:
            heart_rate_nonzero += 1

    positive_iso_diffs = [
        b - a for a, b in zip(iso_values, iso_values[1:]) if b > a
    ]
    median_interval = median_or_none(positive_iso_diffs)
    max_interval = max(positive_iso_diffs) if positive_iso_diffs else None
    gaps_gt_1 = sum(1 for delta in positive_iso_diffs if delta > LONG_GAP_SECONDS)

    sequence_steps = [b - a for a, b in zip(sequence_values, sequence_values[1:])]
    sequence_nonmonotonic = sum(1 for step in sequence_steps if step <= 0)
    sequence_gaps = sum(1 for step in sequence_steps if step > 1)
    sequence_invalid = len(rows) - len(sequence_values)

    iso_span = (max(iso_values) - min(iso_values)) if iso_values else None
    epoch_span = (max(epoch_values) - min(epoch_values)) if epoch_values else None
    epoch_scale = "unknown"
    if epoch_values:
        median_epoch = statistics.median(epoch_values)
        epoch_scale = "unix_epoch_like" if median_epoch > 1e8 else "relative_clock"

    epoch_iso_step_diffs = [
        abs((b[0] - a[0]) - (b[1] - a[1]))
        for a, b in zip(epoch_iso_pairs, epoch_iso_pairs[1:])
    ]
    epoch_iso_offset = None
    if epoch_scale == "unix_epoch_like" and epoch_iso_pairs:
        epoch_iso_offset = statistics.median(
            abs(epoch - iso_epoch) for epoch, iso_epoch in epoch_iso_pairs
        )

    summary = {
        "rows": len(rows),
        "duration_s": iso_span,
        "median_interval_s": median_interval,
        "max_interval_s": max_interval,
        "gaps_gt_1s": gaps_gt_1,
        "valid_iso_timestamps": len(iso_values),
        "invalid_iso_timestamps": len(rows) - len(iso_values),
        "sequence_first": sequence_values[0] if sequence_values else None,
        "sequence_last": sequence_values[-1] if sequence_values else None,
        "sequence_invalid": sequence_invalid,
        "sequence_nonmonotonic_steps": sequence_nonmonotonic,
        "sequence_gaps_gt_1": sequence_gaps,
        "timestamp_epoch_scale": epoch_scale,
        "iso_span_s": iso_span,
        "epoch_span_s": epoch_span,
        "epoch_iso_span_diff_s": abs(epoch_span - iso_span)
        if epoch_span is not None and iso_span is not None
        else None,
        "epoch_iso_step_median_abs_diff_s": median_or_none(epoch_iso_step_diffs),
        "epoch_vs_iso_offset_s": epoch_iso_offset,
        "label_counts": dict(sorted(label_counts.items())),
        "missing_label_rows": missing_labels,
        "no_signal_rows": no_signal_rows,
        "signal_rows": signal_rows,
        "band_medians_all": {
            name: median_or_none(values) for name, values in band_values_all.items()
        },
        "band_medians_signal": {
            name: median_or_none(values) for name, values in band_values_signal.items()
        },
        "anxiety_all": describe(anxiety_all),
        "anxiety_signal": describe(anxiety_signal),
        "heart_rate_nonzero_rows": heart_rate_nonzero,
        "band_zero_fraction_signal": ratio(band_zero_signal, band_parsed_signal),
        "anxiety_reconstruction": {
            "n": len(recon_errors),
            "median_abs_error": median_or_none(recon_errors),
            "max_abs_error": max(recon_errors) if recon_errors else None,
            "fraction_within_1e_6": ratio(
                sum(1 for error in recon_errors if error <= 1e-6), len(recon_errors)
            ),
            "fraction_within_1e_3": ratio(
                sum(1 for error in recon_errors if error <= 1e-3), len(recon_errors)
            ),
        },
        "label_threshold": {
            "checked": label_checks,
            "mismatches": label_mismatches,
            "agreement_fraction": ratio(label_checks - label_mismatches, label_checks),
        },
    }
    pool = {
        "band_values_signal": dict(band_values_signal),
        "anxiety_signal": anxiety_signal,
        "recon_errors": recon_errors,
        "label_checks": label_checks,
        "label_mismatches": label_mismatches,
    }
    return summary, pool


# ---------------------------------------------------------------------------
# Database audit
# ---------------------------------------------------------------------------


def quote_identifier(name: str) -> str:
    return '"' + name.replace('"', '""') + '"'


def read_only_connection(path: Path) -> sqlite3.Connection:
    uri = path.resolve().as_uri() + "?mode=ro"
    connection = sqlite3.connect(uri, uri=True)
    connection.row_factory = sqlite3.Row
    return connection


def feature_vector(feature_dict: dict[str, Any]) -> list[float]:
    values: list[float] = []
    for key in COMMON_DB_FEATURES:
        value = parse_float(feature_dict.get(key))
        values.append(value if value is not None else 0.0)
    return values


def euclidean(a: Sequence[float], b: Sequence[float]) -> float:
    return math.sqrt(sum((x - y) ** 2 for x, y in zip(a, b)))


def audit_database(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {"exists": False, "path": display_path(path)}

    connection = read_only_connection(path)
    try:
        table_rows = [
            dict(row)
            for row in connection.execute(
                "SELECT name, sql FROM sqlite_master "
                "WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name"
            )
        ]
        tables: dict[str, Any] = {}
        for table in table_rows:
            name = table["name"]
            columns = [
                dict(row)
                for row in connection.execute(
                    f"PRAGMA table_info({quote_identifier(name)})"
                )
            ]
            count = connection.execute(
                f"SELECT COUNT(*) AS n FROM {quote_identifier(name)}"
            ).fetchone()["n"]
            tables[name] = {
                "rows": count,
                "columns": [
                    {
                        "name": column["name"],
                        "type": column["type"],
                        "notnull": bool(column["notnull"]),
                        "primary_key": bool(column["pk"]),
                    }
                    for column in columns
                ],
            }

        session_rows = [
            dict(row)
            for row in connection.execute(
                """
                SELECT id, timestamp, participant_name, age, driving_experience,
                       self_reported_anxiety, condition, duration_seconds,
                       avg_anxiety_score, peak_anxiety,
                       LENGTH(feature_data_json) AS feature_json_length
                FROM sessions
                """
            )
        ]

        session_ids = {int(row["id"]) for row in session_rows}
        participant_labels = {
            row["participant_name"] for row in session_rows if row["participant_name"]
        }
        fixture_pattern = re.compile(
            r"test|demo|dummy|sample|alice|bob|charlie|dana|eve", re.IGNORECASE
        )
        fixture_records = sum(
            1
            for row in session_rows
            if row["participant_name"]
            and fixture_pattern.search(str(row["participant_name"]))
        )

        timestamp_strings = [str(row["timestamp"]) for row in session_rows]
        parsed_timestamps = [parse_iso_utc(value) for value in timestamp_strings]
        valid_timestamps = [value for value in parsed_timestamps if value is not None]
        timestamp_counts = Counter(timestamp_strings)
        date_counts = Counter(value[:10] for value in timestamp_strings if value)
        feature_json_lengths = [
            int(row["feature_json_length"])
            for row in session_rows
            if row["feature_json_length"] is not None
        ]

        session_data_rows = [
            dict(row)
            for row in connection.execute(
                """
                SELECT session_id, window_index, timestamp_seconds,
                       anxiety_label, feature_json
                FROM session_data
                ORDER BY session_id, window_index
                """
            )
        ]

        feature_dicts: list[dict[str, Any]] = []
        parse_errors = 0
        for row in session_data_rows:
            try:
                parsed = json.loads(row["feature_json"])
                if not isinstance(parsed, dict):
                    raise ValueError("feature_json is not an object")
                feature_dicts.append(parsed)
            except (TypeError, ValueError, json.JSONDecodeError):
                parse_errors += 1
                feature_dicts.append({})

        key_set_counts: Counter[tuple[str, ...]] = Counter(
            tuple(sorted(feature.keys())) for feature in feature_dicts
        )
        feature_keys_union = sorted(
            {key for feature in feature_dicts for key in feature.keys()}
        )

        window_label_counts = Counter(
            str(row["anxiety_label"]).strip() if row["anxiety_label"] else "(missing)"
            for row in session_data_rows
        )
        sessions_with_windows = {
            int(row["session_id"]) for row in session_data_rows
        }
        orphan_window_rows = sum(
            1 for row in session_data_rows if int(row["session_id"]) not in session_ids
        )

        canonical_features = [
            json.dumps(feature, sort_keys=True, separators=(",", ":"))
            for feature in feature_dicts
        ]
        duplicate_feature_vectors = len(canonical_features) - len(
            set(canonical_features)
        )

        rows_with_large_values = 0
        large_values_by_label: Counter[str] = Counter()
        max_abs_feature_value = 0.0
        nonfinite_feature_values = 0
        for row, feature in zip(session_data_rows, feature_dicts):
            large = False
            for value in feature.values():
                number = parse_float(value)
                if number is None:
                    if value is not None and not isinstance(value, bool):
                        nonfinite_feature_values += 1
                    continue
                magnitude = abs(number)
                if magnitude > max_abs_feature_value:
                    max_abs_feature_value = magnitude
                if magnitude > 100.0:
                    large = True
            if large:
                rows_with_large_values += 1
                large_values_by_label[str(row["anxiety_label"])] += 1

        windows_by_session: dict[int, list[dict[str, Any]]] = defaultdict(list)
        for row, feature in zip(session_data_rows, feature_dicts):
            item = dict(row)
            item["_feature"] = feature
            windows_by_session[int(row["session_id"])].append(item)

        single_label_sessions = sum(
            1
            for windows in windows_by_session.values()
            if len({window["anxiety_label"] for window in windows}) == 1
        )

        adjacent_distances: list[float] = []
        same_label_distances: list[float] = []
        different_label_distances: list[float] = []
        normalized_adjacent: list[float] = []
        normalized_same: list[float] = []
        normalized_different: list[float] = []
        normalized_labels = {"Low", "Medium", "High"}

        for windows in windows_by_session.values():
            ordered = sorted(windows, key=lambda item: item["window_index"])
            for first, second in zip(ordered, ordered[1:]):
                distance = euclidean(
                    feature_vector(first["_feature"]), feature_vector(second["_feature"])
                )
                adjacent_distances.append(distance)
                if (
                    first["anxiety_label"] in normalized_labels
                    and second["anxiety_label"] in normalized_labels
                ):
                    normalized_adjacent.append(distance)
            for first_index in range(len(ordered)):
                for second_index in range(first_index + 1, len(ordered)):
                    first = ordered[first_index]
                    second = ordered[second_index]
                    distance = euclidean(
                        feature_vector(first["_feature"]),
                        feature_vector(second["_feature"]),
                    )
                    same = first["anxiety_label"] == second["anxiety_label"]
                    if same:
                        same_label_distances.append(distance)
                    else:
                        different_label_distances.append(distance)
                    if (
                        first["anxiety_label"] in normalized_labels
                        and second["anxiety_label"] in normalized_labels
                    ):
                        if same:
                            normalized_same.append(distance)
                        else:
                            normalized_different.append(distance)

        condition_by_session = {
            int(row["id"]): row["condition"] for row in session_rows
        }
        condition_vs_label: dict[str, Counter[str]] = defaultdict(Counter)
        for row in session_data_rows:
            condition = condition_by_session.get(int(row["session_id"]), "(unknown)")
            condition_vs_label[str(condition)][str(row["anxiety_label"])] += 1

        return {
            "exists": True,
            "path": display_path(path),
            "tables": tables,
            "sessions": len(session_rows),
            "distinct_participant_labels": len(participant_labels),
            "likely_fixture_records": fixture_records,
            "conditions": dict(sorted(Counter(row["condition"] for row in session_rows).items())),
            "driving_experience": dict(
                sorted(Counter(row["driving_experience"] for row in session_rows).items())
            ),
            "self_reported_anxiety": dict(
                sorted(Counter(row["self_reported_anxiety"] for row in session_rows).items())
            ),
            "peak_anxiety": dict(
                sorted(Counter(row["peak_anxiety"] for row in session_rows).items())
            ),
            "age": describe(
                [row["age"] for row in session_rows if row["age"] is not None]
            ),
            "duration_seconds": {
                **describe(
                    [
                        row["duration_seconds"]
                        for row in session_rows
                        if row["duration_seconds"] is not None
                    ]
                ),
                "total": sum(
                    int(row["duration_seconds"])
                    for row in session_rows
                    if row["duration_seconds"] is not None
                ),
                "lt_30s": sum(
                    1
                    for row in session_rows
                    if row["duration_seconds"] is not None
                    and int(row["duration_seconds"]) < 30
                ),
            },
            "avg_anxiety_score": {
                **describe(
                    [
                        row["avg_anxiety_score"]
                        for row in session_rows
                        if row["avg_anxiety_score"] is not None
                    ]
                ),
                "zeros": sum(
                    1
                    for row in session_rows
                    if row["avg_anxiety_score"] is not None
                    and float(row["avg_anxiety_score"]) == 0.0
                ),
            },
            "timestamps": {
                "distinct_values": len(timestamp_counts),
                "distinct_dates": len(date_counts),
                "min": min(valid_timestamps).isoformat() if valid_timestamps else None,
                "max": max(valid_timestamps).isoformat() if valid_timestamps else None,
                "max_same_timestamp": max(timestamp_counts.values())
                if timestamp_counts
                else 0,
                "invalid": len(parsed_timestamps) - len(valid_timestamps),
            },
            "feature_data_json": {
                "rows": len(session_rows),
                "missing_length": len(session_rows) - len(feature_json_lengths),
                "no_usable_payload_le_20_chars": sum(
                    1 for length in feature_json_lengths if length <= 20
                ),
                "median_length_chars": median_or_none(feature_json_lengths),
            },
            "session_data": {
                "rows": len(session_data_rows),
                "sessions_with_rows": len(sessions_with_windows),
                "sessions_without_rows": len(session_ids - sessions_with_windows),
                "orphan_window_rows": orphan_window_rows,
                "label_counts": dict(sorted(window_label_counts.items())),
                "json_parse_errors": parse_errors,
                "distinct_feature_key_sets": len(key_set_counts),
                "feature_key_sets": [
                    {"rows": count, "keys": list(keys)}
                    for keys, count in key_set_counts.most_common()
                ],
                "feature_keys": feature_keys_union,
                "duplicate_feature_vectors": duplicate_feature_vectors,
                "unique_feature_vectors": len(set(canonical_features)),
                "single_label_sessions": single_label_sessions,
                "rows_with_abs_feature_gt_100": rows_with_large_values,
                "rows_with_abs_feature_gt_100_by_label": dict(
                    sorted(large_values_by_label.items())
                ),
                "max_abs_feature_value": max_abs_feature_value,
                "nonfinite_feature_values": nonfinite_feature_values,
                "adjacent_window_distance_median": median_or_none(adjacent_distances),
                "same_label_distance_median": median_or_none(same_label_distances),
                "different_label_distance_median": median_or_none(
                    different_label_distances
                ),
                "normalized_adjacent_window_distance_median": median_or_none(
                    normalized_adjacent
                ),
                "normalized_same_label_distance_median": median_or_none(
                    normalized_same
                ),
                "normalized_different_label_distance_median": median_or_none(
                    normalized_different
                ),
            },
            "condition_vs_window_label": {
                condition: dict(sorted(labels.items()))
                for condition, labels in sorted(condition_vs_label.items())
            },
            "linkage_to_csv": (
                "No session UUID, CSV filename, participant code, or device "
                "identifier column links sessions.db rows to the CSV files."
            ),
        }
    finally:
        connection.close()


# ---------------------------------------------------------------------------
# Model metrics audit
# ---------------------------------------------------------------------------


def find_training_code() -> dict[str, list[str]]:
    classifier_files: list[str] = []
    regressor_files: list[str] = []
    metric_files: list[str] = []
    excluded_parts = {"analysis", "backups", "__pycache__", ".git"}
    for path in ROOT.rglob("*.py"):
        if any(part in excluded_parts for part in path.parts):
            continue
        try:
            text = path.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        relative = display_path(path)
        if "RandomForestClassifier" in text or "GradientBoostingClassifier" in text:
            classifier_files.append(relative)
        if "RandomForestRegressor" in text:
            regressor_files.append(relative)
        if "model_metrics.json" in text or "classification_report" in text:
            metric_files.append(relative)
    return {
        "classifier_training_scripts": sorted(classifier_files),
        "regressor_training_scripts": sorted(regressor_files),
        "metric_writing_scripts": sorted(metric_files),
    }


def audit_model_metrics(path: Path, database: dict[str, Any]) -> dict[str, Any]:
    if not path.exists():
        return {"exists": False, "path": display_path(path)}

    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        return {
            "exists": True,
            "path": display_path(path),
            "parse_error": str(error),
        }

    classification_report = data.get("classification_report", {})
    confusion_labels = data.get("confusion_labels", [])
    support: dict[str, int] = {}
    for label in confusion_labels:
        value = classification_report.get(label, {}).get("support")
        if value is not None:
            support[str(label)] = int(value)

    confusion_matrix = data.get("confusion_matrix", [])
    diagonal_only = bool(confusion_matrix) and all(
        int(confusion_matrix[i][j]) == 0
        for i in range(len(confusion_matrix))
        for j in range(len(confusion_matrix))
        if i != j
    )
    accuracy = classification_report.get("accuracy")
    macro_f1 = classification_report.get("macro avg", {}).get("f1-score")

    database_label_counts = database.get("session_data", {}).get("label_counts", {})
    support_matches_database = bool(support) and all(
        support.get(label) == database_label_counts.get(label)
        for label in set(support) | set(database_label_counts)
    )

    feature_importances = data.get("feature_importances", {})
    database_feature_keys = set(database.get("session_data", {}).get("feature_keys", []))
    metric_feature_keys = set(feature_importances)
    feature_keys_match_database = bool(metric_feature_keys) and metric_feature_keys.issubset(
        database_feature_keys
    )

    cv_mean = data.get("cv_accuracy_mean")
    cv_std = data.get("cv_accuracy_std")
    class_imbalance = None
    if support:
        class_imbalance = max(support.values()) / min(support.values())

    training_code = find_training_code()
    provenance_keys = {
        "dataset",
        "dataset_hash",
        "data_hash",
        "seed",
        "split",
        "split_method",
        "trained_at",
        "git_commit",
        "n_samples",
        "feature_names",
    }
    top_level_keys = set(data.keys())
    missing_provenance = sorted(provenance_keys - top_level_keys)

    red_flags: list[str] = []
    if accuracy == 1.0 and diagonal_only:
        red_flags.append(
            "Perfect test accuracy (1.000), macro F1 = 1.000, and a diagonal-only "
            "confusion matrix are reported for a four-class problem."
        )
    if cv_mean is not None and accuracy is not None:
        red_flags.append(
            f"Test accuracy ({accuracy:.4f}) is higher than the reported cross-validation "
            f"mean ({float(cv_mean):.4f} ± {float(cv_std or 0.0):.4f}); the "
            f"{abs(float(accuracy) - float(cv_mean)):.4f} gap is unexplained."
        )
    if class_imbalance is not None and class_imbalance >= 5:
        red_flags.append(
            f"Class supports are imbalanced ({min(support.values())} to "
            f"{max(support.values())}; ratio {class_imbalance:.2f}:1), yet every "
            "minority class is classified perfectly."
        )
    if support_matches_database:
        red_flags.append(
            "The reported class supports match the sessions.db session_data label "
            "counts exactly, identifying session_data as the evaluation source."
        )
    if feature_keys_match_database:
        red_flags.append(
            "Every feature name in model_metrics.json occurs in the sessions.db "
            "feature_json payloads; the CSV band-power schema does not use these names."
        )
    if not training_code["classifier_training_scripts"]:
        red_flags.append(
            "No classifier training script is present in the repository, so the "
            "reported metrics cannot be reproduced from the checked-in code."
        )
    if training_code["regressor_training_scripts"]:
        red_flags.append(
            "The only model-training script in the repository trains a "
            "RandomForestRegressor and writes a different metric schema "
            "('rmse', 'r2_score', etc.), not the classifier metrics stored here."
        )
    if missing_provenance:
        red_flags.append(
            "The metrics file lacks provenance fields: "
            + ", ".join(missing_provenance)
            + "."
        )

    return {
        "exists": True,
        "path": display_path(path),
        "accuracy": accuracy,
        "macro_f1": macro_f1,
        "cv_accuracy_mean": cv_mean,
        "cv_accuracy_std": cv_std,
        "n_support": sum(support.values()) if support else None,
        "classes": list(confusion_labels),
        "support": support,
        "class_imbalance_ratio": class_imbalance,
        "confusion_matrix": confusion_matrix,
        "diagonal_only": diagonal_only,
        "best_params": data.get("best_params"),
        "feature_importances": feature_importances,
        "feature_keys_match_session_data": feature_keys_match_database,
        "support_matches_session_data": support_matches_database,
        "top_level_keys": sorted(top_level_keys),
        "missing_provenance_keys": missing_provenance,
        "training_code_search": training_code,
        "red_flags": red_flags,
    }


# ---------------------------------------------------------------------------
# Aggregate inspection
# ---------------------------------------------------------------------------


def inspect_file(path: Path) -> tuple[FileAudit, dict[str, Any] | None]:
    header, rows, ragged = read_csv_rows(path)
    kind, schema_label = classify_schema(header)
    duplicate_headers = sorted(
        name for name, count in Counter(header).items() if count > 1
    )
    audit = FileAudit(
        name=path.name,
        size_bytes=path.stat().st_size,
        header=header,
        kind=kind,
        schema_label=schema_label,
        signature=header_signature(header),
        rows=len(rows),
        ragged_rows=ragged,
        empty=len(rows) == 0,
        duplicate_header_columns=duplicate_headers,
    )
    pool = None
    if kind == "raw":
        audit.payload = audit_raw(header, rows)
    elif kind == "bandpower":
        audit.payload, pool = audit_bandpower(header, rows)
    else:
        audit.payload = {"columns_list": header}
    return audit, pool


def build_schema_groups(files: Sequence[FileAudit]) -> list[dict[str, Any]]:
    groups: dict[tuple[str, tuple[str, ...]], dict[str, Any]] = {}
    for audit in files:
        key = (audit.kind, tuple(audit.header))
        if key not in groups:
            groups[key] = {
                "signature": audit.signature,
                "kind": audit.kind,
                "label": audit.schema_label,
                "columns": list(audit.header),
                "file_count": 0,
                "nonempty_file_count": 0,
                "total_rows": 0,
                "files": [],
            }
        entry = groups[key]
        entry["file_count"] += 1
        entry["nonempty_file_count"] += 0 if audit.empty else 1
        entry["total_rows"] += audit.rows
        entry["files"].append(audit.name)

    ordered = sorted(
        groups.values(),
        key=lambda item: (item["kind"], len(item["columns"]), item["label"]),
    )
    for entry in ordered:
        entry["files"].sort()
    return ordered


def aggregate_raw(files: Sequence[FileAudit]) -> dict[str, Any]:
    raw_files = [audit for audit in files if audit.kind == "raw" and not audit.empty]
    total_rows = sum(audit.rows for audit in raw_files)
    total_duration = sum(
        float(audit.payload.get("duration_s") or 0.0) for audit in raw_files
    )
    rates = [
        float(audit.payload["median_rate_hz"])
        for audit in raw_files
        if audit.payload.get("median_rate_hz") is not None
    ]
    column_count_counts = Counter(len(audit.header) for audit in raw_files)
    eeg_totals = {
        "parsed": sum(
            int(audit.payload.get("eeg_totals", {}).get("parsed", 0))
            for audit in raw_files
        ),
        "missing": sum(
            int(audit.payload.get("eeg_totals", {}).get("missing", 0))
            for audit in raw_files
        ),
        "zeros": sum(
            int(audit.payload.get("eeg_totals", {}).get("zeros", 0))
            for audit in raw_files
        ),
        "rails": sum(
            int(audit.payload.get("eeg_totals", {}).get("rails", 0))
            for audit in raw_files
        ),
    }
    eeg_cells = eeg_totals["parsed"] + eeg_totals["missing"]
    eeg_totals["zero_fraction"] = ratio(eeg_totals["zeros"], eeg_totals["parsed"])
    eeg_totals["rail_fraction"] = ratio(eeg_totals["rails"], eeg_totals["parsed"])
    eeg_totals["missing_fraction"] = ratio(eeg_totals["missing"], eeg_cells)
    channel_totals = {
        channel: {"parsed": 0, "missing": 0, "zeros": 0, "rails": 0}
        for channel in RAW_EEG_CHANNELS
    }
    for audit in raw_files:
        for channel, stats in audit.payload.get("channels", {}).items():
            channel_totals[channel]["parsed"] += stats["parsed"]
            channel_totals[channel]["missing"] += stats["missing"]
            channel_totals[channel]["zeros"] += stats["zeros"]
            channel_totals[channel]["rails"] += stats["rails"]
    for channel, stats in channel_totals.items():
        stats["zero_fraction"] = ratio(stats["zeros"], stats["parsed"])
        stats["rail_fraction"] = ratio(stats["rails"], stats["parsed"])
        stats["missing_fraction"] = ratio(
            stats["missing"], stats["parsed"] + stats["missing"]
        )

    return {
        "file_count": len(raw_files),
        "total_rows": total_rows,
        "total_duration_s": total_duration,
        "median_rate_hz_range": [min(rates), max(rates)] if rates else None,
        "column_count_counts": {
            str(columns): count for columns, count in sorted(column_count_counts.items())
        },
        "eeg_totals": eeg_totals,
        "eeg_channel_totals": channel_totals,
        "files": [audit.as_summary() for audit in sorted(raw_files, key=lambda a: a.name)],
    }


def aggregate_bandpower(
    files: Sequence[FileAudit], pools: Sequence[dict[str, Any]]
) -> dict[str, Any]:
    band_files = [audit for audit in files if audit.kind == "bandpower"]
    nonempty = [audit for audit in band_files if not audit.empty]
    total_rows = sum(audit.rows for audit in band_files)
    no_signal_rows = sum(
        int(audit.payload.get("no_signal_rows", 0)) for audit in band_files
    )
    missing_label_rows = sum(
        int(audit.payload.get("missing_label_rows", 0)) for audit in band_files
    )
    signal_rows = sum(int(audit.payload.get("signal_rows", 0)) for audit in band_files)

    label_counts: Counter[str] = Counter()
    for audit in band_files:
        label_counts.update(audit.payload.get("label_counts", {}))

    pooled_bands: dict[str, list[float]] = defaultdict(list)
    pooled_anxiety: list[float] = []
    pooled_errors: list[float] = []
    label_checks = 0
    label_mismatches = 0
    heart_rate_nonzero = 0
    for pool in pools:
        for name, values in pool.get("band_values_signal", {}).items():
            pooled_bands[name].extend(values)
        pooled_anxiety.extend(pool.get("anxiety_signal", []))
        pooled_errors.extend(pool.get("recon_errors", []))
        label_checks += int(pool.get("label_checks", 0))
        label_mismatches += int(pool.get("label_mismatches", 0))
    for audit in band_files:
        heart_rate_nonzero += int(audit.payload.get("heart_rate_nonzero_rows", 0))

    timestamp_scales = Counter(
        audit.payload.get("timestamp_epoch_scale", "unknown") for audit in nonempty
    )

    return {
        "file_count": len(band_files),
        "nonempty_file_count": len(nonempty),
        "total_rows": total_rows,
        "no_signal_rows": no_signal_rows,
        "missing_label_rows": missing_label_rows,
        "signal_rows": signal_rows,
        "label_counts": dict(sorted(label_counts.items())),
        "band_medians_signal": {
            name: median_or_none(values) for name, values in pooled_bands.items()
        },
        "anxiety_signal": describe(pooled_anxiety),
        "heart_rate_nonzero_rows": heart_rate_nonzero,
        "timestamp_epoch_scales": dict(sorted(timestamp_scales.items())),
        "anxiety_reconstruction": {
            "n": len(pooled_errors),
            "median_abs_error": median_or_none(pooled_errors),
            "max_abs_error": max(pooled_errors) if pooled_errors else None,
            "fraction_within_1e_6": ratio(
                sum(1 for error in pooled_errors if error <= 1e-6),
                len(pooled_errors),
            ),
            "fraction_within_1e_3": ratio(
                sum(1 for error in pooled_errors if error <= 1e-3),
                len(pooled_errors),
            ),
        },
        "label_threshold": {
            "checked": label_checks,
            "mismatches": label_mismatches,
            "agreement_fraction": ratio(label_checks - label_mismatches, label_checks),
        },
        "files": [
            audit.as_summary() for audit in sorted(band_files, key=lambda a: a.name)
        ],
    }


def build_flags(
    inventory: dict[str, Any],
    raw: dict[str, Any],
    band: dict[str, Any],
    database: dict[str, Any],
    metrics: dict[str, Any],
) -> list[dict[str, Any]]:
    flags: list[dict[str, Any]] = []

    def add(severity: str, area: str, finding: str, evidence: str) -> None:
        flags.append(
            {
                "id": f"DQ-{len(flags) + 1:02d}",
                "severity": severity,
                "area": area,
                "finding": finding,
                "evidence": evidence,
            }
        )

    reconstruction = band.get("anxiety_reconstruction", {})
    threshold = band.get("label_threshold", {})
    if reconstruction.get("n"):
        add(
            "Critical",
            "Target leakage",
            "Recorded anxiety and anxiety_label are deterministic functions of "
            "the recorded band-power features, so supervised prediction of anxiety "
            "from those features is circular.",
            "Reconstruction from delta/theta/alpha/beta/gamma (production formula) "
            f"matches the recorded anxiety for n={reconstruction['n']} signal rows: "
            f"median abs error={fmt_number(reconstruction['median_abs_error'], 6)}, "
            f"max abs error={fmt_number(reconstruction['max_abs_error'], 6)}, "
            f"within 1e-3={fmt_pct(reconstruction['fraction_within_1e_3'])}; "
            f"label-threshold agreement={fmt_pct(threshold.get('agreement_fraction'))}.",
        )

    if metrics.get("exists") and metrics.get("accuracy") == 1.0:
        add(
            "Critical",
            "Model metrics",
            "model_metrics.json reports a perfect four-class result; it must be "
            "treated as a leakage/unreproducibility warning, not a study result.",
            f"accuracy={metrics.get('accuracy')}, macro_f1={metrics.get('macro_f1')}, "
            f"CV={fmt_number(metrics.get('cv_accuracy_mean'), 4)} ± "
            f"{fmt_number(metrics.get('cv_accuracy_std'), 4)}, "
            f"n={metrics.get('n_support')}, classes={metrics.get('classes')}.",
        )

    if metrics.get("support_matches_session_data"):
        add(
            "High",
            "Metrics provenance",
            "The metrics file is derived from sessions.db session_data, not from "
            "the CSV band-power corpus; the repository does not contain the "
            "classifier training code.",
            f"Class supports {metrics.get('support')} exactly equal session_data "
            f"label counts {database.get('session_data', {}).get('label_counts')}; "
            f"classifier scripts found={metrics.get('training_code_search', {}).get('classifier_training_scripts')}.",
        )

    session_data = database.get("session_data", {})
    if database.get("likely_fixture_records"):
        add(
            "High",
            "Sampling frame",
            "The sessions table contains many likely test/demo records and "
            "duplicated scenario templates, so it is not a representative "
            "participant sample.",
            f"{database['likely_fixture_records']} of {database.get('sessions')} session "
            f"records have test/demo-style labels; only "
            f"{database.get('distinct_participant_labels')} distinct labels for "
            f"{database.get('sessions')} sessions; max records sharing one timestamp="
            f"{database.get('timestamps', {}).get('max_same_timestamp')}.",
        )

    if session_data.get("rows_with_abs_feature_gt_100"):
        add(
            "High",
            "Feature integrity",
            "session_data mixes normalized features with raw ADC-scale values, "
            "especially for Baseline windows, which creates a trivial shortcut "
            "for any classifier.",
            f"{session_data['rows_with_abs_feature_gt_100']} of "
            f"{session_data.get('rows')} windows contain |feature|>100 "
            f"(by label: {session_data.get('rows_with_abs_feature_gt_100_by_label')}); "
            f"max |feature|={fmt_number(session_data.get('max_abs_feature_value'))}.",
        )

    if inventory.get("empty_files"):
        add(
            "High",
            "Completeness",
            "A substantial fraction of CSV files contain headers but no data rows, "
            "so the usable session count is much lower than the file count.",
            f"{inventory['empty_files']} of {inventory['csv_files']} CSV files "
            f"({fmt_pct(ratio(inventory['empty_files'], inventory['csv_files']))}) "
            "are header-only; usable raw files="
            f"{raw.get('file_count')}, usable band-power files={band.get('nonempty_file_count')}.",
        )

    if session_data.get("single_label_sessions") or session_data.get(
        "duplicate_feature_vectors"
    ):
        add(
            "High",
            "Split leakage risk",
            "session_data windows are strongly autocorrelated and sometimes "
            "duplicated; a row-wise random train/test split would leak adjacent "
            "windows across splits.",
            f"{session_data.get('single_label_sessions')} of "
            f"{session_data.get('sessions_with_rows')} sessions have a single label; "
            f"exact duplicate feature vectors={session_data.get('duplicate_feature_vectors')}; "
            f"median adjacent-window distance="
            f"{fmt_number(session_data.get('normalized_adjacent_window_distance_median'), 3)} "
            "vs different-label distance="
            f"{fmt_number(session_data.get('normalized_different_label_distance_median'), 3)}.",
        )

    eeg_totals = raw.get("eeg_totals", {})
    worst_rail_file: tuple[str, str, float] | None = None
    worst_zero_file: tuple[str, str, float] | None = None
    for audit in raw.get("files", []):
        for channel_name, stats in audit.get("channels", {}).items():
            rail_fraction = stats.get("rail_fraction")
            zero_fraction = stats.get("zero_fraction")
            if rail_fraction is not None and (
                worst_rail_file is None or rail_fraction > worst_rail_file[2]
            ):
                worst_rail_file = (audit["file"], channel_name, rail_fraction)
            if zero_fraction is not None and (
                worst_zero_file is None or zero_fraction > worst_zero_file[2]
            ):
                worst_zero_file = (audit["file"], channel_name, zero_fraction)
    if eeg_totals.get("rail_fraction"):
        details = [
            f"pooled EEG rail={fmt_pct(eeg_totals.get('rail_fraction'))}",
            f"pooled EEG zero={fmt_pct(eeg_totals.get('zero_fraction'))}",
        ]
        if worst_rail_file:
            details.append(
                f"worst file-channel rail={fmt_pct(worst_rail_file[2])} "
                f"({worst_rail_file[1]}, {file_stamp(worst_rail_file[0])})"
            )
        if worst_zero_file:
            details.append(
                f"worst file-channel zero={fmt_pct(worst_zero_file[2])} "
                f"({worst_zero_file[1]}, {file_stamp(worst_zero_file[0])})"
            )
        add(
            "High",
            "Raw EEG quality",
            "Raw EEG contains zero-dropout and rail/saturation samples; these "
            "must be rejected or interpolated before feature extraction.",
            "; ".join(details) + "; per-file values are in the report table.",
        )

    if band.get("timestamp_epoch_scales") and len(
        band.get("timestamp_epoch_scales", {})
    ) > 1:
        add(
            "High",
            "Timestamp consistency",
            "timestamp_epoch changes meaning between band-power files: some files "
            "store Unix-epoch seconds while others store a relative device clock.",
            f"observed scales={band.get('timestamp_epoch_scales')}; "
            "timestamp_iso is present but epoch-valued fields cannot be pooled "
            "without normalization.",
        )

    if band.get("heart_rate_nonzero_rows") == 0 and band.get("total_rows"):
        add(
            "Medium",
            "Sensor validity",
            "The heart_rate column is zero for every band-power row, so it cannot "
            "be used as a physiological covariate or feature.",
            f"nonzero heart_rate rows=0 of {band.get('total_rows')}.",
        )

    labels = band.get("label_counts", {})
    if labels and not {"low", "baseline"} & set(labels):
        add(
            "Medium",
            "Label coverage",
            "The band-power CSVs cover only medium/high anxiety plus no-signal "
            "rows; low and baseline classes are absent.",
            f"label counts={labels}; missing-label rows="
            f"{band.get('missing_label_rows')}; no-signal rows="
            f"{band.get('no_signal_rows')} of {band.get('total_rows')}.",
        )

    if inventory.get("schema_groups") and len(inventory["schema_groups"]) > 1:
        add(
            "Medium",
            "Schema drift",
            "Multiple incompatible CSV headers coexist (old/new raw and old/new "
            "band-power), and session_data contains several feature-key sets.",
            f"CSV schema signatures={len(inventory['schema_groups'])}; "
            f"DB feature-key sets="
            f"{session_data.get('distinct_feature_key_sets')}; empty files span "
            "both band-power generations.",
        )

    rate_range = raw.get("median_rate_hz_range")
    if rate_range and rate_range[1] / rate_range[0] > 1.5:
        add(
            "Medium",
            "Sampling rate",
            "Raw files were recorded at different sampling rates, so naive "
            "pooling mixes incompatible time axes.",
            f"median rate range={fmt_number(rate_range[0], 1)}–"
            f"{fmt_number(rate_range[1], 1)} Hz across {raw.get('file_count')} raw files.",
        )

    if database.get("session_data", {}).get("sessions_without_rows"):
        add(
            "Medium",
            "Database completeness",
            "Some sessions have metadata but no window-level rows; session-level "
            "and window-level analyses therefore use different sample sizes.",
            f"sessions={database.get('sessions')}, sessions with windows="
            f"{session_data.get('sessions_with_rows')}, without windows="
            f"{session_data.get('sessions_without_rows')}; short sessions (<30 s)="
            f"{database.get('duration_seconds', {}).get('lt_30s')}.",
        )

    if database.get("linkage_to_csv"):
        add(
            "Medium",
            "Traceability",
            "There is no explicit key linking SQLite sessions to CSV recordings, "
            "and raw CSV timestamps are relative LSL clock values without a date.",
            "sessions.db has no session UUID/CSV filename column; CSV files have "
            "no participant/session identifier; raw Timestamp is an LSL-style "
            "monotonic clock, not wall time.",
        )

    add(
        "Medium",
        "Ground truth",
        "No independent window-level criterion label is available; window labels "
        "are derived qEEG categories.",
        "sessions.self_reported_anxiety is recorded only at session level "
        f"({database.get('self_reported_anxiety', {})}) and is not linked to "
        "individual windows; session_data.anxiety_label is the model target.",
    )

    return flags


# ---------------------------------------------------------------------------
# Report rendering
# ---------------------------------------------------------------------------


def render_report(summary: dict[str, Any]) -> str:
    inventory = summary["inventory"]
    raw = summary["raw"]
    band = summary["bandpower"]
    database = summary["sessions_db"]
    metrics = summary["model_metrics"]
    flags = summary["flags"]
    session_data = database.get("session_data", {})

    lines: list[str] = []
    add = lines.append

    add("# NeuroDrive Session Data Quality Audit")
    add("")
    add(
        "Automated audit of the session recordings used by the NeuroDrive FYP2 "
        "prototype. The report is generated from the data itself; it is not a "
        "clinical validation and it does not modify the dataset."
    )
    add("")
    add(f"- **Generated (UTC):** {summary['generated_at_utc']}")
    add(f"- **Script:** `{summary['script']}`")
    add(f"- **Data directory:** `{summary['inputs']['data_dir']}`")
    add(f"- **Database:** `{summary['inputs']['db']}`")
    add(f"- **Model metrics:** `{summary['inputs']['model_metrics']}`")
    add(
        "- **Privacy:** participant names are never printed; only aggregate "
        "counts are reported."
    )
    add(
        f"- **Environment:** Python {summary['python_version']}; standard library only."
    )
    add("")

    add("## 1. Executive summary")
    add("")
    add(
        f"The corpus contains **{inventory['csv_files']} CSV files** and a "
        f"**{database.get('sessions', 0)}-session SQLite database**. Only "
        f"**{inventory['non_empty_files']} CSVs contain data rows**; "
        f"**{inventory['empty_files']} are header-only**. After schema "
        "classification, the usable corpus is "
        f"**{raw.get('file_count')} raw telemetry files** and "
        f"**{band.get('nonempty_file_count')} band-power files**."
    )
    add("")
    column_counts = raw.get("column_count_counts", {})
    raw_22_count = column_counts.get("22", 0)
    raw_15_count = column_counts.get("15", 0)
    add(
        f"- Raw telemetry: **{raw.get('total_rows', 0):,} rows**, "
        f"**{fmt_number(raw.get('total_duration_s'), 1)} s** total "
        "(sum of per-file spans), "
        f"with **{raw_22_count} current 22-column files** at 250–257 Hz and "
        f"**{raw_15_count} older 15-column files** at roughly 63–86 Hz."
    )
    add(
        f"- Band-power: **{band.get('total_rows', 0):,} rows**, of which "
        f"**{band.get('signal_rows', 0):,}** carry a signal label and "
        f"**{band.get('no_signal_rows', 0):,}** are `no signal`; "
        + (
            "no rows have a blank label."
            if band.get("missing_label_rows", 0) == 0
            else f"{band.get('missing_label_rows')} rows have a blank label."
        )
    )
    add(
        f"- Sessions database: **{database.get('sessions', 0)} sessions**, "
        f"**{session_data.get('rows', 0):,} window rows**, "
        f"**{session_data.get('sessions_with_rows', 0)} sessions with windows** "
        f"and **{session_data.get('sessions_without_rows', 0)} without**."
    )
    add(
        f"- **{len(flags)} data-quality flags** were raised, including "
        f"**{sum(1 for flag in flags if flag['severity'] == 'Critical')} critical** "
        "and "
        f"**{sum(1 for flag in flags if flag['severity'] == 'High')} high-severity** "
        "items."
    )
    add("")
    add("**Headline findings.**")
    add("")
    add(
        "1. **The band-power target is not independent of the features.** The "
        "recorded `anxiety` score can be reconstructed from the same-row "
        "`delta/theta/alpha/beta/gamma` band powers using the production formula "
        f"(n={band.get('anxiety_reconstruction', {}).get('n')}, median absolute "
        f"error={fmt_number(band.get('anxiety_reconstruction', {}).get('median_abs_error'), 6)}, "
        f"maximum absolute error={fmt_number(band.get('anxiety_reconstruction', {}).get('max_abs_error'), 6)}). "
        "The `anxiety_label` is then a fixed threshold of that score. Supervised "
        "prediction of either target from these features is circular."
    )
    add(
        "2. **The stored 100% model result is not usable as a study result.** "
        "`model_metrics.json` reports accuracy = 1.000 and macro F1 = 1.000, and "
        "its class supports match the `session_data` label counts exactly. No "
        "classifier training script is present, and the only training script in "
        "the repository produces a regressor with a different metric schema. "
        "This is a leakage warning and a reproducibility gap."
    )
    add(
        "3. **The SQLite corpus is dominated by test/demo fixtures and schema "
        "drift.** "
        f"{database.get('likely_fixture_records', 0)} of {database.get('sessions', 0)} "
        "session records carry test/demo-style participant labels; "
        f"{session_data.get('rows_with_abs_feature_gt_100', 0)} of "
        f"{session_data.get('rows', 0)} windows contain raw ADC-scale feature values "
        "(mostly Baseline), and the DB contains several different feature-key sets."
    )
    add(
        "4. **Signal and timestamp hygiene need work before modelling.** "
        f"{inventory['empty_files']} CSVs are empty, raw EEG contains both "
        "zero-dropouts and 1450-count rails, sampling rates differ between "
        "recording generations, and `timestamp_epoch` is sometimes Unix time and "
        "sometimes a relative device clock."
    )
    add("")

    add("## 2. Inventory and schema groups")
    add("")
    add(
        "All files are named `neurodrive_session_<YYYYMMDD_HHMM>.csv`. The raw "
        "and band tables below show the short stamp only; the empty-file table "
        "shows full names. A header signature is the first eight hex characters "
        "of a SHA-1 over the ordered column names."
    )
    add("")
    group_rows = [
        [
            group["signature"],
            group["label"],
            group["file_count"],
            group["nonempty_file_count"],
            f"{group['total_rows']:,}",
        ]
        for group in inventory["schema_groups"]
    ]
    add(
        md_table(
            ["Signature", "Schema", "Files", "Non-empty", "Rows"],
            group_rows,
        )
    )
    add("")
    add(
        f"**Schema drift:** {len(inventory['schema_groups'])} distinct header "
        "signatures were observed. The raw generation moved from a 15-column "
        "header (Timestamp + EEG + fNIRS/PPG + ACC/GYRO) to a 22-column header "
        "(adding quaternion and Euler orientation). The band-power generation "
        "moved from 11 columns (no `beta`, no derived ratios) to 16 columns. "
        f"The empty files span both generations: "
        f"{inventory['empty_files']} header-only files in total."
    )
    add("")
    add("### 2.1 Header-only files")
    add("")
    if inventory["empty_file_details"]:
        add(
            md_table(
                ["File", "Schema", "Columns", "Size (bytes)"],
                [
                    [
                        item["file"],
                        item["schema"],
                        item["columns"],
                        f"{item['size_bytes']:,}",
                    ]
                    for item in inventory["empty_file_details"]
                ],
            )
        )
        add("")
        add(
            "These files contain a valid header but zero data rows. They should "
            "be excluded from row counts and treated as failed/aborted captures, "
            "not as evidence of the corresponding condition."
        )
    else:
        add("No header-only CSV files were found.")
    add("")

    add("## 3. Raw telemetry audit")
    add("")
    add(
        "Definitions: **duration** is `max(Timestamp) − min(Timestamp)`; "
        "**median rate** is `1 / median(positive timestamp difference)`; "
        "**nominal rate** is inferred as the nearest common device rate within "
        "8% of the median (otherwise the rounded median) because no sampling-rate "
        "metadata is recorded; **gap** is a positive timestamp difference greater "
        "than 0.1 s. "
        "**EEG zero/rail** is computed over the four EEG channels only and uses "
        "the rail rule `abs(abs(value) − 1450) ≤ 1e-6`. `Missing %` is over all "
        "measurement cells and therefore rises when optional sensors are blank."
    )
    add("")
    raw_rows = []
    for audit in raw["files"]:
        raw_rows.append(
            [
                file_stamp(audit["file"]),
                audit["columns"],
                f"{audit['rows']:,}",
                fmt_dt(audit.get("duration_s")),
                fmt_number(audit.get("median_rate_hz"), 1),
                audit.get("nominal_rate_hz") or "—",
                audit.get("gaps_gt_0_1s", 0),
                audit.get("nonmonotonic_steps", 0),
                fmt_pct(audit.get("eeg_zero_fraction")),
                fmt_pct(audit.get("eeg_rail_fraction")),
                fmt_pct(audit.get("all_numeric_missing_fraction")),
            ]
        )
    add(
        md_table(
            [
                "File",
                "Cols",
                "Rows",
                "Duration (s)",
                "Median Hz",
                "Nominal Hz",
                "Gaps >0.1 s",
                "dt ≤0",
                "EEG zero %",
                "EEG rail %",
                "Missing %",
            ],
            raw_rows,
        )
    )
    add("")
    add(
        f"Across the {raw['file_count']} non-empty raw files, the median sampling "
        f"rate ranges from {fmt_number(raw['median_rate_hz_range'][0], 1)} to "
        f"{fmt_number(raw['median_rate_hz_range'][1], 1)} Hz. The "
        f"{raw_22_count} current 22-column files are consistent with a 256 Hz "
        f"Muse stream (some near 250 Hz); the {raw_15_count} older 15-column files "
        "are near 63–86 Hz. A fixed 256 Hz assumption would therefore mis-scale "
        "the older files."
    )
    add("")
    add(
        "The high `Missing %` values in many 22-column files come from optional "
        "fNIRS/PPG/IMU columns that are almost entirely blank, not from missing "
        "EEG: pooled EEG missingness is "
        f"{fmt_pct(raw.get('eeg_totals', {}).get('missing_fraction'))}."
    )
    add("")
    worst_gap = max(
        raw["files"],
        key=lambda audit: audit.get("max_gap_s") or 0.0,
        default=None,
    )
    total_nonmonotonic = sum(
        int(audit.get("nonmonotonic_steps", 0)) for audit in raw["files"]
    )
    if worst_gap and worst_gap.get("max_gap_s"):
        add(
            f"The largest positive timestamp gap is "
            f"{fmt_dt(worst_gap.get('max_gap_s'))} s "
            f"({file_stamp(worst_gap['file'])}); total `dt ≤ 0` steps across all "
            f"raw files = {total_nonmonotonic}. Gaps larger than 1 s: "
            f"{sum(int(audit.get('gaps_gt_1s', 0)) for audit in raw['files'])}."
        )
        add("")

    add("### 3.1 Per-channel EEG zero and rail fractions")
    add("")
    add(
        "Each cell is `zero % / rail %` for that file and channel. Values are "
        "computed over parsed numeric samples only; missing samples are excluded."
    )
    add("")
    channel_rows = []
    for audit in raw["files"]:
        channels = audit.get("channels", {})
        channel_rows.append(
            [
                file_stamp(audit["file"]),
                *[
                    f"{fmt_pct(channels.get(channel, {}).get('zero_fraction'), 1)} / "
                    f"{fmt_pct(channels.get(channel, {}).get('rail_fraction'), 1)}"
                    for channel in RAW_EEG_CHANNELS
                ],
            ]
        )
    add(md_table(["File", "AF7", "AF8", "TP9", "TP10"], channel_rows))
    add("")
    totals = raw.get("eeg_channel_totals", {})
    add("**Pooled per-channel totals (all raw files):**")
    add("")
    eeg_totals = raw.get("eeg_totals", {})
    pooled_rows = [
        [
            channel,
            f"{totals[channel]['parsed']:,}",
            fmt_pct(totals[channel]["zero_fraction"]),
            fmt_pct(totals[channel]["rail_fraction"]),
            fmt_pct(totals[channel]["missing_fraction"]),
        ]
        for channel in RAW_EEG_CHANNELS
    ]
    pooled_rows.append(
        [
            "All EEG",
            f"{eeg_totals.get('parsed', 0):,}",
            fmt_pct(eeg_totals.get("zero_fraction")),
            fmt_pct(eeg_totals.get("rail_fraction")),
            fmt_pct(eeg_totals.get("missing_fraction")),
        ]
    )
    add(
        md_table(
            ["Channel", "Parsed samples", "Zero %", "Rail %", "Missing %"],
            pooled_rows,
        )
    )
    add("")
    add(
        "The EEG columns are uncentred: typical values sit in the hundreds "
        "(approximately 700–900) rather than around zero, and 1450 behaves as an "
        "upper rail. This is consistent with raw ADC/count-like values rather "
        "than calibrated microvolts. The header does not document units, so this "
        "must be confirmed before any amplitude-based feature or clinical claim."
    )
    add("")

    add("## 4. Band-power audit")
    add("")
    add(
        "Band-power files are audited separately because their schema and cadence "
        "differ from raw telemetry. **Signal rows** are rows whose label is neither "
        "blank nor `no signal`. Medians in this section use signal rows only."
    )
    add("")
    band_rows = []
    for audit in band["files"]:
        if audit["empty"]:
            band_rows.append(
                [
                    file_stamp(audit["file"]),
                    "0",
                    "—",
                    "—",
                    "—",
                    "—",
                    "—",
                    "—",
                    "header only",
                ]
            )
            continue
        labels = audit.get("label_counts", {})
        band_rows.append(
            [
                file_stamp(audit["file"]),
                f"{audit['rows']:,}",
                fmt_dt(audit.get("duration_s")),
                fmt_number(audit.get("median_interval_s"), 3),
                labels.get("high", 0),
                labels.get("medium", 0),
                labels.get("low", 0),
                audit.get("no_signal_rows", 0),
                fmt_number(audit.get("epoch_iso_span_diff_s"), 3),
            ]
        )
    add(
        md_table(
            [
                "File",
                "Rows",
                "Duration (s)",
                "Median interval (s)",
                "high",
                "medium",
                "low",
                "no signal",
                "Epoch−ISO span (s)",
            ],
            band_rows,
        )
    )
    add("")
    add("### 4.1 Label distribution")
    add("")
    add(
        md_table(
            ["Label", "Rows", "Share of all band rows"],
            [
                [
                    label,
                    f"{count:,}",
                    fmt_pct(ratio(count, band["total_rows"])),
                ]
                for label, count in sorted(
                    band["label_counts"].items(),
                    key=lambda item: (-item[1], item[0]),
                )
            ],
        )
    )
    add("")
    add(
        f"No blank labels were found in non-empty band files "
        f"({band.get('missing_label_rows', 0)} blank rows), but "
        f"{band.get('no_signal_rows', 0)} rows carry the explicit `no signal` "
        f"label ({fmt_pct(ratio(band.get('no_signal_rows', 0), band.get('total_rows', 0)))} "
        "of all band rows). The CSVs contain no `low` and no `baseline` rows, so "
        "the CSV label space is not the same as the DB label space."
    )
    add("")
    add("### 4.2 Band-power medians and anxiety distribution")
    add("")
    medians = band.get("band_medians_signal", {})
    add(
        md_table(
            ["Band / derived value", "Median (signal rows)"],
            [
                [name, fmt_number(medians.get(name), 3)]
                for name in ("delta", "theta", "alpha", "beta", "gamma")
                if name in medians
            ],
        )
    )
    add("")
    anxiety = band.get("anxiety_signal", {})
    add(
        f"Anxiety over signal rows: n={anxiety.get('n', 0)}, "
        f"median={fmt_number(anxiety.get('median'), 2)}, "
        f"IQR={fmt_number(anxiety.get('q1'), 2)}–{fmt_number(anxiety.get('q3'), 2)}, "
        f"range={fmt_number(anxiety.get('min'), 2)}–{fmt_number(anxiety.get('max'), 2)}. "
        "The observed range never enters the `low` band (<33), which is consistent "
        "with the absence of low labels."
    )
    add("")
    add(
        f"`heart_rate` is nonzero in **{band.get('heart_rate_nonzero_rows', 0)}** "
        f"of {band.get('total_rows', 0)} band rows; it is effectively absent."
    )
    add("")

    add("### 4.3 Target-derivation check (leakage)")
    add("")
    reconstruction = band.get("anxiety_reconstruction", {})
    threshold = band.get("label_threshold", {})
    add(
        "The production heuristic in `utils/anxiety_calculator.py` computes the anxiety "
        "score from theta/beta, alpha/sum, high-frequency and slow-wave ratios. "
        "The audit re-implements that formula and compares it with the recorded "
        "`anxiety` column:"
    )
    add("")
    add(
        md_table(
            ["Check", "Result"],
            [
                ["Rows compared", f"{reconstruction.get('n', 0):,}"],
                [
                    "Median absolute reconstruction error",
                    fmt_number(reconstruction.get("median_abs_error"), 8),
                ],
                [
                    "Maximum absolute reconstruction error",
                    fmt_number(reconstruction.get("max_abs_error"), 8),
                ],
                [
                    "Share within 1e-6",
                    fmt_pct(reconstruction.get("fraction_within_1e_6")),
                ],
                [
                    "Share within 1e-3",
                    fmt_pct(reconstruction.get("fraction_within_1e_3")),
                ],
                [
                    "Label/threshold agreement",
                    f"{fmt_pct(threshold.get('agreement_fraction'))} "
                    f"({threshold.get('checked', 0) - threshold.get('mismatches', 0):,}"
                    f"/{threshold.get('checked', 0):,})",
                ],
            ],
        )
    )
    add("")
    add(
        "This is a deterministic reconstruction, not a learned relationship. "
        "Consequently, `anxiety` and `anxiety_label` in these CSVs are derived "
        "columns, and any classifier trained on the same-row band powers to "
        "predict them is solving a circular task. Such a model cannot be "
        "interpreted as detecting anxiety."
    )
    add("")
    add("### 4.4 Timestamp semantics")
    add("")
    add(
        f"Observed `timestamp_epoch` scales: "
        f"`{band.get('timestamp_epoch_scales')}`. The 2026-10-21 file stores "
        "Unix-epoch seconds; the 2026-06-01 and 2026-11-11 files store a relative "
        "device clock. `timestamp_iso` is present in all files and is the only "
        "comparable time field. Epoch/ISO span differences are shown in the table "
        "above; they are small for the Unix-like file and reflect drift for the "
        "relative-clock files."
    )
    add("")

    add("## 5. SQLite session database")
    add("")
    add(
        f"Database: `{database.get('path')}`. It was opened read-only. "
        "Participant names were used only to compute counts and are not included "
        "in this report or the JSON summary."
    )
    add("")
    add("### 5.1 Schema and table sizes")
    add("")
    schema_rows = []
    for table_name, table in database.get("tables", {}).items():
        schema_rows.append(
            [
                table_name,
                f"{table['rows']:,}",
                len(table["columns"]),
                ", ".join(column["name"] for column in table["columns"]),
            ]
        )
    add(md_table(["Table", "Rows", "Columns", "Column names"], schema_rows))
    add("")
    add("### 5.2 Sessions summary")
    add("")
    duration = database.get("duration_seconds", {})
    age = database.get("age", {})
    avg_anxiety = database.get("avg_anxiety_score", {})
    add(
        md_table(
            ["Metric", "Value"],
            [
                ["Session records", f"{database.get('sessions', 0):,}"],
                [
                    "Distinct participant labels",
                    f"{database.get('distinct_participant_labels', 0):,}",
                ],
                [
                    "Likely test/demo records",
                    f"{database.get('likely_fixture_records', 0):,} "
                    f"({fmt_pct(ratio(database.get('likely_fixture_records', 0), database.get('sessions', 0)))})",
                ],
                ["Conditions", str(database.get("conditions", {}))],
                ["Driving experience", str(database.get("driving_experience", {}))],
                [
                    "Self-reported anxiety",
                    str(database.get("self_reported_anxiety", {})),
                ],
                ["Peak anxiety labels", str(database.get("peak_anxiety", {}))],
                [
                    "Age (median, range)",
                    f"{fmt_number(age.get('median'), 1)} "
                    f"({fmt_number(age.get('min'), 1)}–{fmt_number(age.get('max'), 1)})",
                ],
                [
                    "Duration, s (median, IQR, range)",
                    f"{fmt_number(duration.get('median'), 1)}; "
                    f"{fmt_number(duration.get('q1'), 1)}–{fmt_number(duration.get('q3'), 1)}; "
                    f"{fmt_number(duration.get('min'), 1)}–{fmt_number(duration.get('max'), 1)}",
                ],
                ["Total recorded duration, s", fmt_number(duration.get("total"), 0)],
                [
                    "Sessions shorter than 30 s",
                    f"{duration.get('lt_30s', 0):,}",
                ],
                [
                    "Average anxiety score (median, range)",
                    f"{fmt_number(avg_anxiety.get('median'), 3)} "
                    f"({fmt_number(avg_anxiety.get('min'), 3)}–{fmt_number(avg_anxiety.get('max'), 3)})",
                ],
                [
                    "Sessions with average anxiety = 0",
                    f"{avg_anxiety.get('zeros', 0):,} of {database.get('sessions', 0):,}",
                ],
                [
                    "Distinct session timestamps",
                    f"{database.get('timestamps', {}).get('distinct_values', 0):,}",
                ],
                [
                    "Maximum records sharing one timestamp",
                    f"{database.get('timestamps', {}).get('max_same_timestamp', 0):,}",
                ],
                [
                    "Timestamps (min–max)",
                    f"{database.get('timestamps', {}).get('min')} – "
                    f"{database.get('timestamps', {}).get('max')}",
                ],
                [
                    "Sessions with no usable feature payload (≤20 chars)",
                    f"{database.get('feature_data_json', {}).get('no_usable_payload_le_20_chars', 0):,}",
                ],
            ],
        )
    )
    add("")
    add(
        "The concentration of identical timestamps, repeated scenario templates, "
        "and test/demo-style labels is consistent with fixture/simulated records "
        "rather than independent participant sessions. Because names are "
        "redacted, the exact composition is available only as aggregate counts "
        "in the JSON summary."
    )
    add("")

    add("### 5.3 Window-level data (`session_data`)")
    add("")
    add(
        md_table(
            ["Metric", "Value"],
            [
                ["Window rows", f"{session_data.get('rows', 0):,}"],
                [
                    "Sessions with window rows",
                    f"{session_data.get('sessions_with_rows', 0):,}",
                ],
                [
                    "Sessions without window rows",
                    f"{session_data.get('sessions_without_rows', 0):,}",
                ],
                [
                    "Window label counts",
                    str(session_data.get("label_counts", {})),
                ],
                [
                    "Distinct feature-key sets",
                    f"{session_data.get('distinct_feature_key_sets', 0):,}",
                ],
                [
                    "Exact duplicate feature vectors",
                    f"{session_data.get('duplicate_feature_vectors', 0):,}",
                ],
                [
                    "Single-label sessions",
                    f"{session_data.get('single_label_sessions', 0):,} of "
                    f"{session_data.get('sessions_with_rows', 0):,}",
                ],
                [
                    "Windows with |feature| > 100",
                    f"{session_data.get('rows_with_abs_feature_gt_100', 0):,} "
                    f"({session_data.get('rows_with_abs_feature_gt_100_by_label', {})})",
                ],
                [
                    "Maximum |feature|",
                    fmt_number(session_data.get("max_abs_feature_value")),
                ],
                [
                    "JSON parse errors",
                    f"{session_data.get('json_parse_errors', 0):,}",
                ],
            ],
        )
    )
    add("")
    variants = session_data.get("feature_key_sets", [])
    if variants:
        add(
            "**Feature payload variants.** The feature JSON is not one stable "
            "schema. The largest variants are:"
        )
        add("")
        add(
            md_table(
                ["Rows", "Key count", "Keys"],
                [
                    [
                        f"{variant['rows']:,}",
                        len(variant["keys"]),
                        ", ".join(variant["keys"]),
                    ]
                    for variant in variants[:4]
                ],
            )
        )
        add("")
    add(
        "ADC-scale values are concentrated in Baseline-labelled windows: "
        f"{session_data.get('rows_with_abs_feature_gt_100_by_label', {}).get('Baseline', 0)} "
        f"of {session_data.get('label_counts', {}).get('Baseline', 0)} Baseline "
        "windows have at least one |feature| > 100 "
        f"({session_data.get('rows_with_abs_feature_gt_100_by_label', {})}). "
        "The other labels contain values in a small normalized range, so a "
        "classifier can separate Baseline from the rest on value scale alone; "
        "this is a shortcut, not physiology."
    )
    add("")
    condition_table = database.get("condition_vs_window_label", {})
    if condition_table:
        add("**Condition × window-label cross-tab.**")
        add("")
        all_labels = sorted(
            {label for counts in condition_table.values() for label in counts}
        )
        add(
            md_table(
                ["Condition", *all_labels, "Total"],
                [
                    [
                        condition,
                        *[counts.get(label, 0) for label in all_labels],
                        sum(counts.values()),
                    ]
                    for condition, counts in condition_table.items()
                ],
            )
        )
        add("")
        baseline_condition = condition_table.get("Baseline", {})
        if baseline_condition:
            add(
                "Condition does not map cleanly onto window label: the "
                f"`Baseline` condition contributes {baseline_condition.get('Baseline', 0)} "
                f"`Baseline` windows, {baseline_condition.get('Low', 0)} `Low`, "
                f"{baseline_condition.get('Medium', 0)} `Medium` and "
                f"{baseline_condition.get('High', 0)} `High` windows. Condition and "
                "target therefore need an explicit, documented mapping before either "
                "is used as a supervised label."
            )
            add("")
    add("### 5.4 Database ↔ CSV linkage")
    add("")
    add(
        "There is no session UUID, CSV filename, participant code, or device "
        "identifier in either the `sessions` table or the CSV headers. Raw CSV "
        "timestamps are LSL-style relative clocks without a date. The database "
        "and the CSV corpus therefore cannot be joined row-for-row from the data "
        "alone; any linkage requires external recording notes. The database has "
        f"{database.get('sessions', 0)} session rows, while the CSV corpus has "
        f"{inventory['csv_files']} files, so the two collections are not "
        "one-to-one in size either."
    )
    add("")

    add("## 6. Model metrics and leakage assessment")
    add("")
    if metrics.get("exists"):
        add(
            md_table(
                ["Metric", "Reported value"],
                [
                    ["Accuracy", fmt_fixed(metrics.get("accuracy"), 4)],
                    ["Macro F1", fmt_fixed(metrics.get("macro_f1"), 4)],
                    [
                        "CV accuracy",
                        f"{fmt_fixed(metrics.get('cv_accuracy_mean'), 4)} ± "
                        f"{fmt_fixed(metrics.get('cv_accuracy_std'), 4)}",
                    ],
                    ["Evaluation rows (support)", f"{metrics.get('n_support', 0):,}"],
                    ["Classes", ", ".join(metrics.get("classes", []))],
                    [
                        "Class support",
                        str(metrics.get("support", {})),
                    ],
                    [
                        "Largest/smallest class ratio",
                        fmt_number(metrics.get("class_imbalance_ratio"), 2),
                    ],
                    [
                        "Confusion matrix diagonal only",
                        str(metrics.get("diagonal_only")),
                    ],
                    [
                        "Supports match session_data exactly",
                        str(metrics.get("support_matches_session_data")),
                    ],
                    [
                        "Feature names match session_data",
                        str(metrics.get("feature_keys_match_session_data")),
                    ],
                ],
            )
        )
        add("")
        add(
            "**Why this is a leakage warning, not a result.**"
        )
        add("")
        for item in metrics.get("red_flags", []):
            add(f"- {item}")
        add("")
        add(
            "The feature-importance names (`FAA`, `beta_frontal`, `beta_asym`, "
            "`theta`, `af7_a`, `TBR`, `temp_asym`, `alpha_front`) match the "
            "`session_data.feature_json` keys, and the class supports match the "
            "`session_data` label counts exactly. The CSV band-power corpus has "
            f"only {band.get('signal_rows', 0):,} signal rows, so the "
            f"{metrics.get('n_support', 0):,}-window metrics cannot be reproduced "
            "from it. The metrics are therefore internally consistent "
            "with the database, but not with the CSV band-power schema and not "
            "reproducible from checked-in code. "
            "The 377 five-key Baseline windows lack `beta_asym`, `theta` and "
            "`af7_a`, so an eight-feature model also requires an undocumented "
            "imputation step. The 100% score should be omitted from the paper or "
            "reported only as a failed/leaky baseline with an explicit explanation."
        )
    else:
        add("No model metrics file was found.")
    add("")

    add("## 7. Data-quality flags")
    add("")
    add(
        "Severity is defined as follows: **Critical** invalidates a reported "
        "scientific claim; **High** materially biases analysis or prevents "
        "reuse; **Medium** requires cleaning, harmonization, or metadata; "
        "**Low** is a documentation/quality improvement."
    )
    add("")
    add(
        md_table(
            ["ID", "Severity", "Area", "Finding"],
            [
                [flag["id"], flag["severity"], flag["area"], flag["finding"]]
                for flag in flags
            ],
        )
    )
    add("")
    add("Evidence for each flag is recorded in `reports/data_quality_summary.json`.")
    add("")

    add("## 8. Implications for FYP2")
    add("")
    add(
        "1. **Do not report the stored 100% classification accuracy as a result.** "
        "It is a perfect four-class score on 2,089 windows, with class supports "
        "that exactly match the SQLite window labels, no classifier training "
        "script, and a dataset dominated by fixtures. Present it only as a "
        "leakage case study if at all."
    )
    add(
        "2. **Separate target construction from feature construction.** The CSV "
        "`anxiety` and `anxiety_label` columns are deterministic functions of "
        "the same-row band powers. If the paper needs a supervised anxiety "
        "detector, the label must come from an independent criterion (validated "
        "self-report, observer rating, or a pre-registered task manipulation), "
        "and the features must not include the target formula or its inputs "
        "without an explicit, defensible protocol."
    )
    add(
        "3. **Use participant- and session-grouped, time-ordered evaluation.** "
        "Windows from one session are highly autocorrelated; random row splits "
        "leak information. Report leave-one-participant-out or leave-one-session-out "
        "cross-validation, with a held-out participant set. Report per-fold "
        "metrics, confidence intervals, and class support for every fold."
    )
    add(
        "4. **Clean the raw signal before feature extraction.** Define and report "
        "rules for zero-dropout, 1450-count rail, missing channels, DC offset, "
        "filtering, and resampling. The current raw files mix 15/22-column "
        "generations and 63–86/250–257 Hz rates; this must be harmonized to one "
        "sampling grid before any pooled analysis. Exclude the "
        f"{inventory['empty_files']} header-only files and document every exclusion."
    )
    add(
        "5. **Treat the SQLite corpus as engineering test data, not a participant "
        "sample.** "
        f"Only {database.get('sessions', 0)} session records exist, "
        f"{database.get('likely_fixture_records', 0)} carry test/demo-style labels, "
        f"{database.get('timestamps', {}).get('max_same_timestamp', 0)} share one "
        f"timestamp, and {session_data.get('sessions_without_rows', 0)} have no "
        "window rows. Recruit real participants, counterbalance conditions, record "
        "a pseudonymous participant ID in both the database and the CSV, and "
        "pre-register exclusion rules. A power analysis should determine the target "
        "sample size; the current corpus cannot support one."
    )
    add(
        "6. **Fix metadata and timestamp provenance.** Store UTC ISO timestamps and "
        "a monotonically increasing sample index in every file; record device, "
        "firmware/app version, units, sampling rate, and a session UUID. Add a "
        "foreign key from `session_data`/CSV rows to the session record. Without "
        "this, the CSV and DB cannot be audited as one dataset."
    )
    add(
        "7. **Report data quality as part of the paper.** Include this audit as an "
        "appendix or supplementary table: file/session counts, missingness, "
        "artifact rates, class balance, exclusions, and the leakage check. State "
        "clearly that the qEEG anxiety score is a heuristic, not a clinical "
        "measure, and that no clinical validity is claimed."
    )
    add("")

    add("## 9. Reproducibility and definitions")
    add("")
    add("- Run `python analysis/data_audit.py` from the repository root.")
    add(
        "- The script uses only the Python standard library and reads the data "
        "read-only (`sessions.db` is opened with SQLite `mode=ro`)."
    )
    add(
        "- Outputs: `reports/data_quality_report.md` (this file) and "
        "`reports/data_quality_summary.json` (machine-readable aggregates)."
    )
    add("- **Zero fraction:** count of exact `0.0` values divided by parsed numeric values.")
    add(
        "- **Rail fraction:** count of values with `abs(abs(value) - 1450) <= 1e-6` "
        "divided by parsed numeric values. This threshold is applied to EEG channels; "
        "other channels are summarized but the rail is not physiologically meaningful "
        "for them."
    )
    add(
        "- **Missing fraction:** blank/non-numeric cells divided by the relevant "
        "cell count. Missing is not the same as zero."
    )
    add(
        "- **Duration:** `max(timestamp) - min(timestamp)`, robust to small "
        "non-monotonic timestamp steps. Median rate uses positive differences only."
    )
    add(
        "- **Signal rows (band-power):** rows whose `anxiety_label` is not blank "
        "and not `no signal`."
    )
    add(
        "- **Likely fixture records:** count of session labels containing "
        "`test`, `demo`, `dummy`, `sample`, or one of five fixed demonstrator-style "
        "labels. This is a heuristic flag, not a factual claim about any "
        "individual; no names are output."
    )
    add(
        "- **Anxiety reconstruction:** the exact production heuristic from "
        "`utils/anxiety_calculator.py` is re-evaluated from the recorded bands. It is a "
        "data-provenance check, not a model fit."
    )
    add("")

    add("## 10. Limitations")
    add("")
    add(
        "- The audit is header- and value-level. It does not perform spectral, "
        "EOG/EMG, motion, or cardiac artifact classification beyond zero/rail and "
        "missingness checks."
    )
    add(
        "- Raw timestamps are relative LSL-style clocks. Duration and rate are "
        "derived from those clocks; small non-monotonic steps are counted but not "
        "corrected."
    )
    add(
        "- The fixture classification is based on participant-label patterns. It "
        "is reported only in aggregate and may over- or under-count records; the "
        "underlying names are intentionally not exposed."
    )
    add(
        "- The metrics provenance conclusion is based on exact support/feature-key "
        "matches and the absence of classifier code, not on executing the original "
        "(missing) training pipeline."
    )
    add(
        "- No clinical validation, diagnosis, or participant-level inference is "
        "performed or implied by this audit."
    )
    add("")

    add("---")
    add("")
    add(
        "Generated by `analysis/data_audit.py`. If the data changes, re-run the "
        "script; do not hand-edit the generated tables."
    )
    add("")
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Audit NeuroDrive session data and generate a data-quality report."
    )
    parser.add_argument(
        "--data-dir",
        type=Path,
        default=DEFAULT_DATA_DIR,
        help=f"Directory containing session CSVs and sessions.db (default: {DEFAULT_DATA_DIR})",
    )
    parser.add_argument(
        "--reports-dir",
        type=Path,
        default=DEFAULT_REPORTS_DIR,
        help=f"Directory for generated report files (default: {DEFAULT_REPORTS_DIR})",
    )
    parser.add_argument(
        "--db",
        type=Path,
        default=None,
        help="Path to sessions.db (default: <data-dir>/sessions.db)",
    )
    parser.add_argument(
        "--metrics",
        type=Path,
        default=DEFAULT_METRICS,
        help="Path to model_metrics.json (default: artifacts/models/model_metrics.json)",
    )
    parser.add_argument(
        "--quiet",
        action="store_true",
        help="Suppress the console summary.",
    )
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> int:
    args = parse_args(argv)
    data_dir = resolve_path(args.data_dir)
    reports_dir = resolve_path(args.reports_dir)
    db_path = resolve_path(args.db) if args.db is not None else data_dir / "sessions.db"
    metrics_path = resolve_path(args.metrics)

    if not data_dir.is_dir():
        print(f"ERROR: data directory not found: {data_dir}", file=sys.stderr)
        return 1

    csv_paths = sorted(data_dir.glob("*.csv"))
    if not csv_paths:
        print(f"ERROR: no CSV files found in {data_dir}", file=sys.stderr)
        return 1

    file_audits: list[FileAudit] = []
    band_pools: list[dict[str, Any]] = []
    for path in csv_paths:
        audit, pool = inspect_file(path)
        file_audits.append(audit)
        if pool is not None:
            band_pools.append(pool)

    raw_files = [audit for audit in file_audits if audit.kind == "raw"]
    band_files = [audit for audit in file_audits if audit.kind == "bandpower"]
    other_files = [audit for audit in file_audits if audit.kind == "other"]
    empty_files = [audit for audit in file_audits if audit.empty]

    schema_groups = build_schema_groups(file_audits)
    raw_summary = aggregate_raw(file_audits)
    band_summary = aggregate_bandpower(file_audits, band_pools)
    database_summary = audit_database(db_path)
    metrics_summary = audit_model_metrics(metrics_path, database_summary)

    inventory = {
        "csv_files": len(file_audits),
        "empty_files": len(empty_files),
        "non_empty_files": len(file_audits) - len(empty_files),
        "raw_files_total": len(raw_files),
        "raw_files_nonempty": sum(1 for audit in raw_files if not audit.empty),
        "bandpower_files_total": len(band_files),
        "bandpower_files_nonempty": sum(1 for audit in band_files if not audit.empty),
        "other_files": len(other_files),
        "schema_groups": schema_groups,
        "empty_file_details": [
            {
                "file": audit.name,
                "schema": audit.schema_label,
                "columns": len(audit.header),
                "size_bytes": audit.size_bytes,
            }
            for audit in sorted(empty_files, key=lambda item: item.name)
        ],
    }

    flags = build_flags(inventory, raw_summary, band_summary, database_summary, metrics_summary)

    generated_at = datetime.now(timezone.utc).replace(microsecond=0).isoformat()
    summary: dict[str, Any] = {
        "schema_version": SCHEMA_VERSION,
        "generated_at_utc": generated_at,
        "script": "analysis/data_audit.py",
        "python_version": platform_python_version(),
        "inputs": {
            "data_dir": display_path(data_dir),
            "reports_dir": display_path(reports_dir),
            "db": display_path(db_path),
            "model_metrics": display_path(metrics_path),
        },
        "inventory": inventory,
        "raw": raw_summary,
        "bandpower": band_summary,
        "sessions_db": database_summary,
        "model_metrics": metrics_summary,
        "flags": flags,
        "headline": {
            "csv_files": len(file_audits),
            "empty_csv_files": len(empty_files),
            "nonempty_csv_files": len(file_audits) - len(empty_files),
            "raw_rows": raw_summary["total_rows"],
            "raw_duration_s": raw_summary["total_duration_s"],
            "band_rows": band_summary["total_rows"],
            "band_signal_rows": band_summary["signal_rows"],
            "db_sessions": database_summary.get("sessions"),
            "db_window_rows": database_summary.get("session_data", {}).get("rows"),
            "critical_flags": sum(1 for flag in flags if flag["severity"] == "Critical"),
            "high_flags": sum(1 for flag in flags if flag["severity"] == "High"),
        },
    }

    reports_dir.mkdir(parents=True, exist_ok=True)
    report_path = reports_dir / "data_quality_report.md"
    json_path = reports_dir / "data_quality_summary.json"

    report_text = render_report(summary)
    report_path.write_text(report_text, encoding="utf-8")
    json_path.write_text(
        json.dumps(summary, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )

    if not args.quiet:
        print("NeuroDrive data audit complete")
        print(
            f"  CSVs: {inventory['csv_files']} "
            f"({inventory['empty_files']} empty; "
            f"{raw_summary['file_count']} raw, "
            f"{band_summary['nonempty_file_count']} band-power)"
        )
        print(
            f"  Raw rows: {raw_summary['total_rows']:,}; "
            f"band rows: {band_summary['total_rows']:,} "
            f"({band_summary['no_signal_rows']} no-signal)"
        )
        print(
            f"  DB: {database_summary.get('sessions', 0)} sessions, "
            f"{database_summary.get('session_data', {}).get('rows', 0):,} windows"
        )
        print(
            f"  Flags: {len(flags)} "
            f"({sum(1 for f in flags if f['severity'] == 'Critical')} critical, "
            f"{sum(1 for f in flags if f['severity'] == 'High')} high)"
        )
        print(f"  Report: {display_path(report_path)}")
        print(f"  JSON:   {display_path(json_path)}")
    return 0


def platform_python_version() -> str:
    return f"{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}"


if __name__ == "__main__":
    raise SystemExit(main())
