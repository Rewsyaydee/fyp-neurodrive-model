#!/usr/bin/env python3
"""Start muselsl (Muse 2 / legacy Muse) and the complete NeuroDrive session.

The shared session runner owns the dashboard, the HUD overlay, the game event
bridge and the muselsl watchdog. When the dashboard exits, all of them stop;
the game keeps running.
"""

from __future__ import annotations

import importlib.util
import os
import shutil
import sys

try:
    from .session_runner import run
except ImportError:  # executed as `python tools/start_muselsl.py`
    from session_runner import run


DEFAULT_MUSE_NAME = "Muse-2474"
DEFAULT_MUSE_ADDRESS = "00:55:DA:B8:24:74"
MUSE_NAME = os.environ.get("NEURODRIVE_MUSE_NAME", DEFAULT_MUSE_NAME).strip()
address_override = os.environ.get("NEURODRIVE_MUSE_ADDRESS")
MUSE_ADDRESS = (DEFAULT_MUSE_ADDRESS if address_override is None else address_override).strip()
MUSELSL_MODEL = os.environ.get("NEURODRIVE_MUSELSL_MODEL", "legacy").strip() or "legacy"


def build_muselsl_command() -> list[str] | None:
    if importlib.util.find_spec("muselsl") is not None:
        command = [sys.executable, "-m", "muselsl", "stream"]
    else:
        executable = shutil.which("muselsl")
        if executable is None:
            return None
        command = [executable, "stream"]

    if MUSE_ADDRESS:
        command.extend(["--address", MUSE_ADDRESS])
    elif MUSE_NAME:
        command.extend(["--name", MUSE_NAME])

    command.extend(["--model", MUSELSL_MODEL, "--lsltime"])
    return command


def main() -> int:
    command = build_muselsl_command()
    if command is None:
        print("muselsl is not installed or is not importable.")
        print("Install it with:")
        print(f"  {sys.executable} -m pip install muselsl")
        print("Or with pipx: pipx install muselsl")
        return 1

    if MUSE_ADDRESS:
        target = f"address {MUSE_ADDRESS}" + (f" ({MUSE_NAME})" if MUSE_NAME else "")
    else:
        target = f"name {MUSE_NAME or '(first Muse found)'}"

    print("=" * 64)
    print("NeuroDrive - Muse 2 / legacy Muse launcher")
    print("=" * 64)
    print(f"muselsl target: {target} (model {MUSELSL_MODEL})")
    print("muselsl restarts automatically if the stream stops.")
    print()

    return run(stream_cmd=command, stream_label="muselsl")


if __name__ == "__main__":
    raise SystemExit(main())
