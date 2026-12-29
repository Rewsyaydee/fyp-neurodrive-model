#!/usr/bin/env python3
"""Start muselsl (Muse 2 / original Muse S) and the complete NeuroDrive session.

The shared session runner owns the dashboard, the HUD overlay, the game event
bridge and the muselsl watchdog. When the dashboard exits, all of them stop;
the game keeps running.

The headset address is resolved from environment overrides, then the local
git-ignored device file, then BLE auto-discovery. Discovered addresses are
remembered locally so later launches reconnect to the same headband.
"""

from __future__ import annotations

import importlib.util
import os
import shutil
import sys
from typing import Optional

try:
    from .muse_device import (
        MuseDevice,
        resolve_muselsl_device,
        save_muse_device,
        scan_muse_devices,
    )
    from .session_runner import StreamManager, run
    from .start_stream import env_flag, env_float
except ImportError:  # executed as `python tools/start_muselsl.py`
    from muse_device import (
        MuseDevice,
        resolve_muselsl_device,
        save_muse_device,
        scan_muse_devices,
    )
    from session_runner import StreamManager, run
    from start_stream import env_flag, env_float


def build_muselsl_command(device: Optional[MuseDevice] = None) -> Optional[list[str]]:
    """Build the muselsl stream command for the selected headset."""
    if importlib.util.find_spec("muselsl") is not None:
        command = [sys.executable, "-m", "muselsl", "stream"]
    else:
        executable = shutil.which("muselsl")
        if executable is None:
            return None
        command = [executable, "stream"]

    target = device or resolve_muselsl_device()
    if target.address:
        command.extend(["--address", target.address])
    elif target.name:
        command.extend(["--name", target.name])

    command.extend(["--model", target.model, "--lsltime"])
    return command


def _describe_target(device: MuseDevice) -> str:
    if device.address:
        suffix = f" ({device.name})" if device.name else ""
        return f"address {device.address}{suffix}"
    if device.name:
        return f"name {device.name}"
    return "auto-detect (first Muse found)"


def main() -> int:
    device = resolve_muselsl_device()
    command = build_muselsl_command(device)
    if command is None:
        print("muselsl is not installed or not importable.")
        print("Install it with:")
        print(f"  {sys.executable} -m pip install muselsl")
        print("Or with pipx: pip install muselsl")
        return 1

    # Muse 2 / original Muse S keeps the strict all-4-channel preflight profile.
    os.environ.setdefault("NEURODRIVE_SIGNAL_PROFILE", "strict")

    scan_enabled = env_flag("NEURODRIVE_MUSE_SCAN", True)
    auto_address = env_flag("NEURODRIVE_MUSE_AUTO_ADDRESS", True)

    remember_callback = None
    if scan_enabled and not device.address and "NEURODRIVE_MUSE_ADDRESS" not in os.environ:

        def remember_callback(address: str, name: str) -> None:
            saved = MuseDevice(name=name, address=address, model=device.model)
            path = save_muse_device(saved)
            label = f"{name} ({address})" if name else address
            print(f"Saved headset {label} to {path}.")

    manager = StreamManager(
        command,
        "muselsl",
        address=device.address,
        scan_enabled=scan_enabled,
        auto_address=auto_address,
        scanner=scan_muse_devices if scan_enabled else None,
        scan_timeout_s=env_float("NEURODRIVE_MUSE_SCAN_TIMEOUT", 5.0),
        scan_retry_s=env_float("NEURODRIVE_MUSE_SCAN_RETRY", 3.0),
        connect_timeout_s=env_float("NEURODRIVE_MUSE_CONNECT_TIMEOUT", 30.0),
        stale_timeout_s=env_float("NEURODRIVE_MUSE_STALE_TIMEOUT", 8.0),
        on_address_selected=remember_callback,
    )

    print("=" * 64)
    print("NeuroDrive - Muse 2 / original Muse S launcher (muselsl)")
    print("=" * 64)
    print(f"muselsl target: {_describe_target(device)} (model {device.model})")
    print(f"Signal profile: {os.environ.get('NEURODRIVE_SIGNAL_PROFILE', 'strict')} "
          "(strict all-4 preflight)")
    if scan_enabled:
        mode = "auto-pick first found" if auto_address else "configured address only"
        print(f"Bluetooth scan: enabled ({mode})")
    else:
        print("Bluetooth scan: disabled")
    print("muselsl restarts automatically if the stream stops.")
    print()

    return run(stream_cmd=command, stream_label="muselsl", stream_manager=manager)


if __name__ == "__main__":
    raise SystemExit(main())
