"""Questionnaire forms and scoring for the NeuroDrive study.

Definitions follow study/06_questionnaire_pack.md:

- Pre-session Form A (demographics, driving/simulator experience, health/comfort)
- STAI-6 (6 items, 1-4; reverse items 1, 4, 5 -> indices 0, 3, 4; raw 6-24;
  optional 20-80 conversion = raw * 20 / 6)
- SAM valence and arousal (1-9 each)
- NASA-TLX raw (6 subscales 0-100, unweighted mean)
- Simulator discomfort checklist (short 10-item adaptation, 0-3 items, total
  0-30, flag any item >= 2; not the full validated SSQ)
- Post-condition questions (Form F + optional open questions)
- Post-session questions (Form G + optional open questions)

Stored format in data/labels/<session>.json:::

    "questionnaires": {
      "pre_session": {"pre_session_form": {...}},
      "baseline": {"stai6": [...], "sam": {...}, "ssq": [...]},
      "post_calm": {
        "stai6": [1, 2, 3, 4, 1, 2],
        "sam": {"valence": 6, "arousal": 4},
        "nasa_tlx": {"mental": 50, "physical": 20, ...},
        "post_condition": {"stress_rating": 3, ...}
      },
      ...
    },
    "questionnaire_meta": {
      "baseline": {
        "status": "complete",
        "source": "live_gate",
        "administered_at_iso": "2026-..."
      }
    }

Scores are always recomputed from the raw responses; the dashboard never has to
trust a previously stored total. Existing labels files without the new
pre-session/meta keys remain valid.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Tuple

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

NASA_TLX_ITEMS: List[Dict[str, Any]] = [
    {
        "id": "mental",
        "label": "Mental demand",
        "question": "How much thinking, deciding, and looking around did the drive require?",
        "hint": "Was the drive easy or demanding, simple or complex?",
        "min_label": "Very low",
        "max_label": "Very high",
    },
    {
        "id": "physical",
        "label": "Physical demand",
        "question": "How much physical effort did the drive require?",
        "hint": "Steering, pedals, and body effort.",
        "min_label": "Very low",
        "max_label": "Very high",
    },
    {
        "id": "temporal",
        "label": "Time pressure",
        "question": "How much time pressure did you feel?",
        "hint": "Was the pace slow and relaxed or fast and frantic?",
        "min_label": "Very low",
        "max_label": "Very high",
    },
    {
        "id": "performance",
        "label": "Performance",
        "question": "How well did you do what was asked?",
        "hint": "0 = perfect performance, 100 = failed. Lower is better on this item.",
        "min_label": "Perfect (0)",
        "max_label": "Failed (100)",
    },
    {
        "id": "effort",
        "label": "Effort",
        "question": "How hard did you have to work to do well?",
        "hint": "How much effort did it take to reach your level of performance?",
        "min_label": "Very low",
        "max_label": "Very high",
    },
    {
        "id": "frustration",
        "label": "Frustration",
        "question": "How irritated, stressed, discouraged, or annoyed did you feel?",
        "hint": "Higher means more frustration or stress.",
        "min_label": "Very low",
        "max_label": "Very high",
    },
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

PRE_SESSION_FIELDS: List[Dict[str, Any]] = [
    {
        "id": "age",
        "label": "Age (years)",
        "type": "number",
        "min": 18,
        "max": 100,
        "step": 1,
        "required": True,
    },
    {
        "id": "gender",
        "label": "Gender (optional)",
        "type": "select",
        "options": ["Woman", "Man", "Non-binary", "Prefer not to say", "Self-describe"],
        "required": False,
    },
    {
        "id": "gender_self",
        "label": "Self-describe (optional)",
        "type": "text",
        "required": False,
    },
    {
        "id": "licence_years",
        "label": "Years holding a full driving licence",
        "type": "number",
        "min": 0,
        "max": 70,
        "step": 0.5,
        "required": True,
    },
    {
        "id": "drive_frequency",
        "label": "How often do you drive?",
        "type": "select",
        "options": ["Daily", "Several times a week", "Weekly", "Monthly", "Rarely / never"],
        "required": True,
    },
    {
        "id": "annual_distance",
        "label": "Approximate distance driven per year",
        "type": "select",
        "options": ["Less than 5,000 km", "5,000-15,000 km", "15,001-30,000 km", "More than 30,000 km", "Not sure"],
        "required": False,
    },
    {
        "id": "transmission",
        "label": "Usual transmission",
        "type": "select",
        "options": ["Automatic", "Manual", "Both", "Not applicable"],
        "required": False,
    },
    {
        "id": "sim_experience",
        "label": "Driving or racing simulator / game experience",
        "type": "select",
        "options": ["None", "Less than 10 hours", "10-50 hours", "More than 50 hours"],
        "required": True,
    },
    {
        "id": "wheel_experience",
        "label": "Used a steering-wheel and pedal setup before?",
        "type": "select",
        "options": ["Never", "Once or twice", "Occasionally", "Regularly"],
        "required": False,
    },
    {
        "id": "motion_sickness",
        "label": "How easily do you get motion sickness?",
        "type": "select",
        "options": ["Never", "Mild", "Moderate", "Severe"],
        "required": True,
    },
    {
        "id": "caffeine",
        "label": "Caffeine in the last 4 hours",
        "type": "select",
        "options": ["None", "1 cup", "2 cups", "3 or more cups"],
        "required": False,
    },
    {
        "id": "sleep_hours",
        "label": "Hours slept last night",
        "type": "number",
        "min": 0,
        "max": 24,
        "step": 0.5,
        "required": False,
    },
    {
        "id": "sleep_quality",
        "label": "Sleep quality last night",
        "type": "select",
        "options": ["Good", "Fair", "Poor"],
        "required": False,
    },
    {
        "id": "health_change",
        "label": "Any health change since screening?",
        "type": "select",
        "options": ["No", "Yes"],
        "required": True,
    },
    {
        "id": "health_change_detail",
        "label": "If yes, describe (optional)",
        "type": "text",
        "required": False,
    },
    {
        "id": "glasses",
        "label": "Wearing glasses or contacts now?",
        "type": "select",
        "options": ["No", "Glasses", "Contacts"],
        "required": False,
    },
    {
        "id": "discomfort",
        "label": "Any discomfort right now (headache, nausea, dizziness, fatigue)?",
        "type": "select",
        "options": ["No", "Yes"],
        "required": True,
    },
    {
        "id": "discomfort_detail",
        "label": "If yes, describe (optional)",
        "type": "text",
        "required": False,
    },
    {
        "id": "consent_ack",
        "label": "I understand I can stop at any time.",
        "type": "select",
        "options": ["Yes"],
        "required": True,
    },
]

POST_CONDITION_FIELDS: List[Dict[str, Any]] = [
    {
        "id": "stress_rating",
        "label": "How stressful was this drive?",
        "type": "scale",
        "control": "slider",
        "min": 0,
        "max": 10,
        "min_label": "Not at all",
        "mid_label": "Moderate",
        "max_label": "Extremely",
        "required": True,
    },
    {
        "id": "demand_vs_normal",
        "label": "How demanding was this drive compared with a normal drive?",
        "type": "scale",
        "control": "slider",
        "min": 1,
        "max": 5,
        "min_label": "Much less",
        "mid_label": "About the same",
        "max_label": "Much more",
        "required": True,
    },
    {
        "id": "realism",
        "label": "How realistic did the drive feel?",
        "type": "scale",
        "control": "slider",
        "min": 1,
        "max": 5,
        "min_label": "Not at all",
        "mid_label": "Somewhat",
        "max_label": "Very realistic",
        "required": True,
    },
    {
        "id": "engagement",
        "label": "How engaged were you in the drive?",
        "type": "scale",
        "control": "slider",
        "min": 1,
        "max": 5,
        "min_label": "Not at all",
        "mid_label": "Somewhat",
        "max_label": "Very engaged",
        "required": True,
    },
    {
        "id": "control",
        "label": "How much control did you feel you had?",
        "type": "scale",
        "control": "slider",
        "min": 1,
        "max": 5,
        "min_label": "None",
        "mid_label": "Some",
        "max_label": "Complete",
        "required": True,
    },
    {
        "id": "monitoring",
        "label": "How much did you have to monitor traffic and time?",
        "type": "scale",
        "control": "slider",
        "min": 0,
        "max": 10,
        "min_label": "Not at all",
        "mid_label": "Moderate",
        "max_label": "Very much",
        "required": True,
    },
    {
        "id": "discomfort",
        "label": "Physical discomfort during this drive (optional)",
        "type": "textarea",
        "required": False,
    },
    {
        "id": "calm_stress_reason",
        "label": "What made this drive feel calm or stressful? (optional)",
        "type": "textarea",
        "required": False,
    },
    {
        "id": "attention_factors",
        "label": "Was there anything that affected your driving or attention during this drive? (optional)",
        "type": "textarea",
        "required": False,
    },
    {
        "id": "other_comments",
        "label": "Any other comments about this drive? (optional)",
        "type": "textarea",
        "required": False,
    },
]

POST_SESSION_FIELDS: List[Dict[str, Any]] = [
    {
        "id": "overall",
        "label": "Overall, how was the session?",
        "type": "scale",
        "control": "slider",
        "min": 1,
        "max": 5,
        "min_label": "Very unpleasant",
        "mid_label": "Neutral",
        "max_label": "Very pleasant",
        "required": True,
    },
    {
        "id": "comfort",
        "label": "How comfortable were you?",
        "type": "scale",
        "control": "slider",
        "min": 1,
        "max": 5,
        "min_label": "Very uncomfortable",
        "mid_label": "Neutral",
        "max_label": "Very comfortable",
        "required": True,
    },
    {
        "id": "tired",
        "label": "How tired are you now?",
        "type": "scale",
        "control": "slider",
        "min": 1,
        "max": 5,
        "min_label": "Not at all",
        "mid_label": "Moderately",
        "max_label": "Very tired",
        "required": True,
    },
    {
        "id": "motivation",
        "label": "How motivated were you to do the drives?",
        "type": "scale",
        "control": "slider",
        "min": 1,
        "max": 5,
        "min_label": "Not at all",
        "mid_label": "Moderately",
        "max_label": "Very motivated",
        "required": True,
    },
    {
        "id": "symptoms",
        "label": "Any symptoms now? (optional)",
        "type": "textarea",
        "required": False,
    },
    {
        "id": "which_more_stressful",
        "label": "Which drive felt more stressful, and why? (optional)",
        "type": "textarea",
        "required": False,
    },
    {
        "id": "difference_from_description",
        "label": "Did the two drives feel different in the way the researcher described? If not, what was different? (optional)",
        "type": "textarea",
        "required": False,
    },
    {
        "id": "manage_demands",
        "label": "What did you do to manage the demands of the drives? (optional)",
        "type": "textarea",
        "required": False,
    },
    {
        "id": "improvements",
        "label": "What could be improved about the session or simulator setup? (optional)",
        "type": "textarea",
        "required": False,
    },
    {
        "id": "other_feedback",
        "label": "Anything else you would like the researcher to know? (optional)",
        "type": "textarea",
        "required": False,
    },
]

INSTRUMENTS: Dict[str, Dict[str, Any]] = {
    "pre_session_form": {
        "id": "pre_session_form",
        "label": "Pre-session information (Form A)",
        "type": "fields",
        "fields": PRE_SESSION_FIELDS,
        "note": (
            "Completed once before setup/driving. Use the participant code only; "
            "do not enter names, phone numbers, or IC/passport numbers."
        ),
    },
    "stai6": {
        "id": "stai6",
        "label": "How you feel right now (STAI-6)",
        "type": "items",
        "items": STAI6_ITEMS,
        "scale": [1, 2, 3, 4],
        "scale_labels": ["Not at all", "Somewhat", "Moderately so", "Very much so"],
        "note": "Choose the answer that best describes how you feel right now, at this moment. There are no right or wrong answers.",
    },
    "sam": {
        "id": "sam",
        "label": "How you feel right now (SAM)",
        "type": "scales",
        "scales": [
            {
                "id": "valence",
                "label": "How pleasant or unpleasant do you feel right now?",
                "hint": "Move the slider to the point that matches how you feel.",
                "min": 1,
                "max": 9,
                "step": 1,
                "control": "slider",
                "min_label": "Unpleasant",
                "mid_label": "Neutral",
                "max_label": "Pleasant",
            },
            {
                "id": "arousal",
                "label": "How calm or activated do you feel right now?",
                "hint": "Calm/relaxed is on the left; excited/worked-up is on the right.",
                "min": 1,
                "max": 9,
                "step": 1,
                "control": "slider",
                "min_label": "Calm",
                "mid_label": "Neutral",
                "max_label": "Activated",
            },
        ],
        "note": "Text-only adaptation of the Self-Assessment Manikin (SAM) valence and arousal scales.",
    },
    "nasa_tlx": {
        "id": "nasa_tlx",
        "label": "Workload of the drive you just completed (NASA-TLX)",
        "type": "sliders",
        "items": NASA_TLX_ITEMS,
        "min": 0,
        "max": 100,
        "step": 5,
        "note": "Rate each item for the drive you have just completed. 0 = very low, 100 = very high. Higher means more workload, except Performance where 0 = perfect and 100 = failed.",
    },
    "ssq": {
        "id": "ssq",
        "label": "Simulator discomfort checklist (short form)",
        "type": "items",
        "items": SSQ_ITEMS,
        "scale": [0, 1, 2, 3],
        "scale_labels": ["None", "Slight", "Moderate", "Severe"],
        "note": "Short 10-item checklist adapted from SSQ (Kennedy et al., 1993); it is not the full validated SSQ. Choose how much each symptom applies right now. If any symptom is moderate or severe, tell the researcher.",
    },
    "post_condition": {
        "id": "post_condition",
        "label": "About this drive",
        "type": "fields",
        "fields": POST_CONDITION_FIELDS,
        "note": "Answer about the drive you have just completed.",
    },
    "post_session": {
        "id": "post_session",
        "label": "About the whole session",
        "type": "fields",
        "fields": POST_SESSION_FIELDS,
        "note": "Answer about the whole session.",
    },
}

TIMEPOINTS: List[Dict[str, Any]] = [
    {
        "id": "pre_session",
        "label": "Pre-session",
        "short_label": "Pre-session",
        "when": "Before setup / before driving",
        "condition": "",
        "instruments": ["pre_session_form"],
    },
    {
        "id": "baseline",
        "label": "Baseline (pre-drive)",
        "short_label": "Baseline",
        "when": "After resting eye-baseline blocks, before emotion videos / driving",
        "condition": "",
        "instruments": ["stai6", "sam", "ssq"],
        "instrument_labels": {"ssq": "Simulator discomfort checklist (short form, pre-drive)"},
    },
    {
        "id": "post_calm",
        "label": "After calm drive",
        "short_label": "Post-calm",
        "when": "Immediately after the calm drive",
        "condition": "CALM",
        "instruments": ["stai6", "sam", "nasa_tlx", "post_condition"],
    },
    {
        "id": "post_stress",
        "label": "After stress drive",
        "short_label": "Post-stress",
        "when": "Immediately after the stress drive",
        "condition": "STRESS",
        "instruments": ["stai6", "sam", "nasa_tlx", "post_condition"],
    },
    {
        "id": "post_session",
        "label": "Post-session",
        "short_label": "Post-session",
        "when": "After all tasks, before leaving",
        "condition": "",
        "instruments": ["ssq", "post_session"],
        "instrument_labels": {"ssq": "Simulator discomfort checklist (short form, post-session)"},
    },
]

TIMEPOINT_IDS = [tp["id"] for tp in TIMEPOINTS]
REQUIRED_TIMEPOINTS = ("post_calm", "post_stress")
SCHEDULED_TIMEPOINTS = tuple(TIMEPOINT_IDS)


def ordered_timepoints(condition_order: str = "") -> List[Dict[str, Any]]:
    """Return timepoints in the order experienced in a session.

    ``condition_order`` is ``STRESS_CALM``, ``CALM_STRESS`` or empty (defaults
    to the current protocol order: stress first, then calm).
    """
    lookup = {tp["id"]: tp for tp in TIMEPOINTS}
    order = str(condition_order or "").strip().upper()
    drive_order = ["post_calm", "post_stress"] if order == "CALM_STRESS" else ["post_stress", "post_calm"]
    return [lookup[tid] for tid in ["pre_session", "baseline", *drive_order, "post_session"]]


def questionnaire_schema() -> Dict[str, Any]:
    """JSON-serialisable schema for the live dashboard and Review."""
    return {
        "instruments": INSTRUMENTS,
        "timepoints": TIMEPOINTS,
        "required_timepoints": list(REQUIRED_TIMEPOINTS),
        "scheduled_timepoints": list(SCHEDULED_TIMEPOINTS),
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
        "label": "Simulator discomfort checklist (short form; not full SSQ)",
    }


def _score_fields(fields: List[Dict[str, Any]], values: Any) -> Dict[str, Any]:
    data = values if isinstance(values, dict) else {}
    result: Dict[str, Any] = {}
    complete = True
    missing: List[str] = []
    for field in fields:
        key = field["id"]
        field_type = field.get("type", "scale")
        if field_type in ("text", "textarea"):
            result[key] = str(data.get(key) or "").strip()
            continue
        required = bool(field.get("required", field_type not in ("text", "textarea")))
        if field_type == "select":
            text = str(data.get(key) or "").strip()
            options = field.get("options") or []
            if options and text and text not in [str(option) for option in options]:
                text = ""
            result[key] = text
            if required and not text:
                complete = False
                missing.append(field.get("label") or key)
        elif field_type == "number":
            number = _in_range(data.get(key), field.get("min", -1e9), field.get("max", 1e9))
            rounded: Optional[float]
            if number is None:
                rounded = None
            elif float(number).is_integer():
                rounded = int(number)
            else:
                rounded = round(float(number), 2)
            result[key] = rounded
            if required and rounded is None:
                complete = False
                missing.append(field.get("label") or key)
        else:
            number = _in_range(data.get(key), field["min"], field["max"])
            result[key] = int(round(number)) if number is not None else None
            if required and number is None:
                complete = False
                missing.append(field.get("label") or key)
    return {"complete": complete, "missing": missing, **result}


def score_pre_session_form(values: Any) -> Dict[str, Any]:
    return _score_fields(PRE_SESSION_FIELDS, values)


def score_post_condition(values: Any) -> Dict[str, Any]:
    return _score_fields(POST_CONDITION_FIELDS, values)


def score_post_session(values: Any) -> Dict[str, Any]:
    return _score_fields(POST_SESSION_FIELDS, values)


def score_timepoint(timepoint_id: str, values: Any) -> Dict[str, Any]:
    data = values if isinstance(values, dict) else {}
    timepoint = next((tp for tp in TIMEPOINTS if tp["id"] == timepoint_id), None)
    if timepoint is None:
        return {"id": timepoint_id, "instruments": {}, "complete": False, "missing": []}
    scored: Dict[str, Any] = {}
    missing: List[str] = []
    for instrument in timepoint["instruments"]:
        raw = data.get(instrument)
        if instrument == "pre_session_form":
            scored[instrument] = score_pre_session_form(raw)
        elif instrument == "stai6":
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
        if not scored.get(instrument, {}).get("complete"):
            missing.append(instrument)
    complete = all(item.get("complete") for item in scored.values()) if scored else False
    return {
        "id": timepoint_id,
        "label": timepoint["label"],
        "instruments": scored,
        "complete": complete,
        "missing": missing,
    }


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


def timepoint_status(
    timepoint_id: str,
    questionnaires: Any,
    meta: Any = None,
) -> Dict[str, Any]:
    """Status of one scheduled timepoint: complete, skipped, partial or missing."""
    data = questionnaires if isinstance(questionnaires, dict) else {}
    meta_data = meta if isinstance(meta, dict) else {}
    tp_meta = meta_data.get(timepoint_id) if isinstance(meta_data.get(timepoint_id), dict) else {}
    raw = data.get(timepoint_id)
    scored = score_timepoint(timepoint_id, raw)
    if tp_meta.get("status") == "skipped":
        return {
            "id": timepoint_id,
            "status": "skipped",
            "complete": False,
            "scored": scored,
            "meta": tp_meta,
        }
    if scored.get("complete"):
        return {
            "id": timepoint_id,
            "status": "complete",
            "complete": True,
            "scored": scored,
            "meta": tp_meta,
        }
    has_data = isinstance(raw, dict) and any(
        value not in (None, "", [], {}) for value in raw.values()
    )
    return {
        "id": timepoint_id,
        "status": "partial" if has_data else "missing",
        "complete": False,
        "scored": scored,
        "meta": tp_meta,
    }


def schedule_completeness(questionnaires: Any, meta: Any = None) -> Dict[str, Any]:
    """Completeness of every scheduled timepoint (separate from primary rule)."""
    data = questionnaires if isinstance(questionnaires, dict) else {}
    meta_data = meta if isinstance(meta, dict) else {}
    timepoints: Dict[str, Any] = {}
    missing: List[str] = []
    skipped: List[str] = []
    for timepoint in TIMEPOINTS:
        tid = timepoint["id"]
        status = timepoint_status(tid, data, meta_data)
        timepoints[tid] = {
            "status": status["status"],
            "complete": status["complete"],
            "missing": status["scored"].get("missing", []),
            "meta": status["meta"],
        }
        if status["status"] == "skipped":
            skipped.append(tid)
        elif not status["complete"]:
            missing.append(tid)
    return {
        "complete": not missing and not skipped,
        "missing": missing,
        "skipped": skipped,
        "timepoints": timepoints,
    }


def validate_timepoint_submission(timepoint_id: str, values: Any) -> Tuple[Dict[str, Any], List[str]]:
    """Validate one live timepoint submission; return (data, friendly errors)."""
    timepoint = next((tp for tp in TIMEPOINTS if tp["id"] == timepoint_id), None)
    if timepoint is None:
        return {}, [f"Unknown questionnaire timepoint: {timepoint_id}"]
    if not isinstance(values, dict):
        return {}, ["Questionnaire answers must be an object."]
    scored = score_timepoint(timepoint_id, values)
    errors: List[str] = []
    for inst_id in scored.get("missing", []):
        inst = INSTRUMENTS.get(inst_id, {})
        errors.append(f"{inst.get('label', inst_id)} is incomplete")
    return values, errors


def flatten_questionnaires(questionnaires: Any, meta: Any = None) -> List[Dict[str, Any]]:
    """Flatten scored questionnaire data into rows (one per timepoint)."""
    scores = score_session(questionnaires)
    meta_data = meta if isinstance(meta, dict) else {}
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
        pre = scored.get("pre_session_form", {})
        tp_meta = meta_data.get(tid) if isinstance(meta_data.get(tid), dict) else {}
        rows.append(
            {
                "timepoint": tid,
                "status": tp_meta.get("status") or ("complete" if scores[tid]["complete"] else "missing"),
                "source": tp_meta.get("source") or "",
                "administered_at_iso": tp_meta.get("administered_at_iso") or "",
                "skip_reason": tp_meta.get("skip_reason") or "",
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
                "calm_stress_reason": post.get("calm_stress_reason") or "",
                "attention_factors": post.get("attention_factors") or "",
                "other_comments": post.get("other_comments") or "",
                "overall": post_session.get("overall"),
                "comfort": post_session.get("comfort"),
                "tired": post_session.get("tired"),
                "motivation": post_session.get("motivation"),
                "symptoms": post_session.get("symptoms") or "",
                "which_more_stressful": post_session.get("which_more_stressful") or "",
                "difference_from_description": post_session.get("difference_from_description") or "",
                "manage_demands": post_session.get("manage_demands") or "",
                "improvements": post_session.get("improvements") or "",
                "other_feedback": post_session.get("other_feedback") or "",
                "pre_age": pre.get("age"),
                "pre_gender": pre.get("gender") or "",
                "pre_gender_self": pre.get("gender_self") or "",
                "pre_licence_years": pre.get("licence_years"),
                "pre_drive_frequency": pre.get("drive_frequency") or "",
                "pre_annual_distance": pre.get("annual_distance") or "",
                "pre_transmission": pre.get("transmission") or "",
                "pre_sim_experience": pre.get("sim_experience") or "",
                "pre_wheel_experience": pre.get("wheel_experience") or "",
                "pre_motion_sickness": pre.get("motion_sickness") or "",
                "pre_caffeine": pre.get("caffeine") or "",
                "pre_sleep_hours": pre.get("sleep_hours"),
                "pre_sleep_quality": pre.get("sleep_quality") or "",
                "pre_health_change": pre.get("health_change") or "",
                "pre_health_change_detail": pre.get("health_change_detail") or "",
                "pre_glasses": pre.get("glasses") or "",
                "pre_discomfort": pre.get("discomfort") or "",
                "pre_discomfort_detail": pre.get("discomfort_detail") or "",
                "pre_consent_ack": pre.get("consent_ack") or "",
            }
        )
    return rows
