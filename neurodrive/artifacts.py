"""Artifact and signal-quality checks for four-channel Muse EEG.

These checks are deliberately simple and auditable. They are not a substitute for
visual review or a full artifact-subspace reconstruction pipeline, but they catch
the failure modes that dominate the existing NeuroDrive data: flat channels,
saturation/rail samples, dropouts, and gross amplitude excursions.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, Sequence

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


def detect_bad_channels(
    epoch: np.ndarray,
    channel_names: Sequence[str] = CHANNELS,
    config: ArtifactConfig | None = None,
) -> List[str]:
    """Return channel names that fail the pre-specified quality checks."""
    config = config or ArtifactConfig()
    array = _as_2d(epoch)
    bad: List[str] = []
    for index, name in enumerate(channel_names):
        metrics = _channel_metrics(array[index], config)
        if (
            metrics["peak_to_peak"] > config.amplitude_uv_peak_to_peak
            or metrics["std"] < config.flat_std_uv
            or metrics["rail_fraction"] > config.max_rail_fraction
            or metrics["nan_fraction"] > config.max_nan_fraction
        ):
            bad.append(name)
    return bad


def channel_quality_scores(
    epoch: np.ndarray,
    channel_names: Sequence[str] = CHANNELS,
    config: ArtifactConfig | None = None,
) -> Dict[str, float]:
    """Return a 0-100 quality score for each channel (higher is better)."""
    config = config or ArtifactConfig()
    array = _as_2d(epoch)
    scores: Dict[str, float] = {}
    for index, name in enumerate(channel_names):
        metrics = _channel_metrics(array[index], config)
        score = 100.0
        if metrics["nan_fraction"] > 0:
            score -= 100.0 * metrics["nan_fraction"]
        if metrics["rail_fraction"] > 0:
            score -= 100.0 * min(1.0, metrics["rail_fraction"] / max(config.max_rail_fraction, 1e-9))
        if metrics["std"] < config.flat_std_uv:
            score -= 50.0
        if metrics["peak_to_peak"] > config.amplitude_uv_peak_to_peak:
            score -= 50.0
        scores[name] = float(max(0.0, min(100.0, score)))
    return scores


def epoch_quality(
    epoch: np.ndarray,
    channel_names: Sequence[str] = CHANNELS,
    config: ArtifactConfig | None = None,
) -> Dict[str, object]:
    """Combine channel checks into an epoch-level quality record.

    Returns a dictionary suitable for a feature table or quality log. A channel
    is not interpolated here; the caller decides whether to reject the epoch or
    continue with the remaining channels.
    """
    config = config or ArtifactConfig()
    array = _as_2d(epoch)
    bad = detect_bad_channels(array, channel_names, config)
    scores = channel_quality_scores(array, channel_names, config)
    good_count = len(channel_names) - len(bad)
    mean_score = float(np.mean(list(scores.values()))) if scores else 0.0
    return {
        "bad_channels": bad,
        "bad_channel_count": len(bad),
        "artifact_flag": int(len(bad) > 0),
        "valid_channel_count": good_count,
        "quality_score": mean_score,
        "channel_quality": scores,
        "usable": bool(good_count >= max(1, len(channel_names) - 1)),
    }
