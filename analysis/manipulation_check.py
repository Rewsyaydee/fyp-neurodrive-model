#!/usr/bin/env python3
"""Manipulation check (H1) for the NeuroDrive study.

Compares post-stress vs post-calm STAI-6, SAM arousal and SAM valence (primary
manipulation-check family), plus NASA-TLX, stress rating and demand rating as
supporting measures. Follows study/09_analysis_plan.md section 6:

- paired t-test when differences are plausibly normal (Shapiro-Wilk p > 0.05),
  otherwise Wilcoxon signed-rank;
- Cohen's dz and rank-biserial effect size;
- Benjamini-Hochberg FDR within the primary family;
- order-stratified descriptive check;
- guardrail: if stress does not increase STAI-6 and arousal (with the expected
  valence direction), classifier results are interpreted as task/demand
  discrimination, not evidence of anxiety detection.
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

try:
    from scipy import stats as scipy_stats
except Exception:  # pragma: no cover - scipy is a project dependency
    scipy_stats = None

PRIMARY_METRICS = [
    ("stai6_raw", "STAI-6 raw", "greater"),
    ("sam_arousal", "SAM arousal", "greater"),
    ("sam_valence", "SAM valence", "less"),
]
SUPPORTING_METRICS = [
    ("nasa_tlx_mean", "NASA-TLX raw mean", "greater"),
    ("stress_rating", "Stress rating (0-10)", "greater"),
    ("demand_vs_normal", "Demand vs normal (1-5)", "greater"),
]


def _num(value: Any) -> Optional[float]:
    if value is None or value == "":
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


def _mean(values: Sequence[float]) -> Optional[float]:
    return sum(values) / len(values) if values else None


def _sd(values: Sequence[float]) -> Optional[float]:
    if len(values) < 2:
        return None
    mean = sum(values) / len(values)
    return math.sqrt(sum((v - mean) ** 2 for v in values) / (len(values) - 1))


def _median(values: Sequence[float]) -> Optional[float]:
    if not values:
        return None
    ordered = sorted(values)
    n = len(ordered)
    mid = n // 2
    if n % 2:
        return ordered[mid]
    return (ordered[mid - 1] + ordered[mid]) / 2.0


def _iqr(values: Sequence[float]) -> Optional[Tuple[float, float]]:
    if len(values) < 2:
        return None
    ordered = sorted(values)

    def percentile(p: float) -> float:
        index = (len(ordered) - 1) * p
        low = int(math.floor(index))
        high = int(math.ceil(index))
        if low == high:
            return ordered[low]
        return ordered[low] + (ordered[high] - ordered[low]) * (index - low)

    return percentile(0.25), percentile(0.75)


def _bh_fdr(p_values: Sequence[Optional[float]]) -> List[Optional[float]]:
    indexed = [(i, p) for i, p in enumerate(p_values) if p is not None]
    m = len(indexed)
    adjusted: List[Optional[float]] = [None] * len(p_values)
    if m == 0:
        return adjusted
    indexed.sort(key=lambda item: item[1])
    running = 1.0
    for rank in range(m, 0, -1):
        index, p = indexed[rank - 1]
        value = min(running, p * m / rank)
        running = value
        adjusted[index] = min(1.0, max(0.0, value))
    return adjusted


def _rank_biserial(differences: Sequence[float]) -> Optional[float]:
    non_zero = [d for d in differences if abs(d) > 1e-12]
    if not non_zero:
        return 0.0
    ordered = sorted(enumerate(non_zero), key=lambda item: abs(item[1]))
    ranks = [0.0] * len(non_zero)
    i = 0
    while i < len(ordered):
        j = i
        while j + 1 < len(ordered) and abs(ordered[j + 1][1]) == abs(ordered[i][1]):
            j += 1
        average_rank = (i + j) / 2.0 + 1.0
        for k in range(i, j + 1):
            ranks[ordered[k][0]] = average_rank
        i = j + 1
    w_plus = sum(rank for value, rank in zip(non_zero, ranks) if value > 0)
    w_minus = sum(rank for value, rank in zip(non_zero, ranks) if value < 0)
    total = w_plus + w_minus
    return (w_plus - w_minus) / total if total > 0 else 0.0


def _paired_test(calm: Sequence[float], stress: Sequence[float], expected: str) -> Dict[str, Any]:
    n = len(calm)
    differences = [b - a for a, b in zip(calm, stress)]
    result: Dict[str, Any] = {
        "n": n,
        "calm_mean": round(_mean(calm), 3) if calm else None,
        "calm_sd": round(_sd(calm), 3) if _sd(calm) is not None else None,
        "stress_mean": round(_mean(stress), 3) if stress else None,
        "stress_sd": round(_sd(stress), 3) if _sd(stress) is not None else None,
        "calm_median": round(_median(calm), 3) if calm else None,
        "stress_median": round(_median(stress), 3) if stress else None,
        "calm_iqr": [round(v, 3) for v in _iqr(calm)] if _iqr(calm) else None,
        "stress_iqr": [round(v, 3) for v in _iqr(stress)] if _iqr(stress) else None,
        "mean_difference": round(_mean(differences), 3) if differences else None,
        "median_difference": round(_median(differences), 3) if differences else None,
        "expected_direction": expected,
        "direction_ok": None,
        "test": None,
        "statistic": None,
        "p_value": None,
        "p_fdr": None,
        "effect_size": None,
        "effect_size_type": None,
        "shapiro_p": None,
        "normal_assumed": None,
        "note": "",
    }
    if n < 2:
        result["note"] = "not enough paired observations"
        return result
    diff_mean = _mean(differences)
    if expected == "greater":
        result["direction_ok"] = bool(diff_mean is not None and diff_mean > 0)
    else:
        result["direction_ok"] = bool(diff_mean is not None and diff_mean < 0)
    sd_diff = _sd(differences)
    if sd_diff and sd_diff > 1e-12 and diff_mean is not None:
        result["effect_size"] = round(diff_mean / sd_diff, 3)
        result["effect_size_type"] = "cohen_dz"

    if scipy_stats is None:
        result["note"] = "scipy unavailable; test not run"
        return result

    normal = False
    if n >= 3:
        try:
            shapiro_p = float(scipy_stats.shapiro(differences).pvalue)
            result["shapiro_p"] = round(shapiro_p, 4)
            normal = shapiro_p > 0.05
        except Exception:
            normal = False
    result["normal_assumed"] = normal
    try:
        if normal:
            test = scipy_stats.ttest_rel(stress, calm)
            result["test"] = "paired_t"
            result["statistic"] = round(float(test.statistic), 4)
            result["p_value"] = round(float(test.pvalue), 6)
        else:
            if all(abs(d) < 1e-12 for d in differences):
                result["test"] = "wilcoxon"
                result["statistic"] = 0.0
                result["p_value"] = 1.0
            else:
                test = scipy_stats.wilcoxon(stress, calm, zero_method="wilcox")
                result["test"] = "wilcoxon"
                result["statistic"] = round(float(test.statistic), 4)
                result["p_value"] = round(float(test.pvalue), 6)
            result["effect_size"] = round(_rank_biserial(differences), 3)
            result["effect_size_type"] = "rank_biserial"
    except Exception as exc:
        result["note"] = f"test failed: {exc}"
    return result


def _collect_values(
    rows: Sequence[Dict[str, Any]],
) -> Tuple[Dict[str, Dict[str, Any]], Dict[str, Dict[str, str]]]:
    by_alias: Dict[str, Dict[str, Any]] = {}
    orders: Dict[str, str] = {}
    for row in rows:
        alias = str(row.get("participant_alias") or "").strip()
        timepoint = str(row.get("timepoint") or "").strip()
        if not alias or not timepoint:
            continue
        by_alias.setdefault(alias, {})[timepoint] = row
        order = str(row.get("condition_order") or "").strip().upper()
        if order:
            orders[alias] = order
    return by_alias, orders


def _run_family(
    by_alias: Dict[str, Dict[str, Any]],
    metrics: Sequence[Tuple[str, str, str]],
) -> Dict[str, Any]:
    family: Dict[str, Any] = {}
    p_values: List[Optional[float]] = []
    for key, label, expected in metrics:
        calm: List[float] = []
        stress: List[float] = []
        for alias in sorted(by_alias):
            calm_value = _num((by_alias[alias].get("post_calm") or {}).get(key))
            stress_value = _num((by_alias[alias].get("post_stress") or {}).get(key))
            if calm_value is None or stress_value is None:
                continue
            calm.append(calm_value)
            stress.append(stress_value)
        result = _paired_test(calm, stress, expected)
        result["label"] = label
        family[key] = result
        p_values.append(result.get("p_value"))
    adjusted = _bh_fdr(p_values)
    for (key, _, _), adjusted_p in zip(metrics, adjusted):
        family[key]["p_fdr"] = round(adjusted_p, 6) if adjusted_p is not None else None
    return family


def run_manipulation_check(
    questionnaire_rows: Sequence[Dict[str, Any]],
) -> Dict[str, Any]:
    by_alias, orders = _collect_values(questionnaire_rows)
    primary = _run_family(by_alias, PRIMARY_METRICS)
    supporting = _run_family(by_alias, SUPPORTING_METRICS)

    stai = primary["stai6_raw"]
    arousal = primary["sam_arousal"]
    valence = primary["sam_valence"]
    direction_ok_all = all(item.get("direction_ok") for item in (stai, arousal, valence))
    significant_core = (
        stai.get("p_fdr") is not None
        and arousal.get("p_fdr") is not None
        and stai["p_fdr"] < 0.05
        and arousal["p_fdr"] < 0.05
    )
    supported = bool(direction_ok_all and significant_core)
    interpretation = (
        "Stress condition increased self-reported anxiety/arousal in the expected direction."
        if supported
        else "Manipulation check not fully supported; interpret classifier results as task/demand "
        "discrimination, not as evidence of anxiety detection."
    )

    order_results: Dict[str, Any] = {}
    for order in ("CALM_STRESS", "STRESS_CALM"):
        subset = {alias: data for alias, data in by_alias.items() if orders.get(alias) == order}
        if not subset:
            continue
        family = _run_family(subset, PRIMARY_METRICS)
        order_results[order] = {"n": len(subset), "metrics": family}

    ssq_post: List[float] = []
    ssq_flags = 0
    for alias in by_alias:
        row = by_alias[alias].get("post_session") or {}
        total = _num(row.get("ssq_total"))
        if total is not None:
            ssq_post.append(total)
        flag = str(row.get("ssq_any_flag") or "").strip().lower()
        if flag in ("1", "true", "yes"):
            ssq_flags += 1

    return {
        "n_participants": len(by_alias),
        "primary": primary,
        "supporting": supporting,
        "order": order_results,
        "ssq_post_session": {
            "n": len(ssq_post),
            "mean_total": round(_mean(ssq_post), 2) if ssq_post else None,
            "median_total": round(_median(ssq_post), 2) if ssq_post else None,
            "n_flagged": ssq_flags,
        },
        "interpretation": {
            "direction_ok_all_primary": bool(direction_ok_all),
            "significant_stai_and_arousal_fdr": bool(significant_core),
            "manipulation_supported": supported,
            "rule": "stress > calm for STAI-6 and SAM arousal (FDR p < .05), stress < calm for SAM valence",
            "note": interpretation,
        },
    }


def read_questionnaires(path: Path) -> List[Dict[str, Any]]:
    if not path.exists():
        raise FileNotFoundError(f"questionnaires file not found: {path}")
    with path.open("r", newline="", encoding="utf-8", errors="replace") as handle:
        return [dict(row) for row in csv.DictReader(handle)]


def _format_p(value: Optional[float]) -> str:
    if value is None:
        return "n/a"
    return "< .001" if value < 0.001 else f"{value:.3f}"


def manipulation_markdown(result: Dict[str, Any]) -> str:
    lines = [
        "# Manipulation check (H1)",
        "",
        f"Participants with paired post-calm and post-stress data: **{result['n_participants']}**",
        "",
        f"**Interpretation:** {result['interpretation']['note']}",
        "",
        "## Primary family (BH-FDR within family)",
        "",
        "| Metric | n | Calm mean (SD) | Stress mean (SD) | Difference | Test | p | p (FDR) | Effect size | Direction OK |",
        "|---|---:|---:|---:|---:|---|---:|---:|---:|---|",
    ]
    for key, item in result["primary"].items():
        effect = item.get("effect_size")
        effect_text = f"{effect:.3f} ({item.get('effect_size_type')})" if effect is not None else "n/a"
        direction = "yes" if item.get("direction_ok") else ("no" if item.get("direction_ok") is False else "n/a")
        lines.append(
            f"| {item['label']} | {item['n']} | {item['calm_mean']} ({item['calm_sd']}) | "
            f"{item['stress_mean']} ({item['stress_sd']}) | {item['mean_difference']} | "
            f"{item['test'] or 'n/a'} | {_format_p(item['p_value'])} | {_format_p(item['p_fdr'])} | "
            f"{effect_text} | {direction} |"
        )
    lines.extend(
        [
            "",
            "## Supporting measures",
            "",
            "| Metric | n | Calm mean (SD) | Stress mean (SD) | Difference | p | p (FDR) | Effect size |",
            "|---|---:|---:|---:|---:|---:|---:|---:|",
        ]
    )
    for key, item in result["supporting"].items():
        effect = item.get("effect_size")
        effect_text = f"{effect:.3f} ({item.get('effect_size_type')})" if effect is not None else "n/a"
        lines.append(
            f"| {item['label']} | {item['n']} | {item['calm_mean']} ({item['calm_sd']}) | "
            f"{item['stress_mean']} ({item['stress_sd']}) | {item['mean_difference']} | "
            f"{_format_p(item['p_value'])} | {_format_p(item['p_fdr'])} | {effect_text} |"
        )
    if result.get("order"):
        lines.extend(["", "## Order check (descriptive)", "", "| Order | n | STAI-6 difference | SAM arousal difference | SAM valence difference |", "|---|---:|---:|---:|---:|"])
        for order, data in result["order"].items():
            metrics = data["metrics"]
            lines.append(
                f"| {order} | {data['n']} | {metrics['stai6_raw']['mean_difference']} | "
                f"{metrics['sam_arousal']['mean_difference']} | {metrics['sam_valence']['mean_difference']} |"
            )
    lines.append("")
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description="Run the NeuroDrive H1 manipulation check")
    parser.add_argument("--questionnaires", type=Path, default=ROOT / "data" / "processed" / "study_v1" / "questionnaires.csv")
    parser.add_argument("--out", type=Path, default=ROOT / "artifacts" / "models" / "study_v1")
    args = parser.parse_args()
    try:
        rows = read_questionnaires(args.questionnaires)
    except Exception as exc:
        print(f"ERROR: {exc}")
        return 1
    result = run_manipulation_check(rows)
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / "manipulation_check.json").write_text(
        json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    markdown = manipulation_markdown(result)
    (args.out / "manipulation_check.md").write_text(markdown, encoding="utf-8")
    print(markdown)
    return 0


if __name__ == "__main__":
    sys.exit(main())
