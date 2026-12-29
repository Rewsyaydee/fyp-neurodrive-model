#!/usr/bin/env python3
"""Start OpenMuse (Muse S Athena) and the complete NeuroDrive session.

The shared session runner owns the dashboard, the HUD overlay, the game event
bridge and the OpenMuse watchdog. When the dashboard exits, all of them stop;
the game keeps running.
"""

from __future__ import annotations

import os
import shutil
import sys
import sysconfig
from pathlib import Path

HEADSET_ADDRESS = os.environ.get("NEURODRIVE_ATHENA_ADDRESS", "00:55:DA:BB:C4:8E").strip()

VALID_SENSORS = ("EEG", "ACCGYRO", "OPTICS", "BATTERY")


def parse_sensors(raw: str) -> list[str]:
    """Parse NEURODRIVE_ATHENA_SENSORS (default: EEG only)."""
    tokens = [token.strip().upper() for token in raw.replace(",", " ").split() if token.strip()]
    selected = [token for token in tokens if token in VALID_SENSORS]
    return selected or ["EEG"]


def env_flag(name: str, default: bool) -> bool:
    raw = os.environ.get(name)
    if raw is None:
        return default
    return raw.strip().lower() not in {"0", "false", "no", "off"}


def env_float(name: str, default: float) -> float:
    raw = os.environ.get(name)
    if raw is None or not raw.strip():
        return default
    try:
        return float(raw)
    except ValueError:
        return default


SENSORS = parse_sensors(os.environ.get("NEURODRIVE_ATHENA_SENSORS", "EEG"))
OPENMUSE_ARGS = [
    "stream",
    "--address",
    HEADSET_ADDRESS,
    "--sensors",
    *SENSORS,
]

try:
    from .session_runner import StreamManager, run
except ImportError:  # executed as `python tools/start_stream.py`
    from session_runner import StreamManager, run


def find_openmuse() -> str | None:
    """Locate the OpenMuse executable, including virtual environments."""
    override = os.environ.get("NEURODRIVE_OPENMUSE", "").strip()
    if override and Path(override).is_file():
        return override

    executable_name = "OpenMuse.exe" if os.name == "nt" else "OpenMuse"
    local = Path(sys.executable).parent / executable_name
    if local.is_file():
        return str(local)

    executable = shutil.which("OpenMuse")
    if executable:
        return executable

    candidates = []
    try:
        candidates.append(Path(sysconfig.get_path("scripts")) / executable_name)
    except Exception:
        pass
    try:
        candidates.append(Path(sysconfig.get_path("scripts", scheme="nt_user")) / executable_name)
    except Exception:
        pass
    candidates.append(Path(sys.executable).parent / executable_name)
    candidates.append(Path(sys.executable).parent / "Scripts" / executable_name)

    seen = set()
    for candidate in candidates:
        key = str(candidate).lower()
        if key in seen:
            continue
        seen.add(key)
        if candidate.is_file():
            return str(candidate)
    return None


def main() -> int:
    openmuse_cmd = find_openmuse()
    if openmuse_cmd is None:
        print("OpenMuse is not installed.")
        print("Install it with:")
        print(f"  {sys.executable} -m pip install https://github.com/DominiqueMakowski/OpenMuse/zipball/main")
        return 1

    # Muse S Athena (OpenMuse) uses the legacy, less strict collection profile:
    # no 5 s all-4 preflight block and 3-of-4-channel epoch usability.
    os.environ.setdefault("NEURODRIVE_SIGNAL_PROFILE", "athena_legacy")

    scan_enabled = env_flag("NEURODRIVE_ATHENA_SCAN", True)
    auto_address = env_flag("NEURODRIVE_ATHENA_AUTO_ADDRESS", True)
    manager = StreamManager(
        [openmuse_cmd, *OPENMUSE_ARGS],
        "OpenMuse",
        address=HEADSET_ADDRESS,
        scan_enabled=scan_enabled,
        auto_address=auto_address,
        scan_timeout_s=env_float("NEURODRIVE_ATHENA_SCAN_TIMEOUT", 5.0),
        scan_retry_s=env_float("NEURODRIVE_ATHENA_SCAN_RETRY", 3.0),
        connect_timeout_s=env_float("NEURODRIVE_ATHENA_CONNECT_TIMEOUT", 30.0),
        stale_timeout_s=env_float("NEURODRIVE_ATHENA_STALE_TIMEOUT", 8.0),
    )

    print("=" * 64)
    print("NeuroDrive - Muse S Athena launcher")
    print("=" * 64)
    print(f"OpenMuse: {openmuse_cmd}")
    print(f"Headset : {HEADSET_ADDRESS or '(auto-discover)'}")
    print(f"Sensors : {', '.join(SENSORS)}")
    print(f"Signal profile: {os.environ.get('NEURODRIVE_SIGNAL_PROFILE', 'athena_legacy')} "
          "(no all-4 preflight block; 3-of-4 usable)")
    if scan_enabled:
        mode = "auto-pick first found" if auto_address else "configured address only"
        print(f"Bluetooth scan: enabled ({mode})")
    else:
        print("Bluetooth scan: disabled")
    print("OpenMuse restarts automatically if the Bluetooth stream stalls or drops.")
    print()

    return run(
        stream_cmd=[openmuse_cmd, *OPENMUSE_ARGS],
        stream_label="OpenMuse",
        stream_manager=manager,
    )


if __name__ == "__main__":
    raise SystemExit(main())
