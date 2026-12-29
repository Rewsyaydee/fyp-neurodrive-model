"""Session catalog for the NeuroDrive review dashboard.

Reads the immutable files in ``data/raw/`` and the researcher sidecars in
``data/labels/``. It never edits raw data and never exposes participant names
in exported tables; exports use the pseudonymous alias from ``aliases.json``
while the local review UI shows the saved session ``display_name``.

Main entry points
-----------------
- ``build_manifest(...)``: scan every recorded session, refresh aliases and
  write ``data/metadata/session_manifest.{csv,json}``.
- ``session_detail(session_id, ...)``: everything the Session Review page needs
  (timeline series, segments, scores, flags).
- ``save_labels(session_id, payload, ...)``: validate and persist researcher
  labels in ``data/labels/<session_id>.json``.
"""

from __future__ import annotations

import csv
import json
import math
import re
import sqlite3
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple

from .questionnaires import (
    flatten_questionnaires,
    questionnaire_schema,
    required_completeness,
    schedule_completeness,
    score_session,
    timepoint_status,
)
from .signal_profile import allows_three_of_four, signal_profile_from_meta

ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT / "data"
RAW_DIR = DATA_DIR / "raw"
LABELS_DIR = DATA_DIR / "labels"
METADATA_DIR = DATA_DIR / "metadata"
TAXONOMY_PATH = ROOT / "config" / "labels.json"

FILE_SUFFIXES = (
    "_eeg_raw.csv",
    "_features.csv",
    "_markers.csv",
    "_session.json",
    "_telemetry.csv",
    "_game_events.csv",
)

START_MARKER_CONDITIONS = {
    "CALM_START": "CALM",
    "STRESS_START": "STRESS",
    "BASELINE_START": "BASELINE",
    "BASELINE_EO_START": "BASELINE_EO",
    "BASELINE_EC_START": "BASELINE_EC",
    "PRACTICE_START": "PRACTICE",
    "STROOP_START": "STROOP",
    "SEGMENT_START": "OTHER",
    "CUSTOM_START": "OTHER",
}
IGNORED_MARKERS = {
    "SESSION_START",
    "SESSION_END",
    "STREAM_CONNECTED",
    "STREAM_DISCONNECTED",
    "STREAM_LOST",
    "STREAM_RECONNECTED",
    "GAP",
}
SEGMENT_CONDITION_ALIASES = {
    "CUSTOM": "OTHER",
    "SEGMENT": "OTHER",
    "": "OTHER",
}

MIN_CONDITION_SECONDS = 300.0
MIN_GOOD_FEATURE_PCT = 70.0

STATUS_LABELS = {
    "ready": "Ready",
    "needs_labels": "Needs labels",
    "needs_review": "Needs review",
    "incomplete": "Incomplete / test",
    "empty": "Empty",
    "excluded": "Excluded",
}


# ----------------------------------------------------------------------
# Small helpers
# ----------------------------------------------------------------------
def _read_csv(path: Path) -> List[Dict[str, str]]:
    if not path.exists() or path.stat().st_size == 0:
        return []
    with path.open("r", newline="", encoding="utf-8", errors="replace") as handle:
        reader = csv.DictReader(handle)
        if not reader.fieldnames:
            return []
        return [dict(row) for row in reader]


def _first_last_csv_times(path: Path) -> Tuple[Optional[float], Optional[float], int]:
    """Return (first_lsl, last_lsl, rows) without loading a large CSV."""
    if not path.exists() or path.stat().st_size == 0:
        return None, None, 0
    first: Optional[float] = None
    last: Optional[float] = None
    rows = 0
    with path.open("r", newline="", encoding="utf-8", errors="replace") as handle:
        reader = csv.DictReader(handle)
        if not reader.fieldnames:
            return None, None, 0
        time_column = None
        for candidate in ("timestamp_lsl_s", "lsl_time_s", "timestamp", "time"):
            if candidate in reader.fieldnames:
                time_column = candidate
                break
        if time_column is None:
            return None, None, 0
        for row in reader:
            try:
                value = float(row.get(time_column) or "")
            except (TypeError, ValueError):
                continue
            if not math.isfinite(value):
                continue
            if first is None:
                first = value
            last = value
            rows += 1
    return first, last, rows


def _num(value: Any, default: Optional[float] = None) -> Optional[float]:
    if value is None or value == "":
        return default
    try:
        number = float(value)
    except (TypeError, ValueError):
        return default
    return number if math.isfinite(number) else default


def _parse_iso(text: Any) -> Optional[float]:
    if not text:
        return None
    try:
        return datetime.fromisoformat(str(text)).timestamp()
    except (TypeError, ValueError):
        return None


def _iso_now() -> str:
    return datetime.now().isoformat(timespec="seconds")


def _safe_float(value: Any) -> Optional[float]:
    return _num(value)


# ----------------------------------------------------------------------
# Taxonomy
# ----------------------------------------------------------------------
def load_taxonomy(path: Path = TAXONOMY_PATH) -> Dict[str, Any]:
    if path.exists():
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            pass
    return {
        "version": 1,
        "stress_moderate_seconds": 60,
        "conditions": [{"id": "CALM", "label": "Calm drive"}, {"id": "STRESS", "label": "Stress drive"}],
        "tags": [],
        "feelings": [],
        "exclusion_reasons": [],
    }


def _condition_ids(taxonomy: Dict[str, Any]) -> List[str]:
    return [item["id"] for item in taxonomy.get("conditions", [])]


# ----------------------------------------------------------------------
# Session discovery and aliases
# ----------------------------------------------------------------------
def discover_session_ids(raw_dir: Path = RAW_DIR) -> List[str]:
    if not raw_dir.exists():
        return []
    found = set()
    for path in raw_dir.iterdir():
        if not path.is_file():
            continue
        name = path.name
        for suffix in FILE_SUFFIXES:
            if name.endswith(suffix):
                session_id = name[: -len(suffix)]
                if session_id:
                    found.add(session_id)
                break
    return sorted(found)


def session_started_at(session_id: str, raw_dir: Path = RAW_DIR) -> str:
    meta = load_session_json(session_id, raw_dir)
    session = meta.get("session") or {}
    started = str(session.get("started_at") or "")
    if started:
        return started
    candidates = [
        raw_dir / f"{session_id}_session.json",
        raw_dir / f"{session_id}_eeg_raw.csv",
        raw_dir / f"{session_id}_features.csv",
    ]
    for path in candidates:
        if path.exists():
            return datetime.fromtimestamp(path.stat().st_mtime).isoformat(timespec="seconds")
    return ""


def sorted_session_ids(raw_dir: Path = RAW_DIR) -> List[str]:
    ids = discover_session_ids(raw_dir)
    return sorted(ids, key=lambda sid: (session_started_at(sid, raw_dir), sid))


def _aliases_path(labels_dir: Path) -> Path:
    return labels_dir / "aliases.json"


def load_aliases(labels_dir: Path = LABELS_DIR) -> Dict[str, str]:
    path = _aliases_path(labels_dir)
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return {}
    aliases = data.get("aliases") if isinstance(data, dict) else None
    if isinstance(aliases, dict):
        return {str(k): str(v) for k, v in aliases.items() if str(v).strip()}
    return {}


def save_aliases(aliases: Dict[str, str], labels_dir: Path = LABELS_DIR) -> None:
    labels_dir.mkdir(parents=True, exist_ok=True)
    path = _aliases_path(labels_dir)
    path.write_text(
        json.dumps({"version": 1, "aliases": aliases, "updated_at": _iso_now()}, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )


def session_display_name(
    session_id: str,
    session: Optional[Dict[str, Any]] = None,
    alias: str = "",
) -> str:
    """Actual saved session name for the local review UI.

    Prefers the custom ``session.display_name`` saved at recording time, then
    the raw session folder id, and only falls back to the pseudonymous export
    alias if neither is available.
    """
    session_meta = session or {}
    for candidate in (session_meta.get("display_name"), session_id, alias):
        text = str(candidate or "").strip()
        if text:
            return text
    return str(session_id or "")


def ensure_aliases(session_ids: Iterable[str], labels_dir: Path = LABELS_DIR) -> Dict[str, str]:
    """Assign P01, P02, ... to sessions that do not have an alias yet."""
    aliases = load_aliases(labels_dir)
    used_numbers: List[int] = []
    for alias in aliases.values():
        match = re.match(r"^P(\d+)$", alias)
        if match:
            used_numbers.append(int(match.group(1)))
    next_number = max(used_numbers, default=0) + 1
    changed = False
    for session_id in session_ids:
        if session_id in aliases:
            continue
        # Skip numbers already taken in case of manual edits.
        while f"P{next_number:02d}" in aliases.values():
            next_number += 1
        aliases[session_id] = f"P{next_number:02d}"
        next_number += 1
        changed = True
    if changed:
        save_aliases(aliases, labels_dir)
    return aliases


# ----------------------------------------------------------------------
# Raw file loaders
# ----------------------------------------------------------------------
def load_session_json(session_id: str, raw_dir: Path = RAW_DIR) -> Dict[str, Any]:
    path = raw_dir / f"{session_id}_session.json"
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8", errors="replace"))
    except Exception:
        return {}
    return data if isinstance(data, dict) else {}


def load_markers(session_id: str, raw_dir: Path = RAW_DIR) -> List[Dict[str, Any]]:
    rows = _read_csv(raw_dir / f"{session_id}_markers.csv")
    markers: List[Dict[str, Any]] = []
    for row in rows:
        marker = str(row.get("marker") or "").strip()
        timestamp = _num(row.get("lsl_time_s"))
        if not marker or timestamp is None:
            continue
        markers.append(
            {
                "marker": marker,
                "label": str(row.get("label") or ""),
                "lsl_time_s": timestamp,
                "host_time_iso": str(row.get("host_time_iso") or ""),
                "source": str(row.get("source") or ""),
            }
        )
    markers.sort(key=lambda item: item["lsl_time_s"])
    return markers


def load_features(session_id: str, raw_dir: Path = RAW_DIR) -> List[Dict[str, Any]]:
    rows = _read_csv(raw_dir / f"{session_id}_features.csv")
    features: List[Dict[str, Any]] = []
    numeric_fields = (
        "timestamp_lsl_s",
        "delta",
        "theta",
        "alpha",
        "beta",
        "gamma",
        "theta_beta_ratio",
        "alpha_sum_ratio",
        "high_freq_ratio",
        "anxiety",
        "anxiety_raw",
        "anxiety_reliable",
        "clean_channel_count",
        "signal_quality",
        "heart_rate",
        "sample_rate",
    )
    for row in rows:
        timestamp = _num(row.get("timestamp_lsl_s"))
        if timestamp is None:
            continue
        item = {
            "timestamp_lsl_s": timestamp,
            "anxiety_label": str(row.get("anxiety_label") or ""),
            "bad_channels": str(row.get("bad_channels") or "").strip(),
            "artifact_flag": _num(row.get("artifact_flag")),
            "valid_channel_count": _num(row.get("valid_channel_count")),
            "bad_reasons": str(row.get("bad_reasons") or "").strip(),
            "artifact_known": bool(
                "artifact_flag" in row or "bad_channels" in row
            ),
        }
        for field in numeric_fields:
            if field == "timestamp_lsl_s":
                continue
            item[field] = _num(row.get(field))
        features.append(item)
    features.sort(key=lambda item: item["timestamp_lsl_s"])
    return features


def _feature_is_valid(item: Dict[str, Any], allow_three_of_four: bool = False) -> bool:
    """Return True when live epoch quality passes the active signal profile."""
    if allow_three_of_four:
        valid_channels = item.get("valid_channel_count")
        if valid_channels is not None:
            try:
                return int(float(valid_channels)) >= 3
            except (TypeError, ValueError):
                pass
        quality = item.get("signal_quality")
        try:
            return quality is not None and float(quality) >= MIN_GOOD_FEATURE_PCT
        except (TypeError, ValueError):
            return False
    artifact = item.get("artifact_flag")
    if artifact is not None:
        try:
            return float(artifact) < 0.5
        except (TypeError, ValueError):
            pass
    if item.get("artifact_known"):
        return not str(item.get("bad_channels") or "").strip()
    quality = item.get("signal_quality")
    try:
        return quality is not None and float(quality) >= MIN_GOOD_FEATURE_PCT
    except (TypeError, ValueError):
        return False


def load_game_events(session_id: str, raw_dir: Path = RAW_DIR) -> List[Dict[str, Any]]:
    rows = _read_csv(raw_dir / f"{session_id}_game_events.csv")
    events: List[Dict[str, Any]] = []
    for row in rows:
        timestamp = _num(row.get("timestamp_lsl_s"))
        event_type = str(row.get("event_type") or "").strip()
        if timestamp is None or not event_type:
            continue
        events.append(
            {
                "timestamp_lsl_s": timestamp,
                "event_type": event_type,
                "note": str(row.get("note") or ""),
                "steer_raw": _num(row.get("steer_raw")),
                "throttle_pct": _num(row.get("throttle_pct")),
                "brake_pct": _num(row.get("brake_pct")),
                "api_status": row.get("api_status", ""),
            }
        )
    events.sort(key=lambda item: item["timestamp_lsl_s"])
    return events


def load_telemetry(session_id: str, raw_dir: Path = RAW_DIR) -> List[Dict[str, Any]]:
    rows = _read_csv(raw_dir / f"{session_id}_telemetry.csv")
    telemetry: List[Dict[str, Any]] = []
    for row in rows:
        timestamp = _num(row.get("timestamp_lsl_s"))
        if timestamp is None:
            continue
        telemetry.append(
            {
                "timestamp_lsl_s": timestamp,
                "host_time_iso": str(row.get("host_time_iso") or ""),
                "steering_raw": _num(row.get("steering_raw"), 0.0),
                "steering_deg_est": _num(row.get("steering_deg_est"), 0.0),
                "throttle_pct": _num(row.get("throttle_pct"), 0.0),
                "brake_pct": _num(row.get("brake_pct"), 0.0),
                "buttons": str(row.get("buttons") or ""),
            }
        )
    telemetry.sort(key=lambda item: item["timestamp_lsl_s"])
    return telemetry


# ----------------------------------------------------------------------
# Auto segments
# ----------------------------------------------------------------------
def _map_condition(value: str, taxonomy: Dict[str, Any]) -> str:
    text = str(value or "").strip().upper()
    text = SEGMENT_CONDITION_ALIASES.get(text, text)
    if text in _condition_ids(taxonomy):
        return text
    return "OTHER"


def segments_from_markers(
    markers: List[Dict[str, Any]], start_lsl: float, taxonomy: Dict[str, Any]
) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    """Pair <COND>_START / <COND>_END markers; report unclosed starts."""
    segments: List[Dict[str, Any]] = []
    open_starts: Dict[str, Dict[str, Any]] = {}
    unclosed: List[Dict[str, Any]] = []
    for item in markers:
        marker = item["marker"]
        timestamp = item["lsl_time_s"]
        if marker in START_MARKER_CONDITIONS:
            condition = _map_condition(START_MARKER_CONDITIONS[marker], taxonomy)
            key = START_MARKER_CONDITIONS[marker]
            if key in open_starts:
                previous = open_starts[key]
                unclosed.append(
                    {
                        "condition": condition,
                        "marker": previous["marker"],
                        "lsl_time_s": previous["lsl_time_s"],
                        "rel_s": round(previous["lsl_time_s"] - start_lsl, 2),
                        "detail": "start without end",
                    }
                )
            open_starts[key] = {"marker": marker, "lsl_time_s": timestamp, "condition": condition}
        elif marker.endswith("_END"):
            base = marker[:-4]
            if base in open_starts:
                opened = open_starts.pop(base)
                if timestamp > opened["lsl_time_s"] + 1.0:
                    segments.append(
                        {
                            "id": "",
                            "start_lsl_s": opened["lsl_time_s"],
                            "end_lsl_s": timestamp,
                            "condition": opened["condition"],
                            "tags": [],
                            "feeling": "",
                            "notes": "",
                            "source": "auto",
                        }
                    )
    for opened in open_starts.values():
        unclosed.append(
            {
                "condition": opened["condition"],
                "marker": opened["marker"],
                "lsl_time_s": opened["lsl_time_s"],
                "rel_s": round(opened["lsl_time_s"] - start_lsl, 2),
                "detail": "start without end",
            }
        )
    return segments, unclosed


def auto_segments(
    session_meta: Dict[str, Any],
    markers: List[Dict[str, Any]],
    start_lsl: float,
    taxonomy: Dict[str, Any],
) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    segments: List[Dict[str, Any]] = []
    raw_segments = session_meta.get("segments")
    if isinstance(raw_segments, list) and raw_segments:
        for index, item in enumerate(raw_segments):
            if not isinstance(item, dict):
                continue
            start = _num(item.get("started_lsl"))
            end = _num(item.get("ended_lsl"))
            if start is None or end is None or end <= start:
                continue
            condition = _map_condition(str(item.get("condition") or ""), taxonomy)
            segments.append(
                {
                    "id": f"auto-{index + 1}",
                    "start_lsl_s": float(start),
                    "end_lsl_s": float(end),
                    "condition": condition,
                    "tags": [],
                    "feeling": "",
                    "notes": "",
                    "source": "auto",
                }
            )
    else:
        segments, _ = segments_from_markers(markers, start_lsl, taxonomy)
        segments = [dict(seg, source="auto") for seg in segments]

    _, unclosed = segments_from_markers(markers, start_lsl, taxonomy)
    for index, segment in enumerate(segments):
        if not segment.get("id"):
            segment["id"] = f"auto-{index + 1}"
    return segments, unclosed


# ----------------------------------------------------------------------
# Labels
# ----------------------------------------------------------------------
def labels_path(session_id: str, labels_dir: Path = LABELS_DIR) -> Path:
    return labels_dir / f"{session_id}.json"


def load_labels(session_id: str, labels_dir: Path = LABELS_DIR) -> Dict[str, Any]:
    path = labels_path(session_id, labels_dir)
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8", errors="replace"))
    except Exception:
        return {}
    return data if isinstance(data, dict) else {}


def _normalise_segments(segments: Any, taxonomy: Dict[str, Any]) -> Tuple[List[Dict[str, Any]], List[str]]:
    errors: List[str] = []
    if not isinstance(segments, list):
        return [], ["segments must be a list"]
    condition_ids = set(_condition_ids(taxonomy))
    tag_ids = {item["id"] for item in taxonomy.get("tags", [])}
    feeling_ids = {item["id"] for item in taxonomy.get("feelings", [])}
    cleaned: List[Dict[str, Any]] = []
    for index, raw in enumerate(segments):
        if not isinstance(raw, dict):
            errors.append(f"segment {index + 1}: not an object")
            continue
        start = _num(raw.get("start_lsl_s"))
        end = _num(raw.get("end_lsl_s"))
        condition = str(raw.get("condition") or "").strip().upper()
        if start is None or end is None:
            errors.append(f"segment {index + 1}: start/end time missing")
            continue
        if end <= start + 0.5:
            errors.append(f"segment {index + 1}: end must be after start")
            continue
        if condition not in condition_ids:
            errors.append(f"segment {index + 1}: unknown condition '{condition}'")
            continue
        tags = [str(tag) for tag in (raw.get("tags") or []) if str(tag) in tag_ids]
        feeling = str(raw.get("feeling") or "")
        if feeling and feeling not in feeling_ids:
            errors.append(f"segment {index + 1}: unknown feeling '{feeling}'")
            continue
        cleaned.append(
            {
                "id": str(raw.get("id") or f"seg-{index + 1}"),
                "start_lsl_s": round(float(start), 6),
                "end_lsl_s": round(float(end), 6),
                "condition": condition,
                "tags": sorted(set(tags)),
                "feeling": feeling,
                "notes": str(raw.get("notes") or "").strip(),
                "source": str(raw.get("source") or "manual"),
            }
        )
    cleaned.sort(key=lambda item: item["start_lsl_s"])
    for previous, current in zip(cleaned, cleaned[1:]):
        if current["start_lsl_s"] < previous["end_lsl_s"] - 0.05:
            errors.append(
                "segments overlap: "
                f"{previous.get('condition')} ({previous['start_lsl_s']:.1f}-{previous['end_lsl_s']:.1f}) and "
                f"{current.get('condition')} ({current['start_lsl_s']:.1f}-{current['end_lsl_s']:.1f})"
            )
    # Re-assign stable ids after sorting if missing/duplicated.
    seen_ids = set()
    for index, segment in enumerate(cleaned):
        sid = segment.get("id") or f"seg-{index + 1}"
        if sid in seen_ids:
            sid = f"seg-{index + 1}"
        segment["id"] = sid
        seen_ids.add(sid)
    return cleaned, errors


def validate_label_payload(
    payload: Dict[str, Any],
    taxonomy: Dict[str, Any],
    session_id: str = "",
) -> Tuple[Dict[str, Any], List[str]]:
    errors: List[str] = []
    if not isinstance(payload, dict):
        return {}, ["invalid payload"]
    condition_ids = set(_condition_ids(taxonomy))
    tag_ids = {item["id"] for item in taxonomy.get("tags", [])}
    reasons = {item["id"] for item in taxonomy.get("exclusion_reasons", [])}
    condition_order = str(payload.get("condition_order") or "").strip().upper()
    if condition_order and condition_order not in ("CALM_STRESS", "STRESS_CALM"):
        errors.append("condition_order must be CALM_STRESS, STRESS_CALM, or empty")
    session_tags = [str(tag) for tag in (payload.get("session_tags") or []) if str(tag) in tag_ids]
    include = bool(payload.get("include", True))
    exclude_reason = str(payload.get("exclude_reason") or "")
    if exclude_reason and exclude_reason not in reasons:
        errors.append(f"unknown exclusion reason '{exclude_reason}'")
    notes = str(payload.get("notes") or "")
    questionnaires = payload.get("questionnaires")
    if questionnaires is None:
        questionnaires = {}
    if not isinstance(questionnaires, dict):
        errors.append("questionnaires must be an object")
        questionnaires = {}
    questionnaire_meta = payload.get("questionnaire_meta")
    if questionnaire_meta is None:
        questionnaire_meta = {}
    if not isinstance(questionnaire_meta, dict):
        errors.append("questionnaire_meta must be an object")
        questionnaire_meta = {}
    segments_raw = payload.get("segments")
    if segments_raw is None:
        segments: List[Dict[str, Any]] = []
    else:
        segments, seg_errors = _normalise_segments(segments_raw, taxonomy)
        errors.extend(seg_errors)
    cleaned = {
        "schema_version": 1,
        "session_id": session_id,
        "condition_order": condition_order,
        "session_tags": sorted(set(session_tags)),
        "include": include,
        "exclude_reason": exclude_reason if not include else "",
        "notes": notes,
        "questionnaires": questionnaires,
        "questionnaire_meta": questionnaire_meta,
        "segments": segments,
        "updated_at": _iso_now(),
    }
    return cleaned, errors


def save_labels(
    session_id: str,
    payload: Dict[str, Any],
    taxonomy: Dict[str, Any],
    labels_dir: Path = LABELS_DIR,
) -> Tuple[Optional[Dict[str, Any]], List[str]]:
    cleaned, errors = validate_label_payload(payload, taxonomy, session_id=session_id)
    if errors:
        return None, errors
    aliases = load_aliases(labels_dir)
    alias = str(payload.get("alias") or "").strip()
    if alias:
        alias = alias.upper()
        if not re.match(r"^[A-Za-z0-9_-]{2,24}$", alias):
            return None, ["alias must be 2-24 characters (letters, digits, _ or -)"]
        for other_session, other_alias in aliases.items():
            if other_session != session_id and other_alias == alias:
                return None, [f"alias {alias} is already used by another session"]
        aliases[session_id] = alias
        save_aliases(aliases, labels_dir)
    labels_dir.mkdir(parents=True, exist_ok=True)
    labels_path(session_id, labels_dir).write_text(
        json.dumps(cleaned, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    return cleaned, []


# ----------------------------------------------------------------------
# Quality, segments, summaries
# ----------------------------------------------------------------------
def _session_start_lsl(
    meta: Dict[str, Any], markers: List[Dict[str, Any]], features: List[Dict[str, Any]]
) -> float:
    for item in markers:
        if item["marker"] == "SESSION_START":
            return float(item["lsl_time_s"])
    if features:
        return float(features[0]["timestamp_lsl_s"])
    return 0.0


def _session_end_lsl(
    markers: List[Dict[str, Any]],
    features: List[Dict[str, Any]],
    telemetry_times: Tuple[Optional[float], Optional[float], int],
) -> Optional[float]:
    values: List[float] = []
    for item in markers:
        if item["marker"] == "SESSION_END":
            values.append(float(item["lsl_time_s"]))
    if features:
        values.append(float(features[-1]["timestamp_lsl_s"]))
    if telemetry_times[1] is not None:
        values.append(float(telemetry_times[1]))
    if markers:
        values.append(float(markers[-1]["lsl_time_s"]))
    return max(values) if values else None


def _feature_quality(
    features: List[Dict[str, Any]],
    allow_three_of_four: bool = False,
) -> Dict[str, Any]:
    if not features:
        return {
            "rows": 0,
            "mean": None,
            "good_pct": 0.0,
            "valid_pct": 0.0,
            "valid_epochs": 0,
            "anxiety_mean": None,
            "anxiety_max": None,
            "labels": {},
        }
    qualities = [item["signal_quality"] for item in features if item.get("signal_quality") is not None]
    anxieties = [item["anxiety"] for item in features if item.get("anxiety") is not None]
    labels: Dict[str, int] = {}
    for item in features:
        label = item.get("anxiety_label") or "unknown"
        labels[label] = labels.get(label, 0) + 1
    good = sum(1 for value in qualities if value >= MIN_GOOD_FEATURE_PCT)
    valid = sum(
        1 for item in features if _feature_is_valid(item, allow_three_of_four=allow_three_of_four)
    )
    return {
        "rows": len(features),
        "mean": round(sum(qualities) / len(qualities), 1) if qualities else None,
        "good_pct": round(good / len(qualities) * 100.0, 1) if qualities else 0.0,
        "valid_pct": round(valid / len(features) * 100.0, 1) if features else 0.0,
        "valid_epochs": valid,
        "anxiety_mean": round(sum(anxieties) / len(anxieties), 1) if anxieties else None,
        "anxiety_max": round(max(anxieties), 1) if anxieties else None,
        "labels": labels,
    }


def _events_between(events: List[Dict[str, Any]], start: float, end: float) -> Dict[str, int]:
    counts: Dict[str, int] = {}
    for event in events:
        timestamp = event["timestamp_lsl_s"]
        if start <= timestamp <= end:
            name = event["event_type"]
            counts[name] = counts.get(name, 0) + 1
    return counts


def _segment_stats(
    segment: Dict[str, Any],
    features: List[Dict[str, Any]],
    events: List[Dict[str, Any]],
    allow_three_of_four: bool = False,
) -> Dict[str, Any]:
    start = float(segment["start_lsl_s"])
    end = float(segment["end_lsl_s"])
    inside = [item for item in features if start <= item["timestamp_lsl_s"] <= end]
    anxieties = [item["anxiety"] for item in inside if item.get("anxiety") is not None]
    qualities = [item["signal_quality"] for item in inside if item.get("signal_quality") is not None]
    good = sum(1 for value in qualities if value >= MIN_GOOD_FEATURE_PCT)
    valid = sum(
        1 for item in inside if _feature_is_valid(item, allow_three_of_four=allow_three_of_four)
    )
    return {
        "duration_s": round(end - start, 1),
        "feature_rows": len(inside),
        "anxiety_mean": round(sum(anxieties) / len(anxieties), 1) if anxieties else None,
        "anxiety_max": round(max(anxieties), 1) if anxieties else None,
        "quality_mean": round(sum(qualities) / len(qualities), 1) if qualities else None,
        "quality_good_pct": round(good / len(qualities) * 100.0, 1) if qualities else 0.0,
        "quality_valid_pct": round(valid / len(inside) * 100.0, 1) if inside else 0.0,
        "events": _events_between(events, start, end),
    }


def _telemetry_stats(
    telemetry: List[Dict[str, Any]], duration_s: float, events: List[Dict[str, Any]], start: float, end: float
) -> Dict[str, Any]:
    rows = [item for item in telemetry if start <= item["timestamp_lsl_s"] <= end]
    counts = _events_between(events, start, end)
    result: Dict[str, Any] = {
        "telemetry_rows": len(rows),
        "telemetry_coverage": 0.0,
        "steering_reversal_rate_per_min": None,
        "throttle_mean": None,
        "throttle_sd": None,
        "brake_mean": None,
        "brake_sd": None,
        "events": counts,
    }
    if len(rows) < 2 or duration_s <= 0:
        return result
    times = [item["timestamp_lsl_s"] for item in rows]
    diffs = sorted(b - a for a, b in zip(times, times[1:]) if b > a)
    median_dt = diffs[len(diffs) // 2] if diffs else 0.0
    expected = duration_s / median_dt if median_dt > 0 else 0.0
    result["telemetry_coverage"] = round(min(1.0, len(rows) / expected), 3) if expected > 0 else 0.0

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
    minutes = duration_s / 60.0
    result["steering_reversal_rate_per_min"] = round(reversals / minutes, 2) if minutes > 0 else None

    def _stats(key: str) -> Tuple[Optional[float], Optional[float]]:
        values = [float(item.get(key) or 0.0) for item in rows]
        if not values:
            return None, None
        mean = sum(values) / len(values)
        variance = sum((value - mean) ** 2 for value in values) / len(values)
        return round(mean, 2), round(math.sqrt(variance), 2)

    result["throttle_mean"], result["throttle_sd"] = _stats("throttle_pct")
    result["brake_mean"], result["brake_sd"] = _stats("brake_pct")
    return result


def effective_segments(
    session_id: str,
    raw_dir: Path = RAW_DIR,
    labels_dir: Path = LABELS_DIR,
    taxonomy: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    taxonomy = taxonomy or load_taxonomy()
    meta = load_session_json(session_id, raw_dir)
    relaxed = allows_three_of_four(signal_profile_from_meta(meta))
    markers = load_markers(session_id, raw_dir)
    features = load_features(session_id, raw_dir)
    events = load_game_events(session_id, raw_dir)
    start_lsl = _session_start_lsl(meta, markers, features)
    auto, unclosed = auto_segments(meta, markers, start_lsl, taxonomy)
    labels = load_labels(session_id, labels_dir)
    if "segments" in labels and isinstance(labels.get("segments"), list):
        segments = [dict(item, source=item.get("source") or "saved") for item in labels["segments"]]
        source = "saved"
    else:
        segments = auto
        source = "auto" if auto else "none"
    enriched: List[Dict[str, Any]] = []
    for index, segment in enumerate(segments):
        item = dict(segment)
        item.setdefault("id", f"seg-{index + 1}")
        item.setdefault("tags", [])
        item.setdefault("feeling", "")
        item.setdefault("notes", "")
        item.setdefault("source", "saved" if source == "saved" else "auto")
        item["stats"] = _segment_stats(
            item, features, events, allow_three_of_four=relaxed
        )
        item["start_rel_s"] = round(float(item["start_lsl_s"]) - start_lsl, 3)
        item["end_rel_s"] = round(float(item["end_lsl_s"]) - start_lsl, 3)
        enriched.append(item)
    return {
        "segments": enriched,
        "source": source,
        "unclosed": unclosed,
        "auto_segments": auto,
        "start_lsl_s": start_lsl,
        "labels": labels,
    }


def _condition_seconds(segments: List[Dict[str, Any]]) -> Dict[str, float]:
    seconds: Dict[str, float] = {}
    for segment in segments:
        duration = max(0.0, float(segment["end_lsl_s"]) - float(segment["start_lsl_s"]))
        condition = segment.get("condition", "OTHER")
        seconds[condition] = seconds.get(condition, 0.0) + duration
    return {key: round(value, 1) for key, value in seconds.items()}


def summarize_session(
    session_id: str,
    alias: str,
    taxonomy: Optional[Dict[str, Any]] = None,
    raw_dir: Path = RAW_DIR,
    labels_dir: Path = LABELS_DIR,
) -> Dict[str, Any]:
    taxonomy = taxonomy or load_taxonomy()
    meta = load_session_json(session_id, raw_dir)
    session = meta.get("session") or {}
    display_name = session_display_name(session_id, session, alias)
    markers = load_markers(session_id, raw_dir)
    features = load_features(session_id, raw_dir)
    events = load_game_events(session_id, raw_dir)
    labels = load_labels(session_id, labels_dir)
    start_lsl = _session_start_lsl(meta, markers, features)

    telemetry_path = raw_dir / f"{session_id}_telemetry.csv"
    tele_first, tele_last, tele_rows = _first_last_csv_times(telemetry_path)
    end_lsl = _session_end_lsl(markers, features, (tele_first, tele_last, tele_rows))

    started_at = str(session.get("started_at") or "")
    ended_at = str(session.get("ended_at") or "")
    started_epoch = _parse_iso(started_at)
    ended_epoch = _parse_iso(ended_at)
    if started_epoch and ended_epoch and ended_epoch > started_epoch:
        duration_s = ended_epoch - started_epoch
    elif end_lsl is not None:
        duration_s = max(0.0, end_lsl - start_lsl)
    else:
        duration_s = 0.0

    counts = meta.get("counts") or {}
    eeg_samples = int(_num(counts.get("samples"), 0) or 0)
    raw_path = raw_dir / f"{session_id}_eeg_raw.csv"
    has_raw = raw_path.exists() and raw_path.stat().st_size > 100
    availability = {
        "eeg_raw": bool(has_raw and (eeg_samples > 0 or features)),
        "features": bool(features),
        "markers": bool(markers),
        "telemetry": bool(tele_rows > 1),
        "game_events": bool(events),
        "session_json": bool(meta),
    }
    signal_profile = signal_profile_from_meta(meta)
    relaxed_signal = allows_three_of_four(signal_profile)
    quality = _feature_quality(features, allow_three_of_four=relaxed_signal)
    quality_gate_pct = quality["good_pct"] if relaxed_signal else quality["valid_pct"]

    auto, _ = auto_segments(meta, markers, start_lsl, taxonomy)
    if "segments" in labels and isinstance(labels.get("segments"), list):
        segments = [dict(item) for item in labels["segments"]]
        segments_source = "saved"
        labeled = len(segments) > 0
    else:
        segments = auto
        segments_source = "auto" if auto else "none"
        labeled = False
    # For saved segments, trust saved times; for auto, same structure.
    condition_seconds = _condition_seconds(segments)
    calm_s = condition_seconds.get("CALM", 0.0)
    stress_s = condition_seconds.get("STRESS", 0.0)
    q_complete = required_completeness(labels.get("questionnaires"))
    q_schedule = schedule_completeness(
        labels.get("questionnaires") or {},
        labels.get("questionnaire_meta") or {},
    )
    _, unclosed = auto_segments(meta, markers, start_lsl, taxonomy)

    excluded = labels.get("include") is False or bool(labels.get("exclude_reason"))
    active = bool(session.get("active"))
    ended = bool(ended_at)

    flags: List[Dict[str, str]] = []

    def flag(code: str, label: str, severity: str = "warning") -> None:
        flags.append({"code": code, "label": label, "severity": severity})

    if not features and eeg_samples == 0:
        flag("no_eeg", "No EEG samples recorded", "error")
    if active or not ended:
        flag("session_not_closed", "Session did not close normally", "error")
    if not availability["telemetry"]:
        flag("no_telemetry", "No G29 telemetry file", "warning")
    if not availability["game_events"]:
        flag("no_game_events", "No driving events file", "info")
    if unclosed:
        flag("unclosed_segment", f"{len(unclosed)} unclosed segment marker(s)", "warning")
    if not labeled:
        flag("no_labels", "No labelled segments yet", "warning")
    if features and quality_gate_pct < MIN_GOOD_FEATURE_PCT:
        if relaxed_signal:
            detail = f"Only {quality_gate_pct:.0f}% of feature rows had quality >= 70"
        else:
            detail = f"Only {quality_gate_pct:.0f}% of feature rows had all 4 channels clean"
        flag(
            "low_quality",
            detail + f" (mean score {quality['mean'] if quality['mean'] is not None else 0:.0f})",
            "warning",
        )
    if duration_s and duration_s < MIN_CONDITION_SECONDS:
        flag("short_session", f"Session is only {duration_s:.0f}s long", "warning")
    if labeled:
        if calm_s < MIN_CONDITION_SECONDS:
            flag("calm_short", f"Calm segment(s) total {calm_s:.0f}s (< 5 min)", "warning")
        if stress_s < MIN_CONDITION_SECONDS:
            flag("stress_short", f"Stress segment(s) total {stress_s:.0f}s (< 5 min)", "warning")
        if not q_complete["complete"]:
            flag("missing_questionnaire", "Required post-calm/post-stress STAI-6 or SAM missing", "warning")
        elif not q_schedule["complete"] and q_schedule["missing"]:
            missing_names = ", ".join(q_schedule["missing"])
            flag(
                "incomplete_questionnaire_schedule",
                f"Scheduled questionnaire(s) missing: {missing_names}",
                "warning",
            )
        if q_schedule.get("skipped"):
            flag(
                "questionnaire_skipped",
                "Questionnaire skipped with reason: " + ", ".join(q_schedule["skipped"]),
                "info",
            )

    if excluded:
        status = "excluded"
    elif not availability["features"] and eeg_samples == 0:
        status = "empty"
    elif active or not ended:
        status = "incomplete"
    elif not labeled:
        status = "needs_labels"
    else:
        blocking = (
            calm_s < MIN_CONDITION_SECONDS
            or stress_s < MIN_CONDITION_SECONDS
            or (quality_gate_pct < MIN_GOOD_FEATURE_PCT)
            or not q_complete["complete"]
            or bool(unclosed)
        )
        status = "needs_review" if blocking else "ready"

    session_tags = list(labels.get("session_tags") or [])
    segment_tags = []
    for segment in segments:
        for tag in segment.get("tags") or []:
            if tag not in segment_tags:
                segment_tags.append(tag)
    all_tags = []
    for tag in session_tags + segment_tags:
        if tag not in all_tags:
            all_tags.append(tag)

    return {
        "id": session_id,
        "display_name": display_name,
        "alias": alias,
        "status": status,
        "status_label": STATUS_LABELS.get(status, status),
        "started_at": started_at,
        "ended_at": ended_at,
        "duration_s": round(duration_s, 1),
        "availability": availability,
        "counts": {
            "samples": eeg_samples,
            "features": quality["rows"],
            "markers": len(markers),
            "events": len(events),
            "telemetry": tele_rows,
        },
        "signal_profile": signal_profile,
        "quality": {
            "mean": quality["mean"],
            "good_pct": quality["good_pct"],
            "valid_pct": quality["valid_pct"],
            "valid_epochs": quality["valid_epochs"],
            "anxiety_mean": quality["anxiety_mean"],
            "anxiety_max": quality["anxiety_max"],
            "gate_pct": quality_gate_pct,
        },
        "conditions": condition_seconds,
        "segments_source": segments_source,
        "segment_count": len(segments),
        "session_tags": session_tags,
        "tags": all_tags,
        "condition_order": labels.get("condition_order") or "",
        "notes": labels.get("notes") or "",
        "include": labels.get("include", True),
        "exclude_reason": labels.get("exclude_reason") or "",
        "questionnaire_complete": q_complete["complete"],
        "questionnaire_missing": q_complete["missing"],
        "questionnaire_schedule_complete": q_schedule["complete"],
        "questionnaire_schedule_missing": q_schedule["missing"],
        "questionnaire_skipped": q_schedule["skipped"],
        "flags": flags,
        "unclosed": unclosed,
        "labeled": labeled,
    }


# ----------------------------------------------------------------------
# Manifest
# ----------------------------------------------------------------------
def build_manifest(
    data_dir: Path = DATA_DIR,
    write: bool = True,
) -> Dict[str, Any]:
    raw_dir = data_dir / "raw"
    labels_dir = data_dir / "labels"
    metadata_dir = data_dir / "metadata"
    taxonomy = load_taxonomy()
    ordered_ids = sorted_session_ids(raw_dir)
    aliases = ensure_aliases(ordered_ids, labels_dir)
    summaries = [
        summarize_session(session_id, aliases.get(session_id, session_id), taxonomy, raw_dir, labels_dir)
        for session_id in ordered_ids
    ]
    summaries.sort(key=lambda item: (item.get("started_at") or "", item["alias"]), reverse=True)
    manifest = {
        "generated_at": _iso_now(),
        "counts": {
            "sessions": len(summaries),
            "ready": sum(1 for item in summaries if item["status"] == "ready"),
            "needs_labels": sum(1 for item in summaries if item["status"] == "needs_labels"),
            "needs_review": sum(1 for item in summaries if item["status"] == "needs_review"),
            "incomplete": sum(1 for item in summaries if item["status"] == "incomplete"),
            "empty": sum(1 for item in summaries if item["status"] == "empty"),
            "excluded": sum(1 for item in summaries if item["status"] == "excluded"),
        },
        "sessions": summaries,
    }
    if write:
        metadata_dir.mkdir(parents=True, exist_ok=True)
        (metadata_dir / "session_manifest.json").write_text(
            json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8"
        )
        fieldnames = [
            "display_name",
            "alias",
            "status",
            "started_at",
            "duration_s",
            "eeg_raw",
            "features",
            "telemetry",
            "game_events",
            "mean_quality",
            "good_pct",
            "valid_pct",
            "calm_s",
            "stress_s",
            "tags",
            "conditions",
            "flags",
            "include",
            "exclude_reason",
        ]
        with (metadata_dir / "session_manifest.csv").open("w", newline="", encoding="utf-8") as handle:
            writer = csv.DictWriter(handle, fieldnames=fieldnames)
            writer.writeheader()
            for item in summaries:
                writer.writerow(
                    {
                        "display_name": item["display_name"],
                        "alias": item["alias"],
                        "status": item["status"],
                        "started_at": item["started_at"],
                        "duration_s": item["duration_s"],
                        "eeg_raw": int(item["availability"]["eeg_raw"]),
                        "features": int(item["availability"]["features"]),
                        "telemetry": int(item["availability"]["telemetry"]),
                        "game_events": int(item["availability"]["game_events"]),
                        "mean_quality": item["quality"]["mean"],
                        "good_pct": item["quality"]["good_pct"],
                        "valid_pct": item["quality"]["valid_pct"],
                        "calm_s": item["conditions"].get("CALM", 0.0),
                        "stress_s": item["conditions"].get("STRESS", 0.0),
                        "tags": ";".join(item["tags"]),
                        "conditions": ";".join(f"{k}:{v}" for k, v in item["conditions"].items()),
                        "flags": ";".join(flag["code"] for flag in item["flags"]),
                        "include": int(item["include"]),
                        "exclude_reason": item["exclude_reason"],
                    }
                )
        # The local manifest CSV/JSON are private review metadata. Exports still
        # use only the pseudonymous alias, never display_name or the raw id.
    return manifest


def legacy_summary(data_dir: Path = DATA_DIR) -> Dict[str, Any]:
    """Counts only; never exposes legacy participant names."""
    legacy_csv = len(list(data_dir.glob("neurodrive_session_*.csv")))
    db_sessions = 0
    db_path = data_dir / "sessions.db"
    if db_path.exists():
        try:
            connection = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
            try:
                db_sessions = int(connection.execute("SELECT COUNT(*) FROM sessions").fetchone()[0])
            finally:
                connection.close()
        except Exception:
            db_sessions = 0
    return {
        "legacy_csv_files": legacy_csv,
        "legacy_db_sessions": db_sessions,
        "note": "Legacy demo/test data. Not included in the review library, exports, or model training.",
    }


# ----------------------------------------------------------------------
# Session detail (timeline + editor payload)
# ----------------------------------------------------------------------
def _downsample_rows(rows: List[Dict[str, Any]], max_points: int = 1600) -> List[Dict[str, Any]]:
    if len(rows) <= max_points:
        return rows
    stride = int(math.ceil(len(rows) / max_points))
    selected = rows[::stride]
    if selected and selected[-1] is not rows[-1]:
        selected.append(rows[-1])
    return selected


def _flatten_questions(labels: Dict[str, Any]) -> Dict[str, Any]:
    raw = labels.get("questionnaires") or {}
    meta = labels.get("questionnaire_meta") or {}
    if not isinstance(meta, dict):
        meta = {}
    return {
        "raw": raw,
        "meta": meta,
        "scores": score_session(raw),
        "required": required_completeness(raw),
        "schedule": schedule_completeness(raw, meta),
        "status": {
            tid: timepoint_status(tid, raw, meta) for tid in ("pre_session", "baseline", "post_calm", "post_stress", "post_session")
        },
        "rows": flatten_questionnaires(raw, meta),
    }


def session_detail(
    session_id: str,
    data_dir: Path = DATA_DIR,
    taxonomy: Optional[Dict[str, Any]] = None,
) -> Optional[Dict[str, Any]]:
    raw_dir = data_dir / "raw"
    labels_dir = data_dir / "labels"
    if not (raw_dir / f"{session_id}_session.json").exists() and not (
        raw_dir / f"{session_id}_features.csv"
    ).exists() and not (raw_dir / f"{session_id}_eeg_raw.csv").exists():
        return None
    taxonomy = taxonomy or load_taxonomy()
    ids = sorted_session_ids(raw_dir)
    aliases = ensure_aliases(ids, labels_dir)
    alias = aliases.get(session_id, session_id)
    summary = summarize_session(session_id, alias, taxonomy, raw_dir, labels_dir)

    meta = load_session_json(session_id, raw_dir)
    signal_profile = signal_profile_from_meta(meta)
    relaxed_signal = allows_three_of_four(signal_profile)
    markers = load_markers(session_id, raw_dir)
    features = load_features(session_id, raw_dir)
    events = load_game_events(session_id, raw_dir)
    telemetry = load_telemetry(session_id, raw_dir)
    segment_info = effective_segments(session_id, raw_dir, labels_dir, taxonomy)
    segments = segment_info["segments"]
    start_lsl = float(segment_info["start_lsl_s"])
    labels = segment_info["labels"]

    feature_series = {
        "t": [round(item["timestamp_lsl_s"] - start_lsl, 3) for item in features],
        "anxiety": [item.get("anxiety") for item in features],
        "anxiety_reliable": [item.get("anxiety_reliable") for item in features],
        "quality": [item.get("signal_quality") for item in features],
        "valid": [
            1 if _feature_is_valid(item, allow_three_of_four=relaxed_signal) else 0
            for item in features
        ],
        "bad_channels": [item.get("bad_channels") or "" for item in features],
        "delta": [item.get("delta") for item in features],
        "theta": [item.get("theta") for item in features],
        "alpha": [item.get("alpha") for item in features],
        "beta": [item.get("beta") for item in features],
        "gamma": [item.get("gamma") for item in features],
        "theta_beta_ratio": [item.get("theta_beta_ratio") for item in features],
        "alpha_sum_ratio": [item.get("alpha_sum_ratio") for item in features],
        "high_freq_ratio": [item.get("high_freq_ratio") for item in features],
        "anxiety_label": [item.get("anxiety_label") for item in features],
    }

    telemetry_rows = _downsample_rows(telemetry)
    telemetry_series = {
        "t": [round(item["timestamp_lsl_s"] - start_lsl, 3) for item in telemetry_rows],
        "steer": [item.get("steering_raw") for item in telemetry_rows],
        "throttle": [item.get("throttle_pct") for item in telemetry_rows],
        "brake": [item.get("brake_pct") for item in telemetry_rows],
    }

    timeline_events: List[Dict[str, Any]] = []
    for event in events:
        timeline_events.append(
            {
                "t": round(event["timestamp_lsl_s"] - start_lsl, 3),
                "type": event["event_type"],
                "note": event.get("note", ""),
                "origin": "game",
            }
        )
    game_event_types = {event["event_type"] for event in events}
    segment_markers = set(START_MARKER_CONDITIONS) | {name.replace("_START", "_END") for name in START_MARKER_CONDITIONS}
    for marker in markers:
        name = marker["marker"]
        if name in IGNORED_MARKERS or name in segment_markers or name.endswith("_START") or name.endswith("_END"):
            continue
        if name in game_event_types:
            # Already present from game_events.csv (the bridge mirrors them as markers).
            continue
        timeline_events.append(
            {
                "t": round(marker["lsl_time_s"] - start_lsl, 3),
                "type": name,
                "note": marker.get("label", ""),
                "origin": "marker",
            }
        )
    timeline_events.sort(key=lambda item: item["t"])

    segment_payload = []
    for segment in segments:
        item = dict(segment)
        item["condition_label"] = next(
            (cond.get("label", item["condition"]) for cond in taxonomy.get("conditions", []) if cond.get("id") == item["condition"]),
            item["condition"],
        )
        segment_payload.append(item)

    detected_order = str(labels.get("condition_order") or "").strip().upper()
    if detected_order not in ("CALM_STRESS", "STRESS_CALM"):
        first_stress = next(
            (m["lsl_time_s"] for m in markers if m.get("marker") in ("STRESS_START", "PROTOCOL_DRIVING_HIGH_TRAFFIC_RAIN_START")),
            None,
        )
        first_calm = next(
            (m["lsl_time_s"] for m in markers if m.get("marker") in ("CALM_START", "PROTOCOL_DRIVING_LOW_TRAFFIC_CLEAR_START")),
            None,
        )
        if first_stress is not None and first_calm is not None:
            detected_order = "STRESS_CALM" if first_stress <= first_calm else "CALM_STRESS"
        elif first_stress is not None or first_calm is not None:
            detected_order = "STRESS_CALM" if first_stress is not None else "CALM_STRESS"

    return {
        "summary": summary,
        "display_name": summary.get("display_name") or session_id,
        "alias": alias,
        "taxonomy": taxonomy,
        "questionnaire_schema": questionnaire_schema(),
        "meta": {
            "session": meta.get("session") or {},
            "stream": meta.get("stream") or {},
            "signal_profile": signal_profile,
            "counts": meta.get("counts") or {},
            "files": sorted(
                path.name
                for path in raw_dir.glob(f"{session_id}_*")
                if path.is_file()
            ),
        },
        "start_lsl_s": start_lsl,
        "features": feature_series,
        "telemetry": telemetry_series,
        "events": timeline_events,
        "segments": segment_payload,
        "segments_source": segment_info["source"],
        "unclosed": segment_info["unclosed"],
        "detected_condition_order": detected_order,
        "questionnaires": _flatten_questions(labels),
    }
