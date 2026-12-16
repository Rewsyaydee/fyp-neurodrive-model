"""Per-channel EEG feature extraction for NeuroDrive.

The design follows the FYP2 protocol:

- four channels: AF7, AF8, TP9, TP10;
- 1-45 Hz band-pass and 50 Hz notch;
- relative band power, theta/beta, alpha/theta, frontal alpha asymmetry,
  RASM/DASM, and quality metrics;
- no channel averaging before spectral estimation.

All functions accept data shaped ``(channels, samples)``. The offline path uses
zero-phase filtering; the live path can use the same functions on a buffered
window. The module has no Flask or hardware dependency.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Dict, Iterable, List, Mapping, Sequence, Tuple

import numpy as np
from scipy.signal import butter, iirnotch, sosfilt, sosfiltfilt, welch

CHANNELS: Tuple[str, ...] = ("AF7", "AF8", "TP9", "TP10")
BANDS: Mapping[str, Tuple[float, float]] = {
    "delta": (1.0, 4.0),
    "theta": (4.0, 8.0),
    "alpha": (8.0, 13.0),
    "beta": (13.0, 30.0),
    "gamma": (30.0, 45.0),
}
ASYMMETRY_PAIRS: Tuple[Tuple[str, str, str], ...] = (
    ("frontal", "AF7", "AF8"),
    ("temporal", "TP9", "TP10"),
)


def primary_feature_names(channels: Sequence[str] = CHANNELS) -> List[str]:
    """Return the 29 pre-specified primary model features.

    20 relative band powers (4 channels x 5 bands), 8 ratio features
    (4 channels x {theta/beta, alpha/theta}), and 1 frontal alpha asymmetry.
    Absolute powers and RASM/DASM are retained for descriptive/sensitivity
    analyses but are not primary model inputs.
    """
    names: List[str] = []
    for channel in channels:
        key = channel.lower()
        for band in BANDS:
            names.append(f"{key}_{band}_rel")
    for channel in channels:
        key = channel.lower()
        names.extend([f"{key}_tbr", f"{key}_alpha_theta"])
    if "AF7" in channels and "AF8" in channels:
        names.append("faa")
    return names


@dataclass(frozen=True)
class FeatureConfig:
    high_pass_hz: float = 1.0
    low_pass_hz: float = 45.0
    notch_hz: float = 50.0
    notch_q: float = 30.0
    filter_order: int = 4
    nperseg: int = 512
    noverlap: int = 256
    epsilon: float = 1e-12
    include_rasm_dasm: bool = True


def _as_2d(data: np.ndarray, n_channels: int = 4) -> np.ndarray:
    array = np.asarray(data, dtype=float)
    if array.ndim == 1:
        array = array[np.newaxis, :]
    if array.ndim != 2:
        raise ValueError(f"Expected 1-D or 2-D data, got shape {array.shape}")
    if array.shape[0] != n_channels and array.shape[1] == n_channels:
        array = array.T
    if array.shape[0] != n_channels:
        raise ValueError(f"Expected {n_channels} channels, got shape {array.shape}")
    return array


def apply_filters(
    data: np.ndarray,
    sample_rate: float,
    config: FeatureConfig | None = None,
    zero_phase: bool = True,
) -> np.ndarray:
    """Band-pass and notch filter each channel independently.

    ``zero_phase=True`` uses ``sosfiltfilt`` (offline analysis). For short
    buffers or live causal use, pass ``zero_phase=False`` and keep filter state
    in the caller if sample-by-sample continuity is required.
    """
    config = config or FeatureConfig()
    array = _as_2d(data)
    nyquist = sample_rate / 2.0
    high = min(config.low_pass_hz, nyquist * 0.95)
    low = max(0.1, min(config.high_pass_hz, high * 0.5))
    if high <= low:
        raise ValueError(f"Invalid band: low={low}, high={high}, fs={sample_rate}")
    sos = butter(
        config.filter_order,
        [low / nyquist, high / nyquist],
        btype="bandpass",
        output="sos",
    )
    if zero_phase and array.shape[1] > 3 * (2 * len(sos) + 1):
        filtered = sosfiltfilt(sos, array, axis=-1)
    else:
        filtered = sosfilt(sos, array, axis=-1)

    notch = min(config.notch_hz, nyquist * 0.95)
    if notch > low:
        b, a = iirnotch(notch / nyquist, config.notch_q)
        if zero_phase and array.shape[1] > 3 * max(len(a), len(b)):
            from scipy.signal import filtfilt

            filtered = filtfilt(b, a, filtered, axis=-1)
        else:
            from scipy.signal import lfilter

            filtered = lfilter(b, a, filtered, axis=-1)
    return filtered


def compute_psd(
    epoch: np.ndarray,
    sample_rate: float,
    config: FeatureConfig | None = None,
) -> Tuple[np.ndarray, np.ndarray]:
    """Welch PSD for each channel. Returns ``(freqs, psd)``."""
    config = config or FeatureConfig()
    array = _as_2d(epoch)
    nperseg = int(min(config.nperseg, array.shape[1]))
    if nperseg < 16:
        raise ValueError("Epoch too short for PSD; need at least 16 samples")
    noverlap = int(min(config.noverlap, nperseg - 1))
    freqs, psd = welch(
        array,
        fs=sample_rate,
        window="hann",
        nperseg=nperseg,
        noverlap=noverlap,
        detrend="constant",
        scaling="density",
        axis=-1,
    )
    return freqs, psd


def _trapezoid(y: np.ndarray, x: np.ndarray) -> float:
    try:
        return float(np.trapezoid(y, x))
    except AttributeError:  # NumPy < 2
        return float(np.trapz(y, x))


def band_power(freqs: np.ndarray, psd: np.ndarray, low: float, high: float) -> np.ndarray:
    """Integrate PSD over a band for every channel."""
    mask = (freqs >= low) & (freqs < high)
    if not np.any(mask):
        return np.zeros(psd.shape[0], dtype=float)
    return np.asarray([_trapezoid(row[mask], freqs[mask]) for row in psd], dtype=float)


def _safe_log(value: float, epsilon: float) -> float:
    return float(math.log(max(float(value), epsilon)))


def extract_epoch_features(
    epoch: np.ndarray,
    sample_rate: float,
    channel_names: Sequence[str] = CHANNELS,
    config: FeatureConfig | None = None,
    filtered: bool = False,
) -> Dict[str, float]:
    """Extract the NeuroDrive feature dictionary for one epoch.

    Parameters
    ----------
    epoch:
        Shape ``(channels, samples)``. Use ``filtered=True`` only if the caller
        has already applied the same filters.
    sample_rate:
        Sampling rate in Hz.
    channel_names:
        Channel order. Defaults to AF7, AF8, TP9, TP10.
    """
    config = config or FeatureConfig()
    array = _as_2d(epoch)
    if len(channel_names) != array.shape[0]:
        raise ValueError("channel_names length must match channel count")
    if not filtered:
        array = apply_filters(array, sample_rate, config)

    freqs, psd = compute_psd(array, sample_rate, config)
    absolute: Dict[str, np.ndarray] = {}
    for band, (low, high) in BANDS.items():
        absolute[band] = band_power(freqs, psd, low, high)
    total = np.sum([absolute[band] for band in BANDS], axis=0) + config.epsilon

    features: Dict[str, float] = {}
    for index, channel in enumerate(channel_names):
        channel_key = channel.lower()
        for band in BANDS:
            features[f"{channel_key}_{band}_abs"] = float(absolute[band][index])
            features[f"{channel_key}_{band}_rel"] = float(absolute[band][index] / total[index])
        features[f"{channel_key}_tbr"] = float(
            absolute["theta"][index] / (absolute["beta"][index] + config.epsilon)
        )
        features[f"{channel_key}_alpha_theta"] = float(
            absolute["alpha"][index] / (absolute["theta"][index] + config.epsilon)
        )

    index = {channel.upper(): i for i, channel in enumerate(channel_names)}
    af7 = index.get("AF7")
    af8 = index.get("AF8")
    if af7 is not None and af8 is not None:
        features["faa"] = _safe_log(absolute["alpha"][af8], config.epsilon) - _safe_log(
            absolute["alpha"][af7], config.epsilon
        )
        features["frontal_theta"] = float((absolute["theta"][af7] + absolute["theta"][af8]) / 2.0)
        features["frontal_alpha"] = float((absolute["alpha"][af7] + absolute["alpha"][af8]) / 2.0)
        features["frontal_beta"] = float((absolute["beta"][af7] + absolute["beta"][af8]) / 2.0)

    if config.include_rasm_dasm:
        for pair_name, left, right in ASYMMETRY_PAIRS:
            if left not in index or right not in index:
                continue
            left_index, right_index = index[left], index[right]
            for band in BANDS:
                left_power = float(absolute[band][left_index])
                right_power = float(absolute[band][right_index])
                band_total = float(np.sum(absolute[band]) + config.epsilon)
                features[f"rasm_{pair_name}_{band}"] = _safe_log(
                    left_power, config.epsilon
                ) - _safe_log(right_power, config.epsilon)
                features[f"dasm_{pair_name}_{band}"] = float(
                    (left_power - right_power) / band_total
                )
    return features


class FeatureExtractor:
    """Convert epochs to a stable, ordered feature vector."""

    def __init__(self, config: FeatureConfig | None = None, channels: Sequence[str] = CHANNELS):
        self.config = config or FeatureConfig()
        self.channels = tuple(channels)
        self.feature_names = self._build_names()
        self.primary_names = primary_feature_names(self.channels)

    def _build_names(self) -> List[str]:
        names: List[str] = []
        for channel in self.channels:
            key = channel.lower()
            for band in BANDS:
                names.append(f"{key}_{band}_abs")
                names.append(f"{key}_{band}_rel")
            names.extend([f"{key}_tbr", f"{key}_alpha_theta"])
        if "AF7" in self.channels and "AF8" in self.channels:
            names.extend(["faa", "frontal_theta", "frontal_alpha", "frontal_beta"])
        if self.config.include_rasm_dasm:
            for pair_name, left, right in ASYMMETRY_PAIRS:
                if left not in self.channels or right not in self.channels:
                    continue
                for band in BANDS:
                    names.extend([f"rasm_{pair_name}_{band}", f"dasm_{pair_name}_{band}"])
        return names

    def extract(self, epoch: np.ndarray, sample_rate: float, filtered: bool = False) -> Dict[str, float]:
        return extract_epoch_features(
            epoch,
            sample_rate,
            channel_names=self.channels,
            config=self.config,
            filtered=filtered,
        )

    def transform(self, epoch: np.ndarray, sample_rate: float, filtered: bool = False) -> np.ndarray:
        features = self.extract(epoch, sample_rate, filtered=filtered)
        return np.asarray([features[name] for name in self.feature_names], dtype=float)

    def transform_primary(self, epoch: np.ndarray, sample_rate: float, filtered: bool = False) -> np.ndarray:
        features = self.extract(epoch, sample_rate, filtered=filtered)
        return np.asarray([features[name] for name in self.primary_names], dtype=float)
