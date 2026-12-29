# NeuroDrive HUD over City Car Driving 2.0

This integration shows the NeuroDrive anxiety dashboard **on top of** City Car
Driving 2.0 and records driving events into the same session as the EEG data.
The game is **not modified**: no pak edits, no exe patching, no content changes.
The HUD is a separate transparent, click-through, always-on-top window.

## Why an overlay instead of an in-game mod

City Car Driving 2.0 is an Unreal Engine 5 shipping build:

- the game content is packed into a single `pakchunk0-Windows.pak` (11.3 GB);
- official modding support is **vehicle-only** (Steam Workshop / CCD2 Vehicle Kit);
- there is no HUD/UMG mod API and no telemetry export.

Injecting a custom UMG widget would require UE4SS/C++ hooks or a signed mod pak
(matching engine version and developer keys), would break on every game patch,
and is not reproducible for a thesis. The overlay achieves the same one-screen
result with zero game-file risk.

## Components

| File | Purpose |
| --- | --- |
| `templates/hud_overlay.html` | Compact HUD page: participant card and researcher panel |
| `app.py` (`GET /hud`) | Serves the HUD page from the existing Flask server |
| `tools/hud_overlay.py` | Transparent always-on-top window + global hotkeys (PySide6) |
| `tools/game_event_bridge.py` | G29 events + continuous controls -> markers + CSV |
| `tools/session_runner.py` | Owns dashboard + OpenMuse + HUD + bridge; cleans up on stop |
| `tools/hud_client.py` | Shared `urllib` JSON helper |
| `config/hud.json` | Window sizes, anchors, opacity, hotkeys |
| `config/game_events.json` | Axes, thresholds, cooldowns, control logging |
| `START_NEURODRIVE.bat` | One-click launcher (installs HUD dependencies too) |
| `requirements-overlay.txt` | PySide6 + pygame (installed by the launcher) |

## Install

The one-click launcher installs the HUD dependencies automatically. For a
manual environment, run once:

```powershell
.venv\Scripts\python.exe -m pip install -r requirements-overlay.txt
```

## Game settings (required)

1. Open City Car Driving 2.0 settings.
2. Set **Window mode** to **Borderless** (not exclusive fullscreen).
3. Set the resolution to your desktop resolution.

Exclusive fullscreen hides every overlay window, including this one.

## Run

Double-click `START_NEURODRIVE.bat`:

1. Choose `2` for Muse S Athena, or `1` for Muse 2 / original Muse S.
2. Enter the session ID, e.g. `P01_S01`; press Enter to use a timestamp.
3. Turn on the headset and press Enter. The launcher waits for
   `Muse stream detected`, starts the session automatically, then starts the HUD
   and the G29 bridge. The browser dashboard opens immediately and switches to
   the active session when the Muse is detected.
4. Launch City Car Driving 2.0 manually in **Borderless Windowed** mode.
5. Use the dashboard or hotkeys for segments and markers.
6. When finished, click **Stop NeuroDrive** in the dashboard. The server saves
   and exits; the launcher closes the HUD, bridge, and OpenMuse. The game stays
   open. Review the saved session with `START_REVIEW.bat` (or launcher option
   `4`): label segments, complete questionnaires, then export/run the study
   model (see `REVIEW_DASHBOARD.md` and `STUDY_MODEL.md`).

The bridge runs only while a session is active. If no wheel is connected it
prints a message and exits; the HUD and dashboard keep running. To exercise the
bridge without hardware:

```powershell
.venv\Scripts\python.exe tools\game_event_bridge.py --simulate --no-api --duration 10
```

Manual component start (debug only; this bypasses the lifecycle cleanup):

```powershell
.venv\Scripts\python.exe app.py
.venv\Scripts\python.exe tools\hud_overlay.py
.venv\Scripts\python.exe tools\game_event_bridge.py
```

Use the one-click launcher for the actual study flow so that Stop closes every
process.

## Hotkeys

Global hotkeys work while the game has keyboard focus.

| Hotkey | Action |
| --- | --- |
| `Ctrl+Alt+1` | Participant HUD (small card, bottom-left) |
| `Ctrl+Alt+2` | Researcher HUD (full panel, top-right) |
| `Ctrl+Alt+3` | Toggle hidden / restore previous HUD (recording continues) |
| `Esc` | Hide HUD when the protocol control bar is focused (recording continues) |
| `Ctrl+Alt+C` | Start / end CALM segment |
| `Ctrl+Alt+X` | Start / end STRESS segment |
| `Ctrl+Alt+B` | Start / end BASELINE segment |
| `Ctrl+Alt+S` | Start / end segment (`CALM` by default) |
| `Ctrl+Alt+M` | Custom marker `HUD_EVENT` |

Edit the keys in `config/hud.json`. If a hotkey is already taken by another
application, the overlay logs a warning and keeps the rest working. The HUD is
click-through by design, so all control is via hotkeys; use the browser
dashboard when you need to click.

## Modes and research validity

- **Participant mode** is for demonstrations (viva, lab tour). A live anxiety
  score in front of the driver is **biofeedback** and changes what you measure.
- **Researcher mode** is for monitoring while the participant drives.
- **Hidden mode** keeps recording without displaying anything. Use this for
  actual data-collection runs so the participant is blind to the estimate.

The single-monitor layout puts the participant card in a screen corner. Move it
with `modes.participant.anchor` and `margin` in `config/hud.json` if it covers
the in-game speedometer.

## Data produced

When a recording is active, the bridge writes two files:

```
data/raw/<session_id>_game_events.csv
data/raw/<session_id>_telemetry.csv
```

| Column | Meaning |
| --- | --- |
| `timestamp_lsl_s` | LSL clock, same time base as the EEG and markers |
| `host_time_iso` | Wall-clock time |
| `session_id` | Matches the dashboard session |
| `segment_id` | Segment start time, or empty outside a segment |
| `event_type` | `HARD_BRAKE`, `STEER_REVERSAL`, `THROTTLE_DROP` |
| `steer_raw`, `steer_deg_est` | Steering axis and estimated degrees |
| `throttle_raw`, `throttle_pct` | Throttle axis and percent |
| `brake_raw`, `brake_pct` | Brake axis and percent |
| `gap_ms` | Milliseconds since the previous event |
| `api_status` | `200` posted, `-1` API disabled, `0` post failed |
| `note` | Threshold evidence and any API error |

The same events are also sent to `POST /api/marker`, so they appear in
`data/raw/<session_id>_markers.csv` and in the dashboard event log **on the EEG
clock**. Join EEG features, markers and game events by session and LSL time.

`<session_id>_telemetry.csv` is the continuous 50 Hz trace:
`timestamp_lsl_s, host_time_iso, session_id, source, steering_raw, steering_deg_est,
throttle_raw, throttle_pct, brake_raw, brake_pct, clutch_raw, clutch_pct, buttons`.
It is the same format as `tools/g29_logger.py`; do not run both at once because
they open the same wheel.

## Detection rules

Defaults in `config/game_events.json`:

- **HARD_BRAKE**: brake >= 85% held >= 150 ms (re-arms below 40%, 1.5 s cooldown).
- **STEER_REVERSAL**: wheel crosses from one side (|steer| >= 0.35) through the
  neutral band (|steer| <= 0.15) to the other side within 1.2 s (1 s cooldown).
- **THROTTLE_DROP**: >= 40 percentage-point lift-off within 300 ms from >= 55%.

Tune these after a pilot run. The detector is covered by
`tests/test_game_events.py`.

## Wheel calibration

```powershell
.venv\Scripts\python.exe tools\game_event_bridge.py --list
```

Check the axis order and pedal direction. If throttle/brake are swapped or
inverted, set them in `config/game_events.json`:

```json
{
  "axes": { "steering": 0, "throttle": 4, "brake": 5 },
  "pedals": { "invert": true }
}
```

`invert: "auto"` follows `tools/g29_logger.py` heuristics (4-axis devices are
assumed inverted). `steering_range_deg` should match the wheel range set in the
game (default 900).

## Troubleshooting

| Symptom | Fix |
| --- | --- |
| HUD not visible over the game | Switch the game to borderless windowed; restart the overlay after the game is running |
| No HUD after launch | Check the launcher log for a PySide6 error; install `requirements-overlay.txt` |
| HUD on the wrong monitor | Set `screen_index` (0 = primary) in `config/hud.json` |
| Hotkey does nothing | Change the key in `config/hud.json`; another app may own it; restart the overlay |
| "No active session" toast | The launcher starts the session when the Muse connects; if it failed, start one in the dashboard |
| HUD shows OFFLINE | Use the launcher; check `http://127.0.0.1:5000/api/state`; the HUD exits after 20 s offline |
| Bridge says no joystick | Connect the wheel, run `--list`, or use `--simulate`; the HUD/dashboard still work |
| Overlay covers the speedometer | Change the participant anchor/margin in `config/hud.json` |
| Blank HUD page | Check the server is running; the overlay retries every 2 s |
| Protocol prompt banner missing | The compact top-center stage banner uses the same `screen_index` as the HUD in `config/hud.json`; keep the game in borderless-windowed mode. The dashboard tab shows the full dark prompt + video. See `docs/PROTOCOL.md` |
| Stuck on SIGNAL CHECK | All four channels must be clean for 5 s before auto-start. Re-seat AF7/TP10, clean skin, relax jaw, or run `tools/check_muse_athena.py --doctor`; use **Start anyway** in the dashboard to override (logs `SIGNAL_CHECK_OVERRIDE`) |
| No TTS voice | Check `tts` in `config/protocol.json`, that `NEURODRIVE_TTS` is not `0`, and that the `static/protocol/tts/*.wav` cue files exist. Missing/unplayable cues fall back to Windows SAPI, so check Windows System.Speech voices too. Regenerate cues with `tools/generate_tts_assets.py` |
| No video sound | Original stereo audio is played by the server-side stage audio player (`audio` config; `NEURODRIVE_AUDIO=0` disables it). Video elements are intentionally muted to avoid double/blocked autoplay audio |
| Protocol controls missing or stuck HUD | The floating Pause/Play, Next Stage, Hide HUD, Exit bar is part of `tools/hud_overlay.py`; use **Hide HUD** or press `Esc` while it is focused, or toggle with `Ctrl+Alt+3`. Check `protocol_controls.enabled` in `config/hud.json` |
| Muse keeps dropping | Click **Reconnect Muse** in the dashboard, or run `tools/check_muse_athena.py --doctor`; see `docs/ATHENA_CONNECTION.md` |
| Stop leaves HUD running | Stop was clicked after manually starting components; use `START_NEURODRIVE.bat` so the runner owns them |

## Validation checklist

1. `python -m unittest discover -s tests -v` passes (includes HUD and event tests).
2. `tools/game_event_bridge.py --simulate --no-api --duration 10` writes a CSV
   with hard-brake and steering events.
3. With the wheel: pressing the brake hard for 0.2 s produces one `HARD_BRAKE`.
4. The dashboard event log shows the same markers as the CSV.
5. `Ctrl+Alt+S` starts/ends a segment and the HUD timer matches the dashboard.
6. `Ctrl+Alt+3` hides the HUD while the bridge keeps writing events.
7. **Stop NeuroDrive** closes the HUD, bridge, OpenMuse, and server; City Car
   Driving 2.0 stays open.
8. A one-minute run writes `_game_events.csv`, `_telemetry.csv`, and joins the
   EEG features/markers by session and LSL time.

## Notes

- The overlay adds no game files and no anti-cheat interaction (single-player).
- It works with any distribution of the game. Use the Steam version for the
  study so the setup is reproducible and the paper can describe it honestly.
