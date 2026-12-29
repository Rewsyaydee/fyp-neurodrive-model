"""Local Muse headset selection and Bluetooth discovery helpers.

The legacy muselsl path (Muse 2 and original Muse S, including ``MuseS-xxxx``
headbands) needs the headset's BLE address.  Hard-coding one address breaks as
soon as a different headband is used, so the device is stored in a local,
git-ignored file (``data/metadata/muse_device.json``) with optional environment
overrides.

Precedence for the muselsl path:
    environment variables > local device file > automatic Bluetooth discovery
"""

from __future__ import annotations

import asyncio
import json
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Mapping, Optional

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DEVICE_PATH = ROOT / "data" / "metadata" / "muse_device.json"
VALID_MODELS = ("auto", "athena", "legacy")
DEFAULT_MODEL = "auto"


@dataclass(frozen=True)
class MuseDevice:
    """Selected headset for the muselsl streaming backend."""

    name: str = ""
    address: str = ""
    model: str = DEFAULT_MODEL


def _clean_model(value: Any) -> str:
    model = str(value or "").strip().lower()
    return model if model in VALID_MODELS else DEFAULT_MODEL


def resolve_config_path(path: Optional[Path] = None) -> Path:
    if path is not None:
        return Path(path)
    override = os.environ.get("NEURODRIVE_MUSE_CONFIG", "").strip()
    return Path(override) if override else DEFAULT_DEVICE_PATH


def load_muse_device(path: Optional[Path] = None) -> MuseDevice:
    """Load the saved local headset, returning empty defaults if unavailable."""
    config_path = resolve_config_path(path)
    try:
        data = json.loads(config_path.read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError):
        return MuseDevice()
    if not isinstance(data, dict):
        return MuseDevice()
    return MuseDevice(
        name=str(data.get("name") or "").strip(),
        address=str(data.get("address") or "").strip(),
        model=_clean_model(data.get("model") or data.get("protocol")),
    )


def resolve_muselsl_device(
    path: Optional[Path] = None,
    env: Optional[Mapping[str, str]] = None,
) -> MuseDevice:
    """Resolve the muselsl target using env overrides, then the local file."""
    environment = os.environ if env is None else env
    saved = load_muse_device(path)

    def pick(key: str, fallback: str) -> str:
        if key in environment:
            return str(environment[key]).strip()
        return fallback

    return MuseDevice(
        name=pick("NEURODRIVE_MUSE_NAME", saved.name),
        address=pick("NEURODRIVE_MUSE_ADDRESS", saved.address),
        model=_clean_model(pick("NEURODRIVE_MUSELSL_MODEL", saved.model)),
    )


def save_muse_device(device: MuseDevice, path: Optional[Path] = None) -> Path:
    """Atomically save the selected headset to the local (ignored) config."""
    config_path = resolve_config_path(path)
    config_path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "name": device.name.strip(),
        "address": device.address.strip(),
        "model": _clean_model(device.model),
    }
    temporary = config_path.with_name(config_path.name + ".tmp")
    temporary.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    os.replace(temporary, config_path)
    return config_path


def scan_muse_devices(timeout: float = 5.0) -> list[dict[str, str]]:
    """Discover advertising Muse headsets over BLE.

    Uses OpenMuse's helper when available, with a direct Bleak fallback so the
    legacy muselsl path works even without OpenMuse installed.
    """
    errors: list[str] = []
    try:
        from OpenMuse.muse import find_muse

        found = find_muse(timeout=timeout, verbose=False) or []
        return [
            {
                "name": str(entry.get("name") or "Muse"),
                "address": str(entry.get("address") or ""),
            }
            for entry in found
            if isinstance(entry, dict) and entry.get("address")
        ]
    except Exception as exc:  # pragma: no cover - depends on local BLE stack
        errors.append(f"OpenMuse scan: {exc}")

    try:
        from bleak import BleakScanner
    except Exception as exc:  # pragma: no cover - depends on installed packages
        errors.append(f"Bleak import: {exc}")
        raise RuntimeError("; ".join(errors)) from exc

    try:
        devices = asyncio.run(BleakScanner.discover(timeout=timeout))
    except Exception as exc:  # pragma: no cover - depends on local BLE stack
        errors.append(f"Bleak scan: {exc}")
        raise RuntimeError("; ".join(errors)) from exc

    return [
        {"name": str(device.name), "address": str(device.address)}
        for device in devices
        if getattr(device, "name", None)
        and "muse" in str(device.name).lower()
        and getattr(device, "address", None)
    ]
