"""Artifact and signal-quality checks for four-channel Muse EEG.

These checks are deliberately simple and auditable. They are not a substitute for
visual review or a full artifact-subspace reconstruction pipeline, but they catch
the failure modes that dominate the existing NeuroDrive data: flat channels,
saturation/rail samples, dropouts, and gross amplitude excursions.

When both raw and filtered epochs are available, rail/saturation, NaN and
flatline checks use the raw signal while the peak-to-peak amplitude check uses
the filtered signal. This matches the offline feature extraction order and keeps
the 0-1450 unipolar OpenMuse offset from hiding saturation.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, Optional, Sequence

import numpy as np

from .features import CHANNELS, _as_2d


@dataclass(frozen=True)
class ArtifactConfig:
    amplitude_uv_peak_to_peak: float = 100.0
    flat_std_uv: float = 0.5
    rail_value: float = 1450.0
    rail_tolerance: float = 1e-6
    max_rail_fraction: float = 0.05
    max_nan_fraction: float = 0.0


def _channel_metrics(channel: np.ndarray, config: ArtifactConfig) -> Dict[str, float]:
    finite = channel[np.isfinite(channel)]
    total = max(len(channel), 1)
    if finite.size == 0:
        return {
            "peak_to_peak": 0.0,
            "std": 0.0,
            "rail_fraction": 1.0,
            "nan_fraction": 1.0,
        }
    rail = np.abs(np.abs(finite) - config.rail_value) <= config.rail_tolerance
    return {
        "peak_to_peak": float(np.ptp(finite)),
        "std": float(np.std(finite)),
        "rail_fraction": float(np.mean(rail)),
        "nan_fraction": float((total - finite.size) / total),
    }


def _channel_reasons(
    raw_metrics: Dict[str, float],
    amplitude_metrics: Dict[str, float],
    config: ArtifactConfig,
) -> List[str]:
    reasons: List[str] = []
    if raw_metrics["nan_fraction"] > config.max_nan_fraction:
        reasons.append("nan")
    if raw_metrics["rail_fraction"] > config.max_rail_fraction:
        reasons.append("rail")
    if raw_metrics["std"] < config.flat_std_uv or amplitude_metrics["std"] < config.flat_std_uv:
        reasons.append("flat")
    if amplitude_metrics["peak_to_peak"] > config.amplitude_uv_peak_to_peak:
        reasons.append("amplitude")
    return reasons


def _score_channel(
    raw_metrics: Dict[str, float],
    amplitude_metrics: Dict[str, float],
    config: ArtifactConfig,
) -> float:
    score = 100.0
    if raw_metrics["nan_fraction"] > 0:
        score -= 100.0 * raw_metrics["nan_fraction"]
    if raw_metrics["rail_fraction"] > 0:
        score -= 100.0 * min(
            1.0, raw_metrics["rail_fraction"] / max(config.max_rail_fraction, 1e-9)
        )
    if raw_metrics["std"] < config.flat_std_uv or amplitude_metrics["std"] < config.flat_std_uv:
        score -= 50.0
    if amplitude_metrics["peak_to_peak"] > config.amplitude_uv_peak_to_peak:
        score -= 50.0
    return float(max(0.0, min(100.0, score)))


def detect_bad_channels(
    epoch: np.ndarray,
    channel_names: Sequence[str] = CHANNELS,
    config: ArtifactConfig | None = None,
    raw_epoch: np.ndarray | None = None,
) -> List[str]:
    """Return channel names that fail the pre-specified quality checks."""
    config = config or ArtifactConfig()
    array = _as_2d(epoch)
    raw = _as_2d(raw_epoch) if raw_epoch is not None else array
    bad: List[str] = []
    for index, name in enumerate(channel_names):
        raw_metrics = _channel_metrics(raw[index], config)
        amp_metrics = _channel_metrics(array[index], config)
        if _channel_reasons(raw_metrics, amp_metrics, config):
            bad.append(name)
    return bad


def channel_quality_scores(
    epoch: np.ndarray,
    channel_names: Sequence[str] = CHANNELS,
    config: ArtifactConfig | None = None,
    raw_epoch: np.ndarray | None = None,
) -> Dict[str, float]:
    """Return a 0-100 quality score for each channel (higher is better)."""
    config = config or ArtifactConfig()
    array = _as_2d(epoch)
    raw = _as_2d(raw_epoch) if raw_epoch is not None else array
    scores: Dict[str, float] = {}
    for index, name in enumerate(channel_names):
        raw_metrics = _channel_metrics(raw[index], config)
        amp_metrics = _channel_metrics(array[index], config)
        scores[name] = _score_channel(raw_metrics, amp_metrics, config)
    return scores


def epoch_quality(
    epoch: np.ndarray,
    channel_names: Sequence[str] = CHANNELS,
    config: ArtifactConfig | None = None,
    raw_epoch: np.ndarray | None = None,
    usable_min_channels: int | None = None,
) -> Dict[str, object]:
    """Combine channel checks into an epoch-level quality record.

    ``epoch`` is the filtered epoch used for the amplitude check. Pass the
    unfiltered epoch as ``raw_epoch`` so rail/saturation, NaN and flatline checks
    run on the original signal. When ``raw_epoch`` is omitted, ``epoch`` is used
    for every check (backwards-compatible behavior).

    Returns a dictionary suitable for a feature table or quality log. A channel
    is not interpolated here; the caller decides whether to reject the epoch or
    continue with the remaining channels.
    """
    config = config or ArtifactConfig()
    array = _as_2d(epoch)
    raw = _as_2d(raw_epoch) if raw_epoch is not None else array
    bad_reasons: Dict[str, List[str]] = {}
    scores: Dict[str, float] = {}
    for index, name in enumerate(channel_names):
        raw_metrics = _channel_metrics(raw[index], config)
        amp_metrics = _channel_metrics(array[index], config)
        reasons = _channel_reasons(raw_metrics, amp_metrics, config)
        if reasons:
            bad_reasons[name] = reasons
        scores[name] = _score_channel(raw_metrics, amp_metrics, config)
    bad = list(bad_reasons)
    good_count = len(channel_names) - len(bad)
    mean_score = float(np.mean(list(scores.values()))) if scores else 0.0
    try:
        required_valid = int(usable_min_channels) if usable_min_channels is not None else len(channel_names)
    except (TypeError, ValueError):
        required_valid = len(channel_names)
    required_valid = max(1, min(len(channel_names), required_valid))
    return {
        "bad_channels": bad,
        "bad_channel_count": len(bad),
        "artifact_flag": int(len(bad) > 0),
        "valid_channel_count": good_count,
        "quality_score": mean_score,
        "channel_quality": scores,
        "channel_reasons": bad_reasons,
        "bad_reasons": [
            f"{name}:{'+'.join(reasons)}" for name, reasons in bad_reasons.items()
        ],
        "usable": bool(good_count >= required_valid),
    }
