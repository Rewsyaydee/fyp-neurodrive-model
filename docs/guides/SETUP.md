# NeuroDrive Setup Guide

## Hardware
- Muse 2 headband (device name: `Muse-2474`, MAC: `00:55:DA:B8:24:74`)
- Optional: Muse S Athena headband (MAC: `00:55:DA:BB:C4:8E`, device: `MuseS-C48E`)
- Windows 11 laptop with Bluetooth 4.0+

## IMPORTANT: Do NOT pair the headband in Windows Bluetooth settings
muselsl and OpenMuse connect directly via Python BLE. If Windows has the
headband paired, the connection can fail. If it is currently paired, go to:
Settings -> Bluetooth & devices -> find `Muse-2474` or `MuseS-C48E` ->
three dots -> Remove device.

## Installation
```bash
pip install -r requirements.txt
```

Muse 2 uses `muselsl`, which is included in `requirements.txt`.

Muse S Athena only:
```bash
pip install https://github.com/DominiqueMakowski/OpenMuse/zipball/main
```

The in-game HUD and G29 bridge need PySide6 and pygame:
```bash
pip install -r requirements-overlay.txt
```

`START_NEURODRIVE.bat` installs all of the above automatically on first run.

## Running the app

### One-click launcher (Windows)
Double-click `START_NEURODRIVE.bat` in the project root, then choose:
- `1` for Muse 2 / legacy Muse (muselsl).
- `2` for Muse S Athena (OpenMuse).
- `3` for simulation mode.
- `4` for the review dashboard (no headset needed).
- `5` to exit.

For options `1` and `2`, enter a session ID (for example `P01_S01`; press
Enter for a timestamp). The launcher starts the dashboard and EEG stream, waits
for the Muse, starts the session automatically, then starts the HUD and G29
bridge. The dashboard opens in your browser automatically.

### Manual Muse 2 (muselsl)
Confirm the device name or MAC address:
```bash
muselsl list
```

Start the stream:
```bash
muselsl stream --name Muse-2474 --model legacy
```

If the name is not found:
```bash
muselsl stream --address 00:55:DA:B8:24:74 --model legacy
```

In another terminal, start the dashboard:
```bash
python app.py
```

The launcher defaults to MAC `00:55:DA:B8:24:74` for `Muse-2474`. Optional
environment variables:
```bat
set NEURODRIVE_MUSE_ADDRESS=00:55:DA:B8:24:74
set NEURODRIVE_MUSE_NAME=Muse-2474
set NEURODRIVE_MUSELSL_MODEL=legacy
```

If `NEURODRIVE_MUSE_ADDRESS` is set, it is used instead of the name. Set it to
empty to connect by name:
```bat
set NEURODRIVE_MUSE_ADDRESS=
```

Use `NEURODRIVE_MUSELSL_MODEL=auto` for mixed Muse models, or `athena` for a
Muse S Athena through muselsl.

### Manual Muse S Athena (OpenMuse)
```bash
python tools/start_stream.py
```

This starts the dashboard, OpenMuse, the HUD, and the G29 bridge. When the
dashboard exits, the helper stops all of them. Do not start OpenMuse separately
when using this helper.

Or start OpenMuse manually and then run the dashboard only:
```bash
OpenMuse stream --address 00:55:DA:BB:C4:8E --sensors EEG
python app.py
```

For the HUD in that manual mode, also run `tools/hud_overlay.py` and
`tools/game_event_bridge.py`; those manual processes are not closed by the
dashboard, so use the launcher for the study flow.

Run only one backend at a time. Do not run muselsl and OpenMuse together.

The launcher scans for the Athena over Bluetooth before starting OpenMuse,
streams **EEG only** by default (less BLE traffic), and restarts OpenMuse if it
exits or stalls. See [`../ATHENA_CONNECTION.md`](../ATHENA_CONNECTION.md) for
the connection watchdog, environment variables, and the `--doctor` diagnostic.

## Dashboard URL
```text
http://localhost:5000
```

## Session data
The dashboard writes one continuous session to `data/raw/`:

```text
<session_id>_eeg_raw.csv
<session_id>_features.csv
<session_id>_markers.csv
<session_id>_session.json
<session_id>_game_events.csv
<session_id>_telemetry.csv
```

Press **End Session** to save and keep the dashboard open, or **Stop
NeuroDrive** to save and stop the dashboard, HUD, G29 bridge, and OpenMuse. The
game stays open.

The live dashboard opens automatically once the Muse stream connects and starts
the semi-autonomous protocol (a 5 s clean-signal preflight check, pre-session
Form A, 10 s `CONNECTED_BUFFER`, 60 s eye baselines, a baseline questionnaire
gate, auto-advancing emotion videos with original audio, post-drive
questionnaire gates after each 10 s drive buffer, manual **Start Scenario 1/2**
gates, a post-session questionnaire gate, then automatic `THANK YOU` save). The
dark view stays inside the browser tab; the in-game HUD remains a compact
overlay with Hide HUD/Esc dismissal. Every raw EEG row carries `segment_label`
and `stage_index`; all timings/prompts are in `config/protocol.json`. See
[`../PROTOCOL.md`](../PROTOCOL.md).

Before recording, check the dashboard **Signal health** or run
`tools/check_muse_athena.py --doctor`: all four channels (AF7, AF8, TP9, TP10)
should be clean. The protocol will wait at `SIGNAL CHECK` until all channels
are clean for 5 s; clean/re-seat AF7 and TP10 if noisy, or use **Start anyway**
(logs an override). Ending a session also saves a draft label JSON when none
exists. Questionnaires are prompted at protocol gates and saved live into
`data/labels/<session>.json`; fill any missed forms or complete the
post-calm/post-stress STAI-6 + SAM in Review (backfilled forms are flagged as
timing-not-verified).

Click **Details** in the top bar (or **Simple view** to return) to show the full
detailed panels and tables; the choice is remembered in the browser.

## In-game HUD (City Car Driving 2.0)
1. Set the game to **Borderless Windowed**.
2. Launch it manually after the launcher reports `EEG connected`.
3. The HUD sits on top and ignores mouse input. Use:
   - `Ctrl+Alt+1` participant HUD
   - `Ctrl+Alt+2` researcher panel
   - `Ctrl+Alt+3` toggle HUD hidden/restore (recording continues)
   - `Ctrl+Alt+C` start/end CALM segment
   - `Ctrl+Alt+X` start/end STRESS segment
   - `Ctrl+Alt+B` start/end BASELINE segment
   - `Ctrl+Alt+S` start/end segment (CALM default)
   - `Ctrl+Alt+M` marker
4. See [`../HUD_OVERLAY.md`](../HUD_OVERLAY.md) for the full guide.

## Review dashboard and study model
After **Stop NeuroDrive**, open the review dashboard with `START_REVIEW.bat`
(or launcher option `4`). It runs at `http://127.0.0.1:8000` and needs no headset.

1. Select the new session in the Library (status **Needs labels**); the Library
   shows actual saved session names, while exports use pseudonymous aliases.
2. Confirm or draw CALM/STRESS segments, assign condition + tags + feeling, and
   complete the questionnaires (STAI-6, SAM, NASA-TLX, SSQ-style).
3. Save labels -> status becomes **Ready** when the pre-registered checks pass.
4. Use **Export training dataset** and **Run study analysis** in the Study
   pipeline panel, then open **Model Results**.
5. See [`../REVIEW_DASHBOARD.md`](../REVIEW_DASHBOARD.md) and
   [`../STUDY_MODEL.md`](../STUDY_MODEL.md).

## If the headband disconnects
The dashboard keeps the session open and reconnects automatically. The launcher
restarts OpenMuse if it exits or stops sending samples, with backoff, and the
dashboard top bar shows **Muse: Reconnecting** plus a **Reconnect Muse** button.
To run a helper directly:
```bash
python tools/start_muselsl.py
python tools/start_stream.py
python tools/check_muse_athena.py --doctor
```
See [`../ATHENA_CONNECTION.md`](../ATHENA_CONNECTION.md) for drop-specific
Bluetooth guidance.

Heart rate is shown as `N/A` because the current dashboard reads EEG only;
Muse PPG/optics streams are not consumed by the single-stream manager.
