"""Questionnaire forms and scoring for the NeuroDrive study.

Definitions follow study/06_questionnaire_pack.md:

- STAI-6 (6 items, 1-4; reverse items 1, 4, 5 -> indices 0, 3, 4; raw 6-24;
  optional 20-80 conversion = raw * 20 / 6)
- SAM valence and arousal (1-9 each)
- NASA-TLX raw (6 subscales 0-100, unweighted mean)
- SSQ-style short checklist (10 items 0-3, total 0-30, flag any item >= 2)
- Post-condition questions (Form F)
- Post-session questions (Form G)

Stored format in data/labels/<session>.json::

    "questionnaires": {
      "post_calm": {
        "stai6": [1, 2, 3, 4, 1, 2],
        "sam": {"valence": 6, "arousal": 4},
        "nasa_tlx": {"mental": 50, "physical": 20, ...},
        "post_condition": {"stress_rating": 3, ...}
      },
      ...
    }

Scores are always recomputed from the raw responses; the dashboard never has to
trust a previously stored total.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional

STAI6_ITEMS: List[str] = [
    "I feel calm",
    "I feel tense",
    "I feel upset",
    "I am relaxed",
    "I feel content",
    "I am worried",
]
STAI6_REVERSE = (0, 3, 4)
STAI6_MIN = 1
STAI6_MAX = 4

NASA_TLX_ITEMS: List[Dict[str, str]] = [
    {"id": "mental", "label": "Mental demand", "hint": "How much mental and perceptual activity was required?"},
    {"id": "physical", "label": "Physical demand", "hint": "How much physical activity was required?"},
    {"id": "temporal", "label": "Temporal demand", "hint": "How much time pressure did you feel?"},
    {"id": "performance", "label": "Performance", "hint": "0 = perfect, 100 = failure"},
    {"id": "effort", "label": "Effort", "hint": "How hard did you have to work?"},
    {"id": "frustration", "label": "Frustration", "hint": "How insecure, discouraged, irritated or stressed did you feel?"},
]

SSQ_ITEMS: List[str] = [
    "General discomfort",
    "Fatigue",
    "Headache",
    "Eyestrain",
    "Difficulty focusing",
    "Increased salivation",
    "Sweating",
    "Nausea",
    "Difficulty concentrating",
    "Dizziness",
]

POST_CONDITION_FIELDS: List[Dict[str, Any]] = [
    {"id": "stress_rating", "label": "How stressful was this drive?", "type": "scale", "min": 0, "max": 10, "min_label": "Not at all", "max_label": "Extremely"},
    {"id": "demand_vs_normal", "label": "How demanding was it compared with a normal drive?", "type": "scale", "min": 1, "max": 5, "min_label": "Much less", "max_label": "Much more"},
    {"id": "realism", "label": "How realistic did the drive feel?", "type": "scale", "min": 1, "max": 5, "min_label": "Not at all", "max_label": "Very"},
    {"id": "engagement", "label": "How engaged were you in the drive?", "type": "scale", "min": 1, "max": 5, "min_label": "Not at all", "max_label": "Very"},
    {"id": "control", "label": "How much control did you feel you had?", "type": "scale", "min": 1, "max": 5, "min_label": "None", "max_label": "Complete"},
    {"id": "monitoring", "label": "How much did you have to monitor traffic and time?", "type": "scale", "min": 0, "max": 10, "min_label": "Not at all", "max_label": "Very much"},
    {"id": "discomfort", "label": "Physical discomfort (describe, or leave blank)", "type": "text"},
]

POST_SESSION_FIELDS: List[Dict[str, Any]] = [
    {"id": "overall", "label": "Overall, how was the session?", "type": "scale", "min": 1, "max": 5, "min_label": "Very unpleasant", "max_label": "Very pleasant"},
    {"id": "comfort", "label": "How comfortable were you?", "type": "scale", "min": 1, "max": 5, "min_label": "Very uncomfortable", "max_label": "Very comfortable"},
    {"id": "tired", "label": "How tired are you now?", "type": "scale", "min": 1, "max": 5, "min_label": "Not at all", "max_label": "Very tired"},
    {"id": "motivation", "label": "How motivated were you to do the drives?", "type": "scale", "min": 1, "max": 5, "min_label": "Not at all", "max_label": "Very"},
    {"id": "symptoms", "label": "Any symptoms now? (describe, or leave blank)", "type": "text"},
]

INSTRUMENTS: Dict[str, Dict[str, Any]] = {
    "stai6": {
        "id": "stai6",
        "label": "STAI-6 (state anxiety)",
        "type": "items",
        "items": STAI6_ITEMS,
        "scale": [1, 2, 3, 4],
        "scale_labels": ["Not at all", "Somewhat", "Moderately so", "Very much so"],
        "note": "Answer how you feel right now, at this moment.",
    },
    "sam": {
        "id": "sam",
        "label": "SAM (affect)",
        "type": "scales",
        "scales": [
            {"id": "valence", "label": "Valence", "min": 1, "max": 9, "min_label": "Unpleasant", "mid_label": "Neutral", "max_label": "Pleasant"},
            {"id": "arousal", "label": "Arousal", "min": 1, "max": 9, "min_label": "Calm", "mid_label": "Neutral", "max_label": "Excited / activated"},
        ],
    },
    "nasa_tlx": {
        "id": "nasa_tlx",
        "label": "NASA-TLX (raw workload)",
        "type": "sliders",
        "items": NASA_TLX_ITEMS,
        "min": 0,
        "max": 100,
    },
    "ssq": {
        "id": "ssq",
        "label": "SSQ-style checklist (short form)",
        "type": "items",
        "items": SSQ_ITEMS,
        "scale": [0, 1, 2, 3],
        "scale_labels": ["None", "Slight", "Moderate", "Severe"],
        "note": "Short adaptation, not the full validated SSQ.",
    },
    "post_condition": {
        "id": "post_condition",
        "label": "Post-condition questions",
        "type": "fields",
        "fields": POST_CONDITION_FIELDS,
    },
    "post_session": {
        "id": "post_session",
        "label": "Post-session questions",
        "type": "fields",
        "fields": POST_SESSION_FIELDS,
    },
}

TIMEPOINTS: List[Dict[str, Any]] = [
    {
        "id": "baseline",
        "label": "Baseline (pre-drive)",
        "instruments": ["stai6", "sam", "ssq"],
        "instrument_labels": {"ssq": "SSQ-style checklist (pre-drive)"},
    },
    {
        "id": "post_calm",
        "label": "Post-calm",
        "instruments": ["stai6", "sam", "nasa_tlx", "post_condition"],
    },
    {
        "id": "post_stress",
        "label": "Post-stress",
        "instruments": ["stai6", "sam", "nasa_tlx", "post_condition"],
    },
    {
        "id": "post_session",
        "label": "Post-session",
        "instruments": ["ssq", "post_session"],
        "instrument_labels": {"ssq": "SSQ-style checklist (post-session)"},
    },
]

TIMEPOINT_IDS = [tp["id"] for tp in TIMEPOINTS]
REQUIRED_TIMEPOINTS = ("post_calm", "post_stress")


def questionnaire_schema() -> Dict[str, Any]:
    """JSON-serialisable schema for the review dashboard."""
    return {
        "instruments": INSTRUMENTS,
        "timepoints": TIMEPOINTS,
        "required_timepoints": list(REQUIRED_TIMEPOINTS),
    }


def _number(value: Any) -> Optional[float]:
    if value is None or value == "":
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    if number != number:  # NaN
        return None
    return number


def _in_range(value: Any, low: float, high: float) -> Optional[float]:
    number = _number(value)
    if number is None or number < low or number > high:
        return None
    return number


def score_stai6(values: Any) -> Dict[str, Any]:
    items = values if isinstance(values, (list, tuple)) else []
    responses: List[Optional[int]] = []
    for index in range(len(STAI6_ITEMS)):
        raw = items[index] if index < len(items) else None
        number = _in_range(raw, STAI6_MIN, STAI6_MAX)
        responses.append(int(round(number)) if number is not None else None)
    complete = all(value is not None for value in responses)
    scored: List[Optional[int]] = []
    for index, value in enumerate(responses):
        if value is None:
            scored.append(None)
        elif index in STAI6_REVERSE:
            scored.append(STAI6_MAX + STAI6_MIN - value)
        else:
            scored.append(value)
    raw_total = sum(scored) if complete else None
    normalized = round(raw_total * 20.0 / 6.0, 2) if raw_total is not None else None
    return {
        "complete": complete,
        "responses": responses,
        "scored": scored,
        "raw": raw_total,
        "normalized": normalized,
    }


def score_sam(values: Any) -> Dict[str, Any]:
    data = values if isinstance(values, dict) else {}
    valence = _in_range(data.get("valence"), 1, 9)
    arousal = _in_range(data.get("arousal"), 1, 9)
    return {
        "complete": valence is not None and arousal is not None,
        "valence": int(valence) if valence is not None else None,
        "arousal": int(arousal) if arousal is not None else None,
    }


def score_nasa_tlx(values: Any) -> Dict[str, Any]:
    data = values if isinstance(values, dict) else {}
    ratings: Dict[str, Optional[int]] = {}
    for item in NASA_TLX_ITEMS:
        number = _in_range(data.get(item["id"]), 0, 100)
        ratings[item["id"]] = int(round(number)) if number is not None else None
    complete = all(value is not None for value in ratings.values())
    mean = round(sum(ratings.values()) / len(ratings), 2) if complete else None
    return {"complete": complete, "ratings": ratings, "mean": mean}


def score_ssq(values: Any) -> Dict[str, Any]:
    items = values if isinstance(values, (list, tuple)) else []
    responses: List[Optional[int]] = []
    for index in range(len(SSQ_ITEMS)):
        raw = items[index] if index < len(items) else None
        number = _in_range(raw, 0, 3)
        responses.append(int(round(number)) if number is not None else None)
    complete = all(value is not None for value in responses)
    total = sum(responses) if complete else None
    flagged = [
        SSQ_ITEMS[index]
        for index, value in enumerate(responses)
        if value is not None and value >= 2
    ]
    return {
        "complete": complete,
        "responses": responses,
        "total": total,
        "any_flag": bool(flagged),
        "flagged_items": flagged,
    }


def _score_fields(fields: List[Dict[str, Any]], values: Any) -> Dict[str, Any]:
    data = values if isinstance(values, dict) else {}
    result: Dict[str, Any] = {}
    complete = True
    for field in fields:
        key = field["id"]
        if field["type"] == "text":
            result[key] = str(data.get(key) or "").strip()
        else:
            number = _in_range(data.get(key), field["min"], field["max"])
            result[key] = int(round(number)) if number is not None else None
            if number is None and key == "stress_rating":
                complete = False
    return {"complete": complete, **result}


def score_post_condition(values: Any) -> Dict[str, Any]:
    return _score_fields(POST_CONDITION_FIELDS, values)


def score_post_session(values: Any) -> Dict[str, Any]:
    return _score_fields(POST_SESSION_FIELDS, values)


def score_timepoint(timepoint_id: str, values: Any) -> Dict[str, Any]:
    data = values if isinstance(values, dict) else {}
    timepoint = next((tp for tp in TIMEPOINTS if tp["id"] == timepoint_id), None)
    if timepoint is None:
        return {"id": timepoint_id, "instruments": {}, "complete": False}
    scored: Dict[str, Any] = {}
    for instrument in timepoint["instruments"]:
        raw = data.get(instrument)
        if instrument == "stai6":
            scored[instrument] = score_stai6(raw)
        elif instrument == "sam":
            scored[instrument] = score_sam(raw)
        elif instrument == "nasa_tlx":
            scored[instrument] = score_nasa_tlx(raw)
        elif instrument == "ssq":
            scored[instrument] = score_ssq(raw)
        elif instrument == "post_condition":
            scored[instrument] = score_post_condition(raw)
        elif instrument == "post_session":
            scored[instrument] = score_post_session(raw)
    complete = all(item.get("complete") for item in scored.values()) if scored else False
    return {"id": timepoint_id, "label": timepoint["label"], "instruments": scored, "complete": complete}


def score_session(questionnaires: Any) -> Dict[str, Any]:
    data = questionnaires if isinstance(questionnaires, dict) else {}
    result: Dict[str, Any] = {}
    for timepoint in TIMEPOINTS:
        result[timepoint["id"]] = score_timepoint(timepoint["id"], data.get(timepoint["id"]))
    return result


def required_completeness(questionnaires: Any) -> Dict[str, Any]:
    """Check the pre-registered required post-condition STAI-6 and SAM data."""
    data = questionnaires if isinstance(questionnaires, dict) else {}
    missing: List[str] = []
    for timepoint_id in REQUIRED_TIMEPOINTS:
        scores = score_timepoint(timepoint_id, data.get(timepoint_id))
        stai = scores["instruments"].get("stai6", {})
        sam = scores["instruments"].get("sam", {})
        if stai.get("raw") is None:
            missing.append(f"{timepoint_id}:stai6")
        if sam.get("valence") is None or sam.get("arousal") is None:
            missing.append(f"{timepoint_id}:sam")
    return {"complete": not missing, "missing": missing}


def flatten_questionnaires(questionnaires: Any) -> List[Dict[str, Any]]:
    """Flatten scored questionnaire data into rows (one per timepoint)."""
    scores = score_session(questionnaires)
    rows: List[Dict[str, Any]] = []
    for timepoint in TIMEPOINTS:
        tid = timepoint["id"]
        scored = scores[tid]["instruments"]
        stai = scored.get("stai6", {})
        sam = scored.get("sam", {})
        tlx = scored.get("nasa_tlx", {})
        ssq = scored.get("ssq", {})
        post = scored.get("post_condition", {})
        post_session = scored.get("post_session", {})
        rows.append(
            {
                "timepoint": tid,
                "stai6_raw": stai.get("raw"),
                "stai6_normalized": stai.get("normalized"),
                "sam_valence": sam.get("valence"),
                "sam_arousal": sam.get("arousal"),
                "nasa_tlx_mean": tlx.get("mean"),
                "ssq_total": ssq.get("total"),
                "ssq_any_flag": int(bool(ssq.get("any_flag"))) if ssq else None,
                "stress_rating": post.get("stress_rating"),
                "demand_vs_normal": post.get("demand_vs_normal"),
                "realism": post.get("realism"),
                "engagement": post.get("engagement"),
                "control": post.get("control"),
                "monitoring": post.get("monitoring"),
                "overall": post_session.get("overall"),
                "comfort": post_session.get("comfort"),
                "tired": post_session.get("tired"),
                "motivation": post_session.get("motivation"),
            }
        )
    return rows
