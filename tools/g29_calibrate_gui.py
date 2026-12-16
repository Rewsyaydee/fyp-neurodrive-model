#!/usr/bin/env python3
"""Small pygame G29 calibration window.

Run:
    python tools/g29_calibrate_gui.py --seconds 30

The window shows axes 0-5 and button states. Move the wheel and pedals; the
bars should move. Press Esc or wait for the timer to close.
"""

from __future__ import annotations

import argparse
import os
import time

os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--seconds", type=float, default=30.0)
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
    buttons = joystick.get_numbuttons()

    width, height = 900, 420
    screen = pygame.display.set_mode((width, height))
    pygame.display.set_caption("NeuroDrive G29 calibration")
    font = pygame.font.SysFont("consolas", 18)
    small = pygame.font.SysFont("consolas", 14)
    clock = pygame.time.Clock()
    deadline = time.monotonic() + args.seconds
    seen = {"steering": 0.0, "throttle": 0.0, "brake": 0.0}

    running = True
    while running and time.monotonic() < deadline:
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                running = False
            elif event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
                running = False
        pygame.event.pump()
        values = [float(joystick.get_axis(i)) for i in range(axes)]
        pressed = [i for i in range(buttons) if joystick.get_button(i)]
        seen["steering"] = max(seen["steering"], abs(values[0]) if axes > 0 else 0.0)
        seen["throttle"] = max(seen["throttle"], abs(values[4]) if axes > 4 else 0.0)
        seen["brake"] = max(seen["brake"], abs(values[5]) if axes > 5 else 0.0)

        screen.fill((18, 18, 24))
        title = font.render("G29 calibration — move wheel and pedals (Esc to quit)", True, (255, 255, 255))
        screen.blit(title, (18, 14))

        for index, value in enumerate(values):
            y = 60 + index * 40
            label = small.render(f"axis {index}", True, (200, 200, 210))
            screen.blit(label, (18, y + 5))
            bar_x, bar_w = 100, 720
            pygame.draw.rect(screen, (45, 45, 55), (bar_x, y, bar_w, 22))
            mid = bar_x + bar_w // 2
            if value >= 0:
                fill = int((bar_w // 2) * min(value, 1.0))
                pygame.draw.rect(screen, (80, 180, 255), (mid, y, fill, 22))
            else:
                fill = int((bar_w // 2) * min(-value, 1.0))
                pygame.draw.rect(screen, (255, 120, 120), (mid - fill, y, fill, 22))
            pygame.draw.line(screen, (230, 230, 230), (mid, y), (mid, y + 22), 1)
            val = small.render(f"{value:+.3f}", True, (220, 220, 220))
            screen.blit(val, (830, y + 3))

        info = small.render(
            f"buttons pressed: {pressed if pressed else 'none'}   "
            f"max |steer|={seen['steering']:.3f}  |throttle|={seen['throttle']:.3f}  |brake|={seen['brake']:.3f}",
            True, (255, 220, 120),
        )
        screen.blit(info, (18, height - 30))
        pygame.display.flip()
        clock.tick(60)

    pygame.quit()
    print(f"Max observed: steering={seen['steering']:.3f}, throttle={seen['throttle']:.3f}, brake={seen['brake']:.3f}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
