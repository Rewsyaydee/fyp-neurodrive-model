#!/usr/bin/env python3
"""
NeuroDrive Launcher
Choose between connected mode or simulation mode.
"""

import importlib.util
import os
import shutil
import subprocess
import sys
import sysconfig
from datetime import datetime
from pathlib import Path


ROOT = Path(__file__).resolve().parent


def find_openmuse():
    """Locate the OpenMuse executable, including virtual environments.

    ``shutil.which`` only searches PATH. Check the active/venv scripts
    directory and the per-user pip install directory as fallbacks.
    """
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
        candidates.append(
            Path(sysconfig.get_path("scripts", scheme="nt_user")) / executable_name
        )
    except Exception:
        pass

    # Virtual environments put scripts next to python.exe.
    candidates.append(Path(sys.executable).parent / executable_name)
    # Global Python installs put scripts in a sibling Scripts folder.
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


def print_header():
    print("=" * 60)
    print("NEURODRIVE - EEG Anxiety Monitoring System")
    print("=" * 60)
    print()


def print_menu():
    print("Choose how to run NeuroDrive:")
    print()
    print("1) Connect Muse 2 / legacy Muse (muselsl)")
    print("   - Recommended for Muse-2474")
    print("   - Starts the dashboard and the City Car Driving 2.0 HUD")
    print()
    print("2) Connect Muse S Athena (OpenMuse)")
    print("   - Athena only; use option 1 for Muse 2")
    print("   - Starts the dashboard and the City Car Driving 2.0 HUD")
    print()
    print("3) Run without headband (Demo mode)")
    print("   - Uses simulated EEG for dashboard testing; no game HUD")
    print()
    print("4) Review recorded sessions (no headset needed)")
    print("   - Opens the Session Library: timeline, labels, questionnaires, model results")
    print()
    print("5) Exit")
    print()


def prompt_session_id() -> str:
    default = f"SESSION_{datetime.now():%Y%m%d_%H%M%S}"
    print("Session ID for this recording")
    print("  Use a pseudonymous ID such as P01_S01.")
    print(f"  Press Enter to use: {default}")
    try:
        value = input("Session ID: ").strip()
    except EOFError:
        value = ""
    return value or default


def print_flow() -> None:
    print()
    print("Next:")
    print("  1. Turn on the Muse and press Enter when prompted.")
    print("  2. Wait for 'EEG connected' and 'Recording session' below.")
    print("  3. The dashboard and HUD start automatically.")
    print("  4. Launch City Car Driving 2.0 in Borderless Windowed mode.")
    print("  5. Finish with 'Stop NeuroDrive' in the dashboard.")
    print()


def get_choice():
    while True:
        choice = input("Enter your choice (1-5): ").strip()
        if choice in ["1", "2", "3", "4", "5"]:
            return choice
        print("Invalid choice. Please enter 1, 2, 3, 4, or 5")


def run_with_muselsl():
    print("\n" + "=" * 60)
    print("STARTING WITH MUSELSL (MUSE 2 / LEGACY MUSE)")
    print("=" * 60)
    print()

    has_muselsl = importlib.util.find_spec("muselsl") is not None or shutil.which("muselsl") is not None
    if not has_muselsl:
        print("muselsl is not installed or is not on PATH.")
        print("Install it with:")
        print("  python -m pip install muselsl")
        print("Or with pipx: pipx install muselsl")
        print()
        return 1

    address_override = os.environ.get("NEURODRIVE_MUSE_ADDRESS")
    target_address = ("00:55:DA:B8:24:74" if address_override is None else address_override).strip()
    target_name = os.environ.get("NEURODRIVE_MUSE_NAME", "Muse-2474").strip() or "(first Muse found)"
    model = os.environ.get("NEURODRIVE_MUSELSL_MODEL", "legacy").strip() or "legacy"
    target = f"address {target_address} ({target_name})" if target_address else f"name {target_name}"

    print(f"Target: {target} (model: {model})")
    print("Make sure your headband is:")
    print("  - Turned on")
    print("  - Not paired in Windows Bluetooth settings")
    print("  - Not connected to OpenMuse or another app")
    print("The dashboard, HUD, and G29 bridge start after the Muse stream is detected.")
    print()
    input("Press Enter to continue...")
    print()

    return subprocess.call([sys.executable, str(ROOT / "tools" / "start_muselsl.py")], cwd=ROOT)


def run_with_openmuse():
    print("\n" + "=" * 60)
    print("STARTING WITH OPENMUSE (MUSE S ATHENA)")
    print("=" * 60)
    print()

    openmuse_cmd = find_openmuse()
    if openmuse_cmd is None:
        print("OpenMuse is not installed.")
        print("Install it with:")
        print("  python -m pip install https://github.com/DominiqueMakowski/OpenMuse/zipball/main")
        print()
        return 1

    print(f"Using OpenMuse: {openmuse_cmd}")
    print("OpenMuse only supports Muse S Athena. For Muse 2, use option 1 (muselsl).")
    print("This starts the dashboard, HUD, and G29 bridge, then keeps OpenMuse running in the background.")
    print("Do not start OpenMuse separately; the launcher starts it for you.")
    print("Make sure your headband is:")
    print("  - Turned on")
    print("  - Not paired in Windows Bluetooth settings")
    print("  - Close enough to this laptop")
    print()
    input("Press Enter to continue...")
    print()

    start_stream = ROOT / "tools" / "start_stream.py"
    return subprocess.call([sys.executable, str(start_stream)], cwd=ROOT)


def run_simulation():
    print("\n" + "=" * 60)
    print("STARTING IN SIMULATION MODE")
    print("=" * 60)
    print()
    print("Running without headband - using simulated data.")
    print("Dashboard will start immediately at http://localhost:5001")
    print("Your browser should open automatically.")
    print()
    input("Press Enter to continue...")
    print()

    return subprocess.call([sys.executable, str(ROOT / "withouttheadband.py")], cwd=ROOT)


def run_review():
    print("\n" + "=" * 60)
    print("REVIEW RECORDED SESSIONS")
    print("=" * 60)
    print()
    print("Opening the Session Library (no Muse, OpenMuse, or game needed).")
    print("URL: http://127.0.0.1:8000")
    print("Press Ctrl+C in this window to stop the review dashboard.")
    print()
    return subprocess.call([sys.executable, str(ROOT / "tools" / "review_app.py")], cwd=ROOT)


def main():
    if "--review" in sys.argv[1:]:
        return run_review()

    print_header()
    print_menu()

    choice = get_choice()

    if choice in ("1", "2"):
        os.environ["NEURODRIVE_SESSION_ID"] = prompt_session_id()
        print_flow()

    if choice == "1":
        return run_with_muselsl()
    if choice == "2":
        return run_with_openmuse()
    if choice == "3":
        return run_simulation()
    if choice == "4":
        return run_review()

    print("\nGoodbye!")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except KeyboardInterrupt:
        print("\n\nExiting...")
        raise SystemExit(0)
