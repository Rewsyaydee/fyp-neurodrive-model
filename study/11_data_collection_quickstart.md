# Data Collection Quick Start

Use this when the participant is seated and the simulator is ready.

## Dashboard mode (recommended for the current simulator)

The dashboard now owns the recording, so you do not need separate recorder and
marker terminals. It starts even if the Muse is off and reconnects automatically.

1. Start OpenMuse for the Muse S Athena (or use `START_NEURODRIVE.bat`).
2. Start the dashboard:

   ```powershell
   python app.py
   ```

   Or double-click `START_NEURODRIVE.bat` and choose the Athena option.

3. In the browser, name the session, e.g. `FRIEND01`.
4. Press **Start Session**.
5. Press **Start Segment** when the simulator run begins and **End Segment** when
   it ends. Recording continues between segments.
6. Press **End Session** to save and keep the dashboard open for the next person,
   or **Stop NeuroDrive** to save and stop the dashboard, HUD, bridge, and
   OpenMuse. The game stays open.

The dashboard writes:

```text
data/raw/FRIEND01_eeg_raw.csv
data/raw/FRIEND01_features.csv
data/raw/FRIEND01_markers.csv
data/raw/FRIEND01_session.json
```

The marker CSV uses `CALM_START` / `CALM_END`, `STRESS_START` / `STRESS_END`,
`BASELINE_START` / `BASELINE_END`, or `SEGMENT_START` / `SEGMENT_END`, so
`analysis/build_features.py` can consume it directly. Do **not** run
`tools/lsl_marker.py` at the same time as the dashboard, because both would
create a `NeuroDrive_Markers` stream.

## Separate-process fallback

The recorder and marker sender can still be run separately if you prefer the
original command-line workflow.

## Terminals

Open three PowerShell windows in the project root.

### 1. Raw EEG recorder

```powershell
python tools\record_session.py --session-id P01_S01
```

Writes:

- `data/raw/P01_S01_eeg_raw.csv`
- `data/raw/P01_S01_session.json`
- `data/raw/P01_S01_markers.csv` (if the marker stream is running)

### 2. Manual LSL markers

Start this **before** the recorder if you want the recorder to capture markers,
or start both before the first marker.

```powershell
python tools\lsl_marker.py --session-id P01_S01
```

Writes:

- `data/raw/P01_S01_events.csv`
- `NeuroDrive_Markers` LSL stream

### 3. G29 fallback logger (only if the simulator has no telemetry)

```powershell
python -m pip install -r requirements-study.txt
python tools\g29_logger.py --list
python tools\g29_logger.py --session-id P01_S01
```

Writes:

- `data/raw/P01_S01_telemetry.csv`

### Optional: simulation dashboard

```powershell
python withouttheadband.py
```

The simulation dashboard runs on `http://localhost:5001` and uses the legacy
dashboard template. It does not write the new raw-session files.

## Session sequence (separate-process fallback)

1. Start OpenMuse and confirm the EEG stream:

   ```powershell
   python tools\check_muse_athena.py --test-seconds 3
   ```

2. Start the marker sender.

3. Start the raw EEG recorder.

4. Start the G29 logger (only if needed).

5. Do **not** start the live dashboard in this fallback mode; the recorder and
   marker sender own the recording in this workflow.

6. Send the markers in this order:

   - `SESSION_START`
   - `BASELINE_START`
   - `BASELINE_EO_START` → 2 min → `BASELINE_EO_END`
   - `BASELINE_EC_START` → 2 min → `BASELINE_EC_END`
   - `BASELINE_END`
   - `PRACTICE_START` → 2 min → `PRACTICE_END`
   - `CALM_START` → 6 min → `CALM_END`
   - post-calm questionnaires
   - `STRESS_START` → 1 min → `STRESS_WARMUP_END` → 5 min → `STRESS_END`
   - post-stress questionnaires
   - `SSQ_POST`
   - `SESSION_END`

7. Press `Ctrl+C` in the recorder and G29 logger. Confirm the files are non-empty.

8. Copy `data/raw/P01_S01_*` to the encrypted study drive immediately.

## File sanity checks

- `*_eeg_raw.csv` has one header row and more than 1,000 data rows.
- `*_events.csv` or `*_markers.csv` contains `SESSION_START`, `CALM_START`,
  `STRESS_START`, and `SESSION_END`.
- `*_telemetry.csv` has samples only if the G29 logger was used.
- `*_session.json` records the actual stream name, channel labels, sample rate, and duration.
- No participant name or contact detail appears in a filename or CSV.

## If a process fails

- **No EEG stream:** check OpenMuse, Bluetooth, and `python tools\check_muse_athena.py`.
- **No markers:** check the marker terminal; the recorder will still save EEG.
- **G29 not detected:** check USB power, Windows game controllers, and `--list`.
- **Simulator crash:** stop the recorder, save the files, mark the session as a technical failure, and rebook.
- **Participant unwell:** stop the simulator immediately; follow the stop rule in `05_session_checklist.md`.
