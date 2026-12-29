"""Device-specific live signal-collection profiles.

Muse 2 / original Muse S (muselsl) keeps the strict all-4-channel preflight
gate. Muse S Athena (OpenMuse) uses the legacy, less strict collection profile:

- no 5 s all-4-channel preflight block before the protocol starts;
- an epoch is considered usable when at least 3 of 4 channels are clean;
- Review readiness uses the legacy quality >= 70% rule instead of requiring
  every channel to be clean in every epoch.

The two-channel MFCC/qEEG/wavelet study pipelines are unaffected.
"""

from __future__ import annotations

import os
from typing import Any, Dict, Optional

STRICT_PROFILE = "strict"
ATHENA_LEGACY_PROFILE = "athena_legacy"
VALID_PROFILES = (STRICT_PROFILE, ATHENA_LEGACY_PROFILE)
PROFILE_ENV = "NEURODRIVE_SIGNAL_PROFILE"


def normalize_profile(value: Any) -> str:
    text = str(value or "").strip().lower()
    if text in ("athena", "athena_legacy", "muse_s_athena", "relaxed", "legacy"):
        return ATHENA_LEGACY_PROFILE
    return STRICT_PROFILE


def profile_from_env(default: str = STRICT_PROFILE) -> str:
    raw = os.environ.get(PROFILE_ENV)
    if raw is None or not raw.strip():
        return normalize_profile(default)
    return normalize_profile(raw)


def is_athena_stream_name(name: Any) -> bool:
    """OpenMuse exposes Athena streams as ``Muse-EEG (<MAC>)``."""
    text = str(name or "").strip().lower()
    return text.startswith("muse-eeg")


def signal_profile_from_meta(meta: Optional[Dict[str, Any]]) -> str:
    """Resolve the profile saved with a session, inferring legacy sessions."""
    data = meta if isinstance(meta, dict) else {}
    explicit = data.get("signal_profile")
    if str(explicit or "").strip():
        return normalize_profile(explicit)
    session = data.get("session") if isinstance(data.get("session"), dict) else {}
    nested = session.get("signal_profile") if isinstance(session, dict) else None
    if str(nested or "").strip():
        return normalize_profile(nested)
    stream = data.get("stream") if isinstance(data.get("stream"), dict) else {}
    if is_athena_stream_name(stream.get("name")):
        return ATHENA_LEGACY_PROFILE
    return STRICT_PROFILE


def allows_three_of_four(profile: Any) -> bool:
    return normalize_profile(profile) == ATHENA_LEGACY_PROFILE
