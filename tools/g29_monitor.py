#!/usr/bin/env python3
"""Live G29 axis monitor for calibration.

Run:
    python tools/g29_monitor.py --seconds 10

Turn the wheel fully left/right and press the throttle and brake pedals while it
runs. The summary prints the observed range for every axis.
"""

from __future__ import annotations

import argparse
import os
import time

os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--seconds", type=float, default=10.0)
    parser.add_argument("--warmup", type=float, default=5.0)
    args = parser.parse_args()

    import pygame

    pygame.init()
    pygame.joystick.init()
    if pygame.joystick.get_count() == 0:
        print("No joystick detected.")
        return 1
    joystick = pygame.joystick.Joystick(0)
    joystick.init()
    axes = joystick.get_numaxes()
    print(f"Device: {joystick.get_name()}  axes={axes} buttons={joystick.get_numbuttons()}")
    print(f"Starting in {args.warmup:.0f}s. Turn the wheel fully left/right and press throttle/brake.")
    for remaining in range(int(args.warmup), 0, -1):
        print(f"  {remaining}...", flush=True)
        time.sleep(1.0)

    mins = [1e9] * axes
    maxs = [-1e9] * axes
    deadline = time.monotonic() + args.seconds
    next_print = time.monotonic()
    while time.monotonic() < deadline:
        pygame.event.pump()
        values = [float(joystick.get_axis(i)) for i in range(axes)]
        for i, value in enumerate(values):
            mins[i] = min(mins[i], value)
            maxs[i] = max(maxs[i], value)
        now = time.monotonic()
        if now >= next_print:
            print("  " + "  ".join(f"a{i}={value:+.3f}" for i, value in enumerate(values)), flush=True)
            next_print = now + 0.5
        time.sleep(0.02)

    print("\nAxis ranges:")
    for i in range(axes):
        print(f"  axis {i}: min={mins[i]:+.3f} max={maxs[i]:+.3f} range={maxs[i] - mins[i]:.3f}")
    pygame.quit()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
