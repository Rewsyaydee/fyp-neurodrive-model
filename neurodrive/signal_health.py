"""Raw-signal diagnostics for live EEG (mains interference and clipping).

These checks are diagnostic only. They do not change the pre-specified artifact
rejection rules used by the study pipeline; they explain *why* a recording is
failing so the researcher can fix the hardware or environment.

Two Muse raw encodings are recognised:

- Classic Muse 2 / original Muse S via muselsl: 12-bit samples centred on zero,
  clipped at about -1000 / +999.5 uV.
- Muse S Athena via OpenMuse: unipolar 0-1450 uV samples, with rails at 0/1450.

A large 50 Hz mains signal that drives the ADC to its rails cannot be repaired
by a notch filter: clipping creates harmonics that alias back into the EEG
bands. The diagnostics therefore report clipping and line noise explicitly.
"""

from __future__ import annotations

from typing import Dict, Sequence

import numpy as np

from .features import CHANNELS, _as_2d

LINE_NOISE_RATIO_THRESHOLD = 10.0
CLIPPED_CHANNEL_FRACTION = 0.005
LINE_FREQUENCIES_HZ = (50.0, 60.0)


def detect_raw_encoding(raw: np.ndarray) -> str:
    """Return ``"unipolar"`` (OpenMuse) or ``"centered"`` (muselsl)."""
    array = _as_2d(raw)
    finite = array[np.isfinite(array)]
    if finite.size == 0:
        return "centered"
    median = float(np.median(finite))
    low = float(np.percentile(finite, 5.0))
    if median >= 250.0 and low > -100.0:
        return "unipolar"
    return "centered"


def _clip_fractions(raw: np.ndarray, encoding: str) -> Dict[str, float]:
    array = _as_2d(raw)
    fractions: Dict[str, float] = {}
    for index, name in enumerate(CHANNELS):
        channel = array[index]
        finite = channel[np.isfinite(channel)]
        if finite.size == 0:
            fractions[name] = 1.0
            continue
        if encoding == "unipolar":
            clipped = (finite <= 1.0) | (finite >= 1449.0)
        else:
            clipped = (finite <= -995.0) | (finite >= 995.0)
        fractions[name] = float(np.mean(clipped))
    return fractions


def _line_ratio(channel: np.ndarray, sample_rate: float, frequency: float) -> float:
    finite = channel[np.isfinite(channel)]
    if finite.size < 32 or sample_rate <= 0:
        return 0.0
    values = finite - float(np.mean(finite))
    n = values.size
    window = np.hanning(n)
    spectrum = np.abs(np.fft.rfft(values * window))
    freqs = np.fft.rfftfreq(n, d=1.0 / sample_rate)
    # Ignore the DC/very-low-frequency edge and the line band in the baseline.
    baseline = (freqs >= 1.0) & (freqs <= 45.0) & (np.abs(freqs - frequency) > 2.0)
    line = np.abs(freqs - frequency) <= 1.2
    if not np.any(baseline) or not np.any(line):
        return 0.0
    baseline_level = float(np.median(spectrum[baseline]))
    if baseline_level <= 1e-12:
        return 0.0
    return float(np.max(spectrum[line]) / baseline_level)


def analyze_signal_diagnostics(
    raw_epoch: np.ndarray,
    sample_rate: float,
    *,
    line_frequencies_hz: Sequence[float] = LINE_FREQUENCIES_HZ,
) -> Dict[str, object]:
    """Analyse a raw epoch for amplifier clipping and line interference."""
    array = _as_2d(raw_epoch)
    encoding = detect_raw_encoding(array)
    fractions = _clip_fractions(array, encoding)
    clipped_channels = [
        name
        for name, fraction in fractions.items()
        if fraction >= CLIPPED_CHANNEL_FRACTION
    ]
    max_clip = max(fractions.values()) if fractions else 0.0

    ratios_by_frequency: Dict[float, list[float]] = {}
    channel_ratios: Dict[float, Dict[str, float]] = {}
    for frequency in line_frequencies_hz:
        ratios: Dict[str, float] = {}
        for index, name in enumerate(CHANNELS):
            ratios[name] = _line_ratio(array[index], float(sample_rate), float(frequency))
        channel_ratios[float(frequency)] = ratios
        ratios_by_frequency[float(frequency)] = list(ratios.values())

    best_frequency = None
    best_median = 0.0
    for frequency, values in ratios_by_frequency.items():
        median_ratio = float(np.median(values)) if values else 0.0
        if median_ratio > best_median:
            best_frequency = frequency
            best_median = median_ratio

    line_hz = None
    line_ratio = best_median
    line_channels: list[str] = []
    if best_frequency is not None and best_median >= LINE_NOISE_RATIO_THRESHOLD:
        line_hz = best_frequency
        line_channels = [
            name
            for name, ratio in channel_ratios[best_frequency].items()
            if ratio >= LINE_NOISE_RATIO_THRESHOLD
        ]

    if line_hz is not None and clipped_channels:
        issue = "mains_clipping"
    elif clipped_channels:
        issue = "clipping"
    elif line_hz is not None:
        issue = "mains"
    else:
        issue = "ok"

    if issue == "mains_clipping":
        hint = (
            f"{line_hz:g} Hz mains interference is clipping the EEG amplifier. "
            "Unplug the headset and laptop chargers, run the laptop on battery, "
            "move away from power strips, and check behind-ear contact."
        )
    elif issue == "clipping":
        hint = (
            "The EEG amplifier is clipping. Unplug chargers, move away from power "
            "sources, and check headset contact."
        )
    elif issue == "mains":
        hint = (
            f"Strong {line_hz:g} Hz mains interference detected. Move away from "
            "chargers and power strips and check headset contact."
        )
    else:
        hint = ""

    return {
        "encoding": encoding,
        "clip_fractions": {name: round(value, 4) for name, value in fractions.items()},
        "clip_fraction": round(float(max_clip), 4),
        "clipped_channels": clipped_channels,
        "line_noise_hz": line_hz,
        "line_noise_ratio": round(float(line_ratio), 2),
        "line_noise_channels": line_channels,
        "issue": issue,
        "hint": hint,
    }
