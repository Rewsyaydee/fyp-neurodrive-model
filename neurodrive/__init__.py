"""NeuroDrive core signal-processing package.

The package is intentionally independent of Flask and the dashboard so that the
same feature pipeline can be tested offline, used by the recorder, and imported
by the web application.
"""

from .features import (
    BANDS,
    CHANNELS,
    FeatureConfig,
    FeatureExtractor,
    apply_filters,
    band_power,
    compute_psd,
    extract_epoch_features,
    primary_feature_names,
)

__all__ = [
    "BANDS",
    "CHANNELS",
    "FeatureConfig",
    "FeatureExtractor",
    "apply_filters",
    "band_power",
    "compute_psd",
    "extract_epoch_features",
    "primary_feature_names",
]
