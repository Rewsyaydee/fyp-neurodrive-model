#!/usr/bin/env python3
"""Manual LSL event marker sender for NeuroDrive sessions.

Creates an LSL marker stream and writes every marker to a CSV log. Use this
when the simulator cannot emit events, or as a backup for the simulator adapter.

Windows usage (from the project root):
    python tools/lsl_marker.py --session-id P01_S01
    python tools/lsl_marker.py --session-id P01_S01 --test

Keys:
    1  SESSION_START          2  BASELINE_START
    3  BASELINE_EO_START      4  BASELINE_EO_END
    5  BASELINE_EC_START      6  BASELINE_EC_END
    7  BASELINE_END           8  PRACTICE_START
    9  PRACTICE_END           C  CALM_START
    V  CALM_END               S  STRESS_START
    W  STRESS_WARMUP_END      E  STRESS_END
    Q  SESSION_END            P  PAUSE
    X  STOP_RULE              Y  SYNC

The keys are suggestions. If they conflict with the simulator, edit the
KEYMAP below or use the simulator's own marker outlet.
"""

from __future__ import annotations

import argparse
import csv
import sys
import time
from datetime import datetime
from pathlib import Path

KEYMAP = {
    "1": "SESSION_START",
    "2": "BASELINE_START",
    "3": "BASELINE_EO_START",
    "4": "BASELINE_EO_END",
    "5": "BASELINE_EC_START",
    "6": "BASELINE_EC_END",
    "7": "BASELINE_END",
    "8": "PRACTICE_START",
    "9": "PRACTICE_END",
    "c": "CALM_START",
    "v": "CALM_END",
    "s": "STRESS_START",
    "w": "STRESS_WARMUP_END",
    "e": "STRESS_END",
    "q": "SESSION_END",
    "p": "PAUSE",
    "x": "STOP_RULE",
    "y": "SYNC",
}


def _read_key() -> str:
    """Read one key on Windows; fall back to a line on other platforms."""
    if sys.platform.startswith("win"):
        import msvcrt  # type: ignore

        while True:
            if msvcrt.kbhit():
                key = msvcrt.getwch()
                if key in ("\x00", "\xe0"):
                    # Arrow/function key: consume the second byte and ignore.
                    msvcrt.getwch()
                    continue
                return key.lower()
            time.sleep(0.02)
    return input("marker key> ").strip().lower()[:1]


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--session-id", required=True, help="e.g. P01_S01")
    parser.add_argument(
        "--output",
        type=Path,
        default=None,
        help="CSV path (default: data/raw/<session>_events.csv)",
    )
    parser.add_argument("--test", action="store_true", help="Send a test marker and exit")
    args = parser.parse_args()

    try:
        import pylsl
    except Exception as exc:
        print("ERROR: pylsl is not installed or could not be imported.")
        print(f"  {exc}")
        print("Install it with: python -m pip install pylsl")
        return 1

    info = pylsl.StreamInfo(
        "NeuroDrive_Markers",
        "Markers",
        1,
        0,
        pylsl.cf_string,
        "NeuroDrive manual event markers",
    )
    outlet = pylsl.StreamOutlet(info)

    output = args.output or Path("data") / "raw" / f"{args.session_id}_events.csv"
    output.parent.mkdir(parents=True, exist_ok=True)
    csv_file = output.open("w", newline="", encoding="utf-8")
    writer = csv.writer(csv_file)
    writer.writerow(["event_index", "marker", "lsl_time_s", "host_time_iso", "source"])
    csv_file.flush()

    print("=" * 64)
    print("NeuroDrive manual LSL marker sender")
    print("=" * 64)
    print(f"Session: {args.session_id}")
    print(f"Stream:  NeuroDrive_Markers (Markers, 1 channel, irregular)")
    print(f"Log:     {output}")
    print("NOTE: do not run this while the live dashboard is recording; the")
    print("      dashboard already creates the NeuroDrive_Markers stream.")
    print()
    for key, marker in KEYMAP.items():
        print(f"  {key.upper()}  {marker}")
    print()
    print("Press Ctrl+C to stop. Markers are flushed to disk after every key.")
    print()

    def send(marker: str) -> None:
        lsl_time = pylsl.local_clock()
        outlet.push_sample([marker])
        writer.writerow([event_index[0], marker, f"{lsl_time:.6f}",
                         datetime.now().isoformat(timespec="milliseconds"), "MANUAL"])
        csv_file.flush()
        event_index[0] += 1
        print(f"  [{event_index[0] - 1:04d}] {marker}  LSL={lsl_time:.3f}")

    event_index = [0]
    try:
        if args.test:
            send("TEST_MARKER")
            print("Test marker sent. Start the recorder and confirm it appears.")
            return 0
        while True:
            key = _read_key()
            if key in ("\x03",):
                break
            marker = KEYMAP.get(key)
            if marker:
                send(marker)
    except KeyboardInterrupt:
        pass
    finally:
        print("\nClosing marker stream...")
        csv_file.close()
        try:
            outlet.close()
        except Exception:
            pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
