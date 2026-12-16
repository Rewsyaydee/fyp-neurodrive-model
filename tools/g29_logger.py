#!/usr/bin/env python3
"""Log Logitech G29 axes to CSV when simulator telemetry is unavailable.

This is the fallback described in the session checklist: it does not provide
vehicle speed or lane position. It logs the driver's control inputs, which are
useful proxies for steering reversals, throttle/brake variability, and workload.

Windows usage:
    python tools/g29_logger.py --list
    python tools/g29_logger.py --session-id P01_S01
    python tools/g29_logger.py --session-id P01_S01 --rate 50 --steering-range 900

Requirements:
    python -m pip install pygame

The exact axis order can vary by driver version. Run --list first, then adjust
--steering-axis, --throttle-axis, --brake-axis, and --clutch-axis if needed.
"""

from __future__ import annotations

import argparse
import csv
import os
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import Any

os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")


def _normalise(value: float, invert: bool) -> float:
    # Most pedal axes rest near -1 and reach +1 when pressed; some drivers
    # reverse this. The percentage is a convenience, not a calibrated value.
    normalised = (value + 1.0) / 2.0
    if invert:
        normalised = 1.0 - normalised
    return max(0.0, min(1.0, normalised)) * 100.0


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--session-id", help="e.g. P01_S01")
    parser.add_argument(
        "--output",
        type=Path,
        default=None,
        help="CSV path (default: data/raw/<session>_telemetry.csv)",
    )
    parser.add_argument("--list", action="store_true", help="List joystick devices and exit")
    parser.add_argument("--device", type=int, default=0, help="Joystick index (default 0)")
    parser.add_argument("--rate", type=float, default=50.0, help="Samples per second")
    parser.add_argument("--seconds", type=float, default=0.0, help="Stop after N seconds; 0 = until Ctrl+C")
    parser.add_argument("--steering-axis", type=int, default=0)
    parser.add_argument("--throttle-axis", type=int, default=None)
    parser.add_argument("--brake-axis", type=int, default=None)
    parser.add_argument("--clutch-axis", type=int, default=3)
    parser.add_argument("--steering-range", type=float, default=900.0, help="Wheel range in degrees")
    parser.add_argument("--invert-throttle", action="store_true", default=None)
    parser.add_argument("--invert-brake", action="store_true", default=None)
    parser.add_argument("--invert-clutch", action="store_true")
    args = parser.parse_args()

    try:
        import pygame
    except Exception as exc:
        print("ERROR: pygame is not installed.")
        print(f"  {exc}")
        print("Install it with: python -m pip install pygame")
        return 1

    pygame.init()
    pygame.joystick.init()

    count = pygame.joystick.get_count()
    if count == 0:
        print("No joystick/wheel detected. Check USB power and Windows game controllers.")
        return 2

    if args.list:
        print(f"Detected {count} joystick device(s):")
        for index in range(count):
            joystick = pygame.joystick.Joystick(index)
            joystick.init()
            print(f"\n[{index}] {joystick.get_name()}")
            print(f"    axes: {joystick.get_numaxes()}, buttons: {joystick.get_numbuttons()}, hats: {joystick.get_numhats()}")
            for axis in range(joystick.get_numaxes()):
                print(f"    axis {axis}: {joystick.get_axis(axis):+.3f}")
        pygame.quit()
        return 0

    if not args.session_id:
        print("ERROR: --session-id is required unless --list is used.")
        pygame.quit()
        return 1

    joystick = pygame.joystick.Joystick(args.device)
    joystick.init()
    print("=" * 64)
    print("NeuroDrive G29 input logger (fallback)")
    print("=" * 64)
    num_axes = joystick.get_numaxes()
    if args.throttle_axis is None:
        args.throttle_axis = 1 if num_axes == 4 else 4
    if args.brake_axis is None:
        args.brake_axis = 2 if num_axes == 4 else 5
    if args.invert_throttle is None:
        args.invert_throttle = num_axes == 4
    if args.invert_brake is None:
        args.invert_brake = num_axes == 4
    print(f"Device:  {joystick.get_name()}")
    print(f"Axes:    {num_axes}  Buttons: {joystick.get_numbuttons()}")
    print("Steering axis {}, throttle {}, brake {}, clutch {}".format(
        args.steering_axis, args.throttle_axis, args.brake_axis, args.clutch_axis
    ))
    print(f"Pedal inversion: throttle={args.invert_throttle} brake={args.invert_brake}")
    print("NOTE: this logs control inputs, not vehicle speed or lane position.")
    print()

    try:
        import pylsl
        lsl_available = True
    except Exception:
        pylsl = None
        lsl_available = False
        print("WARNING: pylsl not available; timestamp_lsl_s will be blank.")

    output = args.output or Path("data") / "raw" / f"{args.session_id}_telemetry.csv"
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("w", newline="", encoding="utf-8") as csv_file:
        writer = csv.writer(csv_file)
        writer.writerow([
            "timestamp_lsl_s",
            "host_time_iso",
            "session_id",
            "source",
            "steering_raw",
            "steering_deg_est",
            "throttle_raw",
            "throttle_pct",
            "brake_raw",
            "brake_pct",
            "clutch_raw",
            "clutch_pct",
            "buttons",
        ])
        csv_file.flush()

        interval = 1.0 / max(args.rate, 1.0)
        next_sample = time.perf_counter()
        deadline = time.monotonic() + args.seconds if args.seconds > 0 else None
        sample_count = 0
        try:
            while True:
                pygame.event.pump()
                now = time.perf_counter()
                if now < next_sample:
                    time.sleep(min(interval, next_sample - now))
                    continue
                next_sample += interval

                axes = [joystick.get_axis(i) for i in range(joystick.get_numaxes())]
                def axis(index: int) -> float:
                    return float(axes[index]) if 0 <= index < len(axes) else 0.0

                steering = axis(args.steering_axis)
                throttle = axis(args.throttle_axis)
                brake = axis(args.brake_axis)
                clutch = axis(args.clutch_axis)
                buttons = ";".join(
                    str(i) for i in range(joystick.get_numbuttons())
                    if joystick.get_button(i)
                )
                lsl_time = f"{pylsl.local_clock():.6f}" if lsl_available else ""
                writer.writerow([
                    lsl_time,
                    datetime.now().isoformat(timespec="milliseconds"),
                    args.session_id,
                    "G29",
                    f"{steering:.6f}",
                    f"{steering * (args.steering_range / 2.0):.3f}",
                    f"{throttle:.6f}",
                    f"{_normalise(throttle, args.invert_throttle):.3f}",
                    f"{brake:.6f}",
                    f"{_normalise(brake, args.invert_brake):.3f}",
                    f"{clutch:.6f}",
                    f"{_normalise(clutch, args.invert_clutch):.3f}",
                    buttons,
                ])
                csv_file.flush()
                sample_count += 1
                if sample_count % max(int(args.rate), 1) == 0:
                    print(f"  {sample_count} samples logged...")
                if deadline is not None and time.monotonic() >= deadline:
                    break
        except KeyboardInterrupt:
            print("\nStopping G29 logger...")
        finally:
            pygame.quit()
            print(f"Wrote {sample_count} samples to {output}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
