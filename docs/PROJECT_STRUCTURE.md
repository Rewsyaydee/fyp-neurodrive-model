# NeuroDrive Project Structure

This document describes the current project layout after the City Car Driving
2.0 integration and the MetaDrive removal.

## Runtime Architecture

NeuroDrive is a web-first Flask application with an optional in-game HUD.

```text
Muse headset
  -> muselsl (Muse 2) or OpenMuse (Muse S Athena)
  -> LSL EEG stream
  -> app.py / LiveSessionManager (neurodrive/live_session.py)
       -> raw EEG + features + markers + metadata in data/raw/
       -> Socket.IO metrics/state events
            -> full dashboard (templates/fypdashboard.html)
            -> compact HUD (templates/hud_overlay.html)
  -> tools/game_event_bridge.py
       -> game_events.csv + telemetry.csv
       -> /api/marker (shared LSL marker clock)
```

`tools/session_runner.py` owns the process lifecycle:

1. Starts `app.py`.
2. Starts OpenMuse or muselsl.
3. Waits for an advertising EEG stream via `GET /api/stream/probe`.
4. Starts the named session with `POST /api/session/start`.
5. Starts the HUD and G29 bridge.
6. Restarts the EEG stream if it drops.
7. When the dashboard exits (**Stop NeuroDrive**), terminates the HUD, bridge,
   and EEG stream. The game is never started or stopped by NeuroDrive.

## Core Components

1. **app.py** - Flask REST API and Socket.IO server.
2. **neurodrive/live_session.py** - continuous LSL session engine, raw EEG
   writer, live feature extraction, markers, reconnect loop, and metadata.
3. **neurodrive/features.py** - per-channel filtering, Welch PSD, relative band
   power, TBR, alpha/theta, and frontal alpha asymmetry.
4. **start.py** - interactive launcher: session ID + headset/demo choice.
5. **tools/session_runner.py** - shared lifecycle owner for dashboard, stream,
   HUD, and bridge.
6. **tools/start_stream.py** - Muse S Athena / OpenMuse preflight + runner.
7. **tools/start_muselsl.py** - Muse 2 / original Muse S preflight + runner.
8. **tools/hud_overlay.py** - PySide6 transparent, click-through HUD window.
9. **tools/game_event_bridge.py** - G29 event detection + continuous control
   logging.
10. **withouttheadband.py** - EEG simulation server on port `5001`.
11. **templates/fypdashboard.html** - full live dashboard.
12. **templates/fypdashboard_legacy.html** - dashboard used by simulation mode.
13. **templates/hud_overlay.html** - compact participant/researcher HUD page.
14. **templates/review_*.html** + **tools/review_app.py** + **review_assets/** -
    standalone Session Library, review, compare and model-results dashboard on
    port `8000` (Plotly vendored).
15. **neurodrive/session_catalog.py** - session discovery, auto-segments,
    labels/aliases, quality flags, manifest and timeline payload.
16. **neurodrive/questionnaires.py** - STAI-6, SAM, NASA-TLX, SSQ-style and
    post-condition scoring.
17. **analysis/export_study_dataset.py** - Ready sessions -> frozen
    `data/processed/study_v1/` dataset and manifest.
18. **analysis/manipulation_check.py** - H1 manipulation check.
19. **analysis/train_study_model.py** - pre-registered LOSO model, bootstrap CI,
    permutation test, secondary analyses and figures.
20. **static.py** - routes for serving CSV data and artifact files.
21. **config/** - HUD/game events, label taxonomy (`labels.json`) and study model
    configuration (`study_model.json`).

## Folder Structure

```text
fyp-neurodrive-model/
├── START_NEURODRIVE.bat      # Main launcher (sets up .venv + HUD deps)
├── START_REVIEW.bat          # Opens the review dashboard without a headset
├── README.md
├── FYP2_START_HERE.md        # FYP2 entry point and study checklist links
├── app.py                    # Flask + Socket.IO capture server
├── start.py                  # Session ID + headset/demo/review menu
├── run.py                    # Quick launcher for the real headset server
├── static.py                 # Static data/artifact routes
├── withouttheadband.py       # Simulation server (port 5001)
├── requirements.txt          # Full Muse 2 + Athena stack (Python 3.12)
├── requirements-athena.txt   # Athena-only stack (Python 3.13/3.14)
├── requirements-overlay.txt  # PySide6 + pygame for the HUD/bridge
├── requirements-study.txt    # Study-only helpers
├── review_assets/            # Review dashboard CSS, JS and vendored Plotly
├── config/
│   ├── hud.json              # HUD size, anchor, opacity, hotkeys
│   ├── game_events.json      # Wheel axes, thresholds, control logging
│   ├── labels.json           # Conditions, scenario tags, feelings, exclusions
│   └── study_model.json      # Features, C grid, seeds, bootstrap/permutation
├── neurodrive/               # Session engine, features, questionnaires, catalog
├── utils/                    # Anxiety estimator and shared utilities
├── templates/                # Live dashboard, HUD, review pages
├── tools/
│   ├── session_runner.py
│   ├── start_stream.py
│   ├── start_muselsl.py
│   ├── hud_overlay.py
│   ├── hud_client.py
│   ├── game_event_bridge.py
│   ├── review_app.py         # Session Library & Review dashboard (:8000)
│   ├── g29_logger.py         # Standalone fallback logger
│   ├── check_muse_athena.py
│   ├── diagnostics/          # check_pylsl.py, connect_muse.py
│   └── ...
├── analysis/
│   ├── build_features.py     # Raw + labels -> epoch features (2/3-class)
│   ├── export_study_dataset.py
│   ├── manipulation_check.py
│   ├── train_study_model.py
│   ├── data_audit.py
│   └── README.md
├── tests/                    # Unit tests (features, session, HUD, catalog, model)
├── data/
│   ├── raw/                  # Immutable per-session CSV/JSON
│   ├── labels/               # aliases.json + <session>.json sidecars
│   ├── processed/            # epoch features + study_v1/ frozen dataset
│   └── metadata/             # session manifest, job logs
├── artifacts/
│   └── models/study_v1/      # metrics, predictions, figures, model
├── reports/                  # Data-quality reports
├── references/               # Papers and EEG references
├── study/                    # FYP2 study protocol
├── docs/
│   ├── ARCHITECTURE.md
│   ├── PROJECT_STRUCTURE.md
│   ├── HUD_OVERLAY.md
│   ├── REVIEW_DASHBOARD.md
│   ├── STUDY_MODEL.md
│   ├── VIVA_DEFENSE_PREP.md
│   ├── guides/               # SETUP, multi-stream, 3D viewer
│   ├── paper/                # IEEE draft and templates
│   └── ...
└── archive/
    ├── legacy/               # Old root copies + old demo trainer
    ├── legacy_models/        # Old model pickles and metrics
    ├── old_docs/
    ├── backups/
    ├── guides/
    └── qa/
```

## Data Flow

1. OpenMuse or muselsl publishes the Muse EEG stream over LSL.
2. `LiveSessionManager` discovers it, records raw EEG at the headset rate, and
   computes features from a two-second rolling window.
3. The server broadcasts `metrics_update`, `state_update`, and `marker_update`
   over Socket.IO.
4. The full dashboard and the HUD both subscribe to the same events.
5. `game_event_bridge.py` reads the G29, posts event markers on the server LSL
   clock, and writes continuous controls to CSV.
6. All per-session files land in `data/raw/`; use **Download ZIP** or copy them
   to the encrypted study drive.
7. After recording, the review app (`tools/review_app.py`, port 8000) reads
   `data/raw` + `data/labels`, lets the researcher label segments/questionnaires
   and writes `data/labels/<session>.json` (raw files untouched).
8. **Export training dataset** builds 2-s epoch features from raw EEG + labels
   into `data/processed/study_v1/`; **Run study analysis** writes the
   pre-registered LOSO results to `artifacts/models/study_v1/`.

## Stream Synchronization

- The server writes `SESSION_START` and segment markers to
  `data/raw/<session>_markers.csv` and the `NeuroDrive_Markers` LSL outlet.
- Game events use the LSL timestamp returned by the server marker, so EEG and
  driving events share one clock.
- Continuous controls in `<session>_telemetry.csv` include both LSL and host
  timestamps; use the LSL column for alignment.
- If synchronization looks wrong, compare `CALM_START` / `STRESS_START` in
  `_markers.csv` with the raw EEG timestamps.

## Development Notes

- Run tests with `python -m unittest discover -s tests -v`.
- The dashboard starts without a Muse connection; the launcher waits for the
  stream before creating the session.
- The HUD is click-through and never modifies game files. The game must run in
  borderless-windowed mode.
- Do not run `tools/g29_logger.py` at the same time as the bridge; both open the
  wheel. The bridge already writes continuous controls.
- Labels are sidecars in `data/labels/`; the local review dashboard shows actual
  saved session names, while exports use pseudonymous aliases only and never
  contain raw names. Only **Ready** sessions are exported
  (`docs/REVIEW_DASHBOARD.md`).
- `analysis/build_features.py` reads label JSON segments (fallback: markers),
  runs artifact checks on the filtered 1-45 Hz epoch, and writes `label_2class`
  and `label_3class` (CALM / STRESS_MODERATE / STRESS_HIGH).
- `analysis/train_study_model.py` implements the pre-registered plan
  (`docs/STUDY_MODEL.md`): LOSO logistic regression, bootstrap CI, block-swap
  permutation, 3-class, personalisation, random forest sensitivity, driving
  correlations. The old `train_anxiety_model.py` and legacy model pickles are
  archived under `archive/legacy/` and `archive/legacy_models/` and must not be
  used for study results.
- The live `anxiety` value is a heuristic outcome, never a training label.
- `index.html`, the old root `fypdashboard.html`, the old root `start_stream.py`,
  and the old streaming smoke test are archived under `archive/legacy/`.
- The study protocol (`study/`) and IEEE draft (`docs/paper/`) still mention
  MetaDrive; update them to City Car Driving 2.0 before data collection or
  submission.

## Dependencies

- Flask, Flask-SocketIO
- pylsl (LSL streaming)
- numpy, scipy, scikit-learn, pandas, matplotlib (EEG processing and study model)
- muselsl (Muse 2 / original Muse S)
- OpenMuse (Muse S Athena)
- PySide6 + pygame (HUD overlay and G29 bridge)
- Plotly.js (vendored in `review_assets/plotly.min.js`; no CDN at runtime)
