# NeuroDrive System Architecture (Brief)

This document summarizes the architecture of the NeuroDrive final year project for poster preparation.

## 1) Architecture Overview

NeuroDrive is a real-time EEG anxiety monitoring system with a web-first architecture.

- Frontend: browser dashboard (`templates/fypdashboard.html`) and in-game HUD (`templates/hud_overlay.html`)
- Backend: Flask + Socket.IO server (`app.py`)
- Session engine: `neurodrive/live_session.py`
- Launcher/lifecycle: `start.py` and `tools/session_runner.py`
- Data source: Muse EEG stream via LSL (`pylsl`) or simulation mode (`withouttheadband.py`)
- Anxiety estimator: qEEG band-ratio calculator (`utils/anxiety_calculator.py`)
- Storage: incremental raw EEG, feature, marker, and metadata files in `data/raw/`
- Optional artifacts: trained models and reports in `artifacts/`

## 2) Main Runtime Components

1. Dashboard UI (Presentation Layer)
- Names a session, shows connection/reconnect state, and records continuously.
- Renders relative Delta, Theta, Alpha, Beta, Gamma, ratios, signal quality,
  anxiety estimate, and an event log.
- Provides Start Segment / End Segment toggles and End Session / Stop NeuroDrive.
- Receives low-latency updates through WebSocket (Socket.IO).

2. Web Application Server (Application Layer)
- Flask routes expose the dashboard and REST APIs.
- Socket.IO broadcasts session state, real-time features, and marker events.
- Central controller is `LiveSessionManager` in `neurodrive/live_session.py`.

3. Stream Processing Layer
- Discovers Muse streams using LSL resolver functions.
- Opens a stream inlet and records raw samples continuously at the headset rate.
- Maps channel labels to `AF7`, `AF8`, `TP9`, `TP10`.
- Computes live features from a two-second rolling window with per-channel
  filtering and Welch PSD.
- Handles stream loss, stale samples, reconnects, and gap markers without
  closing the session.

4. Anxiety Estimation Layer
- Uses band-power ratios described in the reference PDF: Theta/Beta Ratio, inverse Alpha/Sum Ratio, and fast-wave dominance.
- Produces an anxiety score from 0-100, a low/medium/high label, calculation method, and diagnostic ratios for CSV traceability.
- Important limitation: this is a research-aligned heuristic estimate, not a clinically validated classifier. A validated model would require raw EEG preprocessing, PSD extraction, artifact rejection, and psychometric ground-truth labels such as STAI/HAM-A.

5. Persistence Layer
- Raw EEG, features, and markers are written incrementally and flushed every
  second.
- `session.json` stores session metadata, counts, segments, and reconnect gaps.
- Files are stored as `data/raw/<session_id>_eeg_raw.csv`,
  `<session_id>_features.csv`, `<session_id>_markers.csv`, and
  `<session_id>_session.json`.
- The game bridge adds `<session_id>_game_events.csv` and
  `<session_id>_telemetry.csv`.
- Historical sessions can be listed and downloaded as a ZIP via the API.

6. Launcher and HUD Layer
- `tools/session_runner.py` owns the dashboard, OpenMuse/muselsl, HUD, and game
  bridge. It waits for an advertising EEG stream, starts the named session,
  then starts the HUD and bridge. When the dashboard exits, it terminates every
  child process; the game remains open.
- `tools/hud_overlay.py` renders `/hud` in a transparent, click-through,
  always-on-top window. Global hotkeys call the standard segment/marker API.
- `tools/game_event_bridge.py` detects driving events and logs continuous G29
  controls.

7. Simulation/Resilience Layer
- `withouttheadband.py` provides synthetic EEG band metrics when headset is unavailable, then runs those bands through the same qEEG estimator used by the real stream path.
- `tools/diagnostics/connect_muse.py` supports connection checks and fallback behaviors.

## 3) End-to-End Data Flow

```mermaid
flowchart LR
    A[Muse + OpenMuse/muselsl] --> B[LSL EEG Stream]
    B --> C[LiveSessionManager]
    C --> D[Raw EEG Writer]
    C --> E[Feature Extractor]
    E --> Q[qEEG Anxiety Estimator]
    Q --> F[Socket.IO Broadcast]
    F --> G[Web Dashboard]
    F --> G2[Game HUD]
    E --> H[Feature Writer]
    C --> I[Marker Writer + LSL Marker Outlet]
    G -->|Start/End Segment| I
    M[G29 Bridge] --> I
    M --> N[data/raw/<session>_game_events.csv]
    M --> O[data/raw/<session>_telemetry.csv]
    D --> J[data/raw/<session>_eeg_raw.csv]
    H --> K[data/raw/<session>_features.csv]
    I --> L[data/raw/<session>_markers.csv]
    R[session_runner] -->|starts/stops| C
    R -->|starts/stops| G2
    R -->|starts/stops| M

    S[withouttheadband.py] --> F
```

## 4) Control Flow (User Interaction)

1. User runs `START_NEURODRIVE.bat`, chooses the headset, and enters a session ID.
2. `tools/session_runner.py` starts `app.py` and OpenMuse/muselsl. The browser
   dashboard opens even if the headset is off.
3. The runner probes for an advertising EEG stream (`GET /api/stream/probe`).
   When the Muse is detected, it starts the named session.
4. The runner starts the HUD overlay and the G29 bridge. The user launches
   City Car Driving 2.0 manually in borderless-windowed mode.
5. User presses Start Segment and End Segment around each driving block, from
   the dashboard or with `Ctrl+Alt+S`.
6. **Stop NeuroDrive** saves the session and shuts down the server. The runner
   terminates the HUD, bridge, and OpenMuse; the game stays open.
7. Raw EEG, features, markers, game events, and telemetry are flushed
   continuously while recording.

## 5) Interfaces and APIs

- UI endpoint: `GET /`
- Compact HUD page: `GET /hud`
- Full state: `GET /api/state`
- EEG stream probe: `GET /api/stream/probe`
- Start session: `POST /api/session/start`
- End session: `POST /api/session/end`
- Save and shut down: `POST /api/session/close`
- Segment markers: `POST /api/segment/start`, `POST /api/segment/end`
- Custom marker: `POST /api/marker`
- List sessions: `GET /api/sessions`
- Session metadata: `GET /api/session/<id>`
- Download session ZIP: `GET /api/session/<id>/download`
- Real-time channel: Socket.IO events (`state_update`, `metrics_update`,
  `marker_update`)

## 6) Why This Architecture Fits the Project

- Real-time capable: WebSocket streaming supports low-latency updates.
- Modular: acquisition, processing, visualization, and storage are separated.
- Robust for demos: simulation mode allows operation without hardware.
- Scalable presentation: browser-based UI works across machines without PyQt dependency.

## 7) Game HUD Integration (City Car Driving 2.0)

The game is not modified. A separate transparent, click-through, always-on-top
window renders `/hud` (`templates/hud_overlay.html`) over the game in
borderless-windowed mode. `tools/hud_overlay.py` (PySide6/QtWebEngine) provides
participant, researcher and hidden modes plus global hotkeys that call the
existing marker and segment endpoints. `tools/session_runner.py` owns the
lifecycle: it starts the dashboard, waits for the EEG stream, starts the named
session, then starts the HUD and bridge. When the dashboard stops, it terminates
all child processes except the game.

`tools/game_event_bridge.py` reads the G29 axes, detects hard braking, steering
reversals and rapid throttle lift-off, posts them as markers on the shared LSL
clock, writes `data/raw/<session>_game_events.csv`, and logs continuous controls
to `data/raw/<session>_telemetry.csv`. No in-engine UI mod or telemetry hook is
used because CCD 2.0 exposes neither a HUD API nor a telemetry feed. Details:
`HUD_OVERLAY.md`.

## 8) Review Dashboard and Label Sidecars

`tools/review_app.py` is a standalone Flask app on `127.0.0.1:8000` (no Muse
or game needed). It reads `data/raw` and writes researcher labels to
`data/labels/<session>.json` without touching raw files. The Session Review page
shows the timeline (anxiety, quality, bands, G29 controls, events), a segment
editor, and questionnaire forms (STAI-6, SAM, NASA-TLX, SSQ-style). Each
segment carries a protocol condition (CALM/STRESS/...), scenario tags and a
self-report feeling; the EEG anxiety estimate remains an outcome. Sessions are
Ready only after the pre-registered quality, duration and questionnaire checks.
The review UI shows the actual saved session names. Pseudonymous aliases
(`P01`, ...) are stored in `data/labels/aliases.json` and exports contain
aliases only. `neurodrive/session_catalog.py` builds the manifest,
auto-segments and flags. Details: `REVIEW_DASHBOARD.md`.

## 9) Study Dataset and Pre-registered Model

`analysis/export_study_dataset.py` converts Ready sessions into a frozen
epoch-level dataset in `data/processed/study_v1/` using `build_features.py`
(labels from `data/labels`, 1-45 Hz filter, 50 Hz notch, 30 s trim, 2-s epochs
with 1-s step, artifact checks on filtered epochs, 29 primary features,
`label_2class` and `label_3class`). `analysis/manipulation_check.py` runs the
paired H1 tests. `analysis/train_study_model.py` implements the pre-registered
plan: LOSO L2 logistic regression (inner GroupKFold tuning, training-fold-only
imputation/scaling), balanced accuracy with participant-level bootstrap CI,
block-swap permutation test, 3-class multinomial logistic regression,
personalisation, random forest sensitivity, sensitivity analyses, and
G29-based exploratory H5 correlations. Outputs (metrics, predictions, figures,
model, run manifest with hashes and git commit) go to
`artifacts/models/study_v1/`. The live heuristic anxiety score is never used as
a target or feature. Details: `STUDY_MODEL.md`.

## 10) Suggested Poster Summary (One Paragraph)

NeuroDrive uses a web-based, real-time architecture to estimate anxiety from EEG band-power signals. A Flask + Socket.IO backend acquires Muse data over LSL, records raw four-channel EEG, computes a qEEG band-ratio anxiety estimate using Theta/Beta, Alpha/Sum, and fast-wave dominance indicators, and streams live metrics to a browser dashboard and a transparent in-game HUD over City Car Driving 2.0. A session runner waits for the Muse stream, starts the named recording, launches the HUD and the G29 bridge, and stops every process when the researcher clicks Stop NeuroDrive. The HUD provides participant and researcher views while the bridge logs hard braking, steering reversals, throttle lift-off, and 50 Hz controls on the same LSL clock as the EEG. The system also includes simulation mode for reliable testing and demonstrations when a physical headset is unavailable.
