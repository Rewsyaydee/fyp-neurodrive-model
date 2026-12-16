# NeuroDrive

> **FYP2 start here:** see [`FYP2_START_HERE.md`](FYP2_START_HERE.md), the
> [`study/`](study/README.md) pack, and the
> [`docs/paper/`](docs/paper/README.md) IEEE draft.
>
> **Documentation status:** the running system now uses City Car Driving 2.0.
> The study protocol (`study/`) and IEEE draft (`docs/paper/`) still mention
> MetaDrive and must be updated before data collection or submission.

NeuroDrive is a final year project for real-time EEG-based anxiety monitoring.
It reads Muse headset data through an LSL stream, estimates anxiety from qEEG
band-power ratios, streams live metrics to a browser dashboard, and records raw
EEG, features, event markers, and session metadata for later analysis.

The project can also run without a headset using a simulation mode, which makes
testing and demonstrations possible when Muse hardware or a streaming backend is
not available.

## Current Architecture

NeuroDrive is currently a web-first Flask application.

```text
Muse Headband + muselsl (Muse 2) or OpenMuse (Muse S Athena)
        |
        v
Lab Streaming Layer (pylsl)
        |
        v
app.py / LiveSessionManager (neurodrive/live_session.py)
        |
        +--> raw EEG writer in data/raw/
        +--> qEEG feature extraction (neurodrive/features.py)
        +--> qEEG anxiety estimator in utils/anxiety_calculator.py
        +--> feature + marker writers in data/raw/
        +--> Socket.IO real-time events
                 |
                 +--> Browser dashboard (templates/fypdashboard.html)
                 +--> In-game HUD (templates/hud_overlay.html, /hud)

Logitech G29
        |
        v
tools/game_event_bridge.py
        +--> /api/marker (shared LSL clock)
        +--> data/raw/<session>_game_events.csv
        +--> data/raw/<session>_telemetry.csv

START_NEURODRIVE.bat -> start.py -> tools/session_runner.py
        owns the dashboard, OpenMuse/muselsl, HUD, and bridge
        and stops them all when the dashboard stops
```

### Main Components

- `app.py` - Flask + Socket.IO server and REST API.
- `neurodrive/live_session.py` - continuous session engine: LSL inlet, raw EEG,
  live features, markers, reconnect logic, and metadata.
- `neurodrive/features.py` - per-channel filtering, Welch PSD, relative bands,
  theta/beta, alpha/theta, and frontal alpha asymmetry.
- `START_NEURODRIVE.bat` - one-click Windows launcher for Muse 2 (muselsl), Muse S Athena (OpenMuse), demo mode, and the review dashboard. It installs the HUD dependencies too.
- `start.py` - interactive launcher: session ID, headset choice, review option, and the expected workflow.
- `START_REVIEW.bat` - opens the review dashboard directly without a headset.
- `tools/session_runner.py` - one owner for the dashboard, HUD, event bridge, and OpenMuse/muselsl; cleans everything up when the dashboard stops and offers the session review.
- `tools/start_muselsl.py` - stream preflight for Muse 2; calls the shared runner.
- `tools/start_stream.py` - stream preflight for Muse S Athena; calls the shared runner.
- `tools/hud_overlay.py` + `templates/hud_overlay.html` - transparent, click-through game HUD with CALM/STRESS/BASELINE segment hotkeys.
- `tools/game_event_bridge.py` - G29 hard-brake/steering/lift-off events and 50 Hz control logging.
- `tools/review_app.py` + `templates/review_*.html` + `review_assets/` - standalone Session Library & Review dashboard on port `8000`: timeline, labels, questionnaires, compare, model results, export/training jobs. Plotly is vendored locally.
- `neurodrive/session_catalog.py` - session discovery, auto-segments, label/alias sidecars, quality flags, manifest, and timeline payload.
- `neurodrive/questionnaires.py` - STAI-6, SAM, NASA-TLX, SSQ-style and post-condition scoring.
- `analysis/export_study_dataset.py` - Ready sessions -> frozen `data/processed/study_v1/` dataset + manifest.
- `analysis/manipulation_check.py` - H1 manipulation check (STAI-6, SAM arousal/valence, supporting measures).
- `analysis/train_study_model.py` - pre-registered LOSO model, CI, permutation test, secondary analyses, figures.
- `run.py` - quick launcher for the real headset server on port `5000`.
- `withouttheadband.py` - simulation server on port `5001`.
- `utils/anxiety_calculator.py` - qEEG band-ratio anxiety estimate logic.
- `templates/fypdashboard.html` - active live dashboard with session naming,
  Start/End markers, reconnect status, live trend, and the Stop NeuroDrive action.
- `templates/fypdashboard_legacy.html` - previous dashboard used by simulation mode.
- `static.py` - routes for serving CSV data and artifact files.
- `config/` - `hud.json` (layout, hotkeys), `game_events.json` (axes, thresholds), `labels.json` (conditions/tags/feelings), `study_model.json` (features, C grid, seeds, bootstrap/permutation settings).
- `data/raw/` - immutable raw EEG, features, markers, game events, telemetry.
- `data/labels/` - researcher labels, questionnaires, aliases (`aliases.json`).
- `data/processed/` - epoch features and the frozen `study_v1/` dataset.
- `data/metadata/` - session manifest and job logs.
- `docs/` - setup guides, architecture notes, HUD/review/study guides, and EEG reference text.
- `artifacts/` - model outputs (`artifacts/models/study_v1/`), reports, and generated assets.
- `archive/` - legacy root files, old docs, backups, and legacy models/trainer kept for reference.

## Anxiety Estimation

The runtime does not treat an incoming anxiety channel as the final result.
Instead, it calculates a non-clinical heuristic estimate from EEG band powers:

- Theta/Beta ratio
- inverse Alpha/Sum ratio
- fast-wave dominance using beta, or gamma as a proxy when beta is unavailable
- slow-wave contribution from delta and theta

The result includes:

- `anxiety` score from `0` to `100`
- `anxiety_label`: `low`, `medium`, `high`, or `no signal`
- `anxiety_method`
- diagnostic ratios saved to CSV

Important: this is a research-aligned demo estimate, not a clinically validated
diagnostic model. Clinical-grade classification would require validated
preprocessing, artifact rejection, PSD extraction, and labelled psychological
ground truth.

## Requirements

On Python 3.12, install the full stack (including muselsl for Muse 2):

```bash
pip install -r requirements.txt
```

OpenMuse requires Python 3.12 or newer.

On Python 3.13/3.14, the full `requirements.txt` cannot be installed because
its pinned versions (for example `numpy==1.26.4`) have no wheels for those
versions. Use the Athena-only file instead:

```bash
pip install -r requirements-athena.txt
```

For Muse S Athena, install OpenMuse separately (required for both cases):

```bash
pip install https://github.com/DominiqueMakowski/OpenMuse/zipball/main
```

The in-game HUD needs PySide6 and pygame. The one-click launcher installs the
`requirements-overlay.txt` set automatically. For a manual environment:

```bash
pip install -r requirements-overlay.txt
```

The review dashboard and study model use packages already in `requirements.txt`
(Flask, pandas, numpy, scipy, scikit-learn, matplotlib). Plotly is vendored in
`review_assets/plotly.min.js`, so the review dashboard works offline.

The Muse headset should be on, nearby, and not paired through Windows Bluetooth
settings. Run only one backend at a time (`muselsl` or `OpenMuse`).

On Windows, OpenMuse is installed into the per-user Python `Scripts` folder,
which is not on `PATH` by default. `start.py` and `tools/start_stream.py` now
look there automatically. If you run OpenMuse manually, either add
`%APPDATA%\Python\Python3XX\Scripts` to `PATH` or call the executable with its
full path.

## Running The Project

### One-Click Launcher (Windows)

Double-click `START_NEURODRIVE.bat` in the project root. On the first run it:

1. Finds Python 3.12+ (or downloads and installs Python 3.12.10 for the
   current user).
2. Creates a project-local `.venv`.
3. Installs the full requirements on Python 3.12 (Muse 2 + Athena), or the
   Athena-only set on Python 3.13/3.14.
4. Installs the tested OpenMuse 0.1.8 build from GitHub.
5. Installs the HUD dependencies from `requirements-overlay.txt` (PySide6 and
   pygame) if they are missing.
6. Starts `start.py`, which asks for the session ID and the headset choice.

Internet access is required on the first run. Later runs reuse `.venv` and do
not download anything again. The `.venv` is machine-specific and can be large
(about 500 MB); when copying the project to another PC, you can delete `.venv`
first to keep the copy small. The launcher detects a broken/missing environment
and rebuilds it automatically.

If Python cannot be installed automatically or the network is unavailable, the
launcher prints the manual download link and tries an existing system Python as
a fallback. It cannot guarantee success on a machine with no internet access,
no permission to install software, or no writable disk space.

After setup, the same menu as `start.py` appears:

- `1` - Muse 2 / legacy Muse via muselsl (recommended for `Muse-2474`).
- `2` - Muse S Athena via OpenMuse.
- `3` - simulation mode without a headband.
- `4` - review recorded sessions (Session Library, no headset needed).
- `5` - exit.

The launcher is local process automation only. It is not a CI/CD pipeline and
does not build, test, or deploy code to a remote service.

### Manual Launcher

After the one-click launcher has created `.venv`, use that environment:

```powershell
.\.venv\Scripts\python.exe start.py
```

Choose the same options: `1` muselsl, `2` OpenMuse, `3` simulation, `4` exit.

To use OpenMuse from a custom location, set `NEURODRIVE_OPENMUSE` to the full
path of `OpenMuse.exe`. The one-click launcher sets this automatically.

### Using the live dashboard + game HUD

1. Start `START_NEURODRIVE.bat` and choose the Muse S Athena option (or Muse 2
   for a legacy Muse).
2. Enter the session ID (for example `P01_S01`); press Enter to use a timestamp.
3. Turn on the headset and press Enter. The launcher waits for
   `Muse stream detected`, starts the session automatically, and then starts the
   HUD and G29 bridge.
4. The dashboard opens automatically when the EEG stream connects and switches
   to the **semi-autonomous protocol view**: a 10-second `CONNECTED_BUFFER`
   countdown, then the eye-closed/open and emotion stages (HAPPY / CALM / SAD /
   FEAR videos) advance on their own, pausing at the two manual simulator setup
   gates where you click **Start Scenario 1** and **Start Scenario 2**. The view
   shows the huge prompt, stage timer, and a live 4-channel EEG graph; the HUD
   overlay mirrors the prompts in a large dark layer with TTS announcements.
   After `EYE_OPEN_POST`, the session is saved automatically at `COMPLETED`
   (THANK YOU screen). See [`docs/PROTOCOL.md`](docs/PROTOCOL.md) and edit all
   timings/prompts in `config/protocol.json`.
   Click **Details** in the top bar for the original detailed panels; the choice
   is remembered in the browser. Launch City Car Driving 2.0 in **Borderless
   Windowed** mode; the HUD sits on top and ignores mouse input.
5. Press **Start Segment** when the driving block begins and **End Segment**
   when it ends. Recording continues between segments.
6. Press **End Session** to save and keep the dashboard open for the next
   participant, or **Stop NeuroDrive** to save and stop the dashboard, HUD,
   bridge, and OpenMuse. The game is never closed by NeuroDrive.
7. Use **Download ZIP** to collect the raw EEG, features, markers, game events,
   and telemetry.
8. Review the session with `START_REVIEW.bat` (or launcher option `4`): label
   the segments, complete the questionnaires, export the dataset, and run the
   pre-registered model analysis.

HUD hotkeys (global, work while the game has focus):

| Hotkey | Action |
| --- | --- |
| `Ctrl+Alt+1` | Participant HUD |
| `Ctrl+Alt+2` | Researcher panel |
| `Ctrl+Alt+3` | Hide HUD (recording continues) |
| `Ctrl+Alt+C` | Start / end CALM segment |
| `Ctrl+Alt+X` | Start / end STRESS segment |
| `Ctrl+Alt+B` | Start / end BASELINE segment |
| `Ctrl+Alt+S` | Start / end segment (`CALM` default) |
| `Ctrl+Alt+M` | Custom marker |

The HUD is a separate transparent window; the game files are not modified. See
[`docs/HUD_OVERLAY.md`](docs/HUD_OVERLAY.md) for setup, troubleshooting, and the
research-validity note.

The dashboard reconnects automatically if Bluetooth or OpenMuse drops. A lost
stream does not end the session. For Muse S Athena the launcher scans for the
headset over Bluetooth, streams EEG only, and restarts OpenMuse if it exits or
stalls; use the **Reconnect Muse** button in the dashboard top bar or run
`python tools/check_muse_athena.py --doctor` to diagnose drops. See
[`docs/ATHENA_CONNECTION.md`](docs/ATHENA_CONNECTION.md).

### Review dashboard, labels and study model

After **Stop NeuroDrive**, open the review dashboard with `START_REVIEW.bat`
(or `START_NEURODRIVE.bat` -> `4`). It runs on `http://127.0.0.1:8000` and needs
no Muse, OpenMuse, or game.

The review dashboard also opens in a **simple one-screen view** with larger type and no page scroll; click **Details** in the top bar for the original full-length pages (remembered per browser). In simple mode:

1. **Library** - big session cards (8 per page, filters/search) with status, quality, conditions, tags, and flags. Legacy demo data is excluded. **Study pipeline** opens as a slide-over drawer.
2. **Session Review** - full-height timeline on the left; right panel tabs for **Segments**, **Questionnaires**, **Session labels**, and **Stats & guide**. Label each segment with protocol condition + scenario tags + self-report feeling. EEG anxiety stays an outcome, never a label.
3. **Save labels** - writes `data/labels/<session>.json`; raw files stay untouched. A session becomes **Ready** when it has valid CALM and STRESS segments (>= 5 min each), quality >= 70% and the required post-calm/post-stress STAI-6 and SAM forms.
4. **Study pipeline** - *Export training dataset* writes `data/processed/study_v1/` (`dataset.csv`, `questionnaires.csv`, `driving_metrics.csv`, `manifest.json`); *Run study analysis* writes `artifacts/models/study_v1/` and fills the **Model Results** page.
5. **Compare** - tabbed one-screen views (Paired anxiety | Self-report vs EEG | Quality | Table) for Ready sessions only.
6. **Model Results** - big headline metric tiles plus tabs (Primary | Manipulation | Per-participant | Secondary | Sensitivity | Exclusions | Run details) after the study analysis has run.

Labels are sidecars; raw recordings are never edited. The dashboard shows
pseudonymous aliases (`P01`, `P02`, ...); the raw-name mapping stays in
`data/labels/aliases.json` and is never included in exported datasets. See
[`docs/REVIEW_DASHBOARD.md`](docs/REVIEW_DASHBOARD.md) and
[`docs/STUDY_MODEL.md`](docs/STUDY_MODEL.md).

### Muse 2 / Legacy Muse (muselsl)

The one-click launcher uses the known MAC `00:55:DA:B8:24:74` for `Muse-2474`
by default. To target a different headset, set `NEURODRIVE_MUSE_ADDRESS` or
clear it and use `NEURODRIVE_MUSE_NAME`.

1. Confirm the device name or MAC address:

```bash
muselsl list
```

2. Start the stream using the exact device name:

```bash
muselsl stream --name Muse-2474 --model legacy
```

If the name is not found, use the MAC address from `muselsl list`:

```bash
muselsl stream --address 00:55:DA:B8:24:74 --model legacy
```

3. In another terminal, start the dashboard:

```bash
python app.py
```

Dashboard URL:

```text
http://localhost:5000
```

### Muse S Athena (OpenMuse)

If OpenMuse is already streaming LSL data:

```bash
python run.py
```

or:

```bash
python app.py
```

The dashboard uses the same URL: `http://localhost:5000`.

### Simulation Mode

```bash
python withouttheadband.py
```

Dashboard URL:

```text
http://localhost:5001
```

Simulation mode generates synthetic delta, theta, alpha, beta, gamma, and heart
rate values, then passes them through the same anxiety estimator used by the
real streaming path.

## API Endpoints

The live dashboard exposes:

- `GET /` - dashboard page
- `GET /hud` - compact HUD page used by the overlay
- `GET /api/state` - full session, stream, marker, and latest-feature state
- `GET /api/stream/probe` - check for an advertising EEG stream without starting a session
- `GET /api/protocol/config` - central protocol configuration for UI preloading
- `POST /api/protocol/start-scenario` - resume from the manual simulator setup pause (`{"gate": "SIMULATOR_SETUP_1"}`)
- `POST /api/protocol/pause` / `resume` - freeze or continue the current timed stage from its exact remaining time
- `POST /api/protocol/next-stage` - immediately advance to the next protocol stage
- `POST /api/protocol/exit` - stop the protocol, finalize/save the session, and return to the normal dashboard
- `GET /api/eeg/recent?seconds=10` - recent raw EEG samples for the 4-channel graph (live via Socket.IO `eeg_chunk`)
- `GET /api/muse/status` - Muse/OpenMuse supervisor state (streaming, reconnecting, waiting, drops, last error)
- `POST /api/muse/reconnect` - request an immediate OpenMuse reconnect from the supervisor
- `POST /api/session/start` - start a named session
- `POST /api/session/end` - save and close the current session
- `POST /api/session/close` - save the session and stop the dashboard server
- `POST /api/segment/start` - write a condition start marker
- `POST /api/segment/end` - write a condition end marker
- `POST /api/marker` - write a custom marker
- `GET /api/sessions` - list saved sessions
- `GET /api/session/<id>` - session metadata
- `GET /api/session/<id>/download` - download all session files as a ZIP
- `GET /api/status` - compatibility status payload
- `GET /data/<filename>` - download a raw CSV file
- `GET /artifacts/<path>` - serve generated artifact files

Socket.IO events:

- `state_update` - session, stream, marker, and count state
- `metrics_update` - live band power, ratios, anxiety, and signal quality
- `marker_update` - a marker was written
- `connected` - emitted when a dashboard client connects

The separate review dashboard (`tools/review_app.py`, port `8000`) exposes:
`GET /api/sessions`, `GET /api/session/<id>`, `POST /api/session/<id>/labels`,
`GET /api/compare`, `GET /api/results`, `POST /api/jobs/export`,
`POST /api/jobs/train`, and `GET /api/jobs/<id>`.

## Session Data

The live dashboard writes one continuous session to `data/raw/`:

```text
data/raw/<session_id>_eeg_raw.csv   (includes segment_label, stage_index per row)
data/raw/<session_id>_features.csv
data/raw/<session_id>_markers.csv   (PROTOCOL_*_START/_END transitions + CALM/STRESS driving markers)
data/raw/<session_id>_session.json  (includes protocol transitions/summary)
data/raw/<session_id>_game_events.csv
data/raw/<session_id>_telemetry.csv
```

The launcher also writes `<session>_game_events.csv` (hard braking, steering
reversals, throttle lift-off on the LSL marker clock) and
`<session>_telemetry.csv` (continuous G29 controls at 50 Hz). Do not run
`tools/g29_logger.py` at the same time as the bridge; both open the wheel.

`Start Segment` / `End Segment` do not close the EEG file. They write
`CALM_START`, `CALM_END`, `STRESS_START`, `STRESS_END`, `BASELINE_START`,
`PRACTICE_START`, or `SEGMENT_START` markers to `_markers.csv` and the LSL
marker stream. `End Session` finalizes the files while keeping the dashboard
open for the next participant. `Stop NeuroDrive` finalizes the session and
stops the server, HUD, game bridge, and OpenMuse.

The dashboard starts even when the Muse is off, waits for OpenMuse, and
reconnects automatically after a Bluetooth or OpenMuse interruption. Raw and
feature files are flushed every second, so a forced close loses at most about
one second of data.

Simulation mode still writes its legacy `data/neurodrive_simulation_*.csv`
files and uses the preserved legacy dashboard.

Review sidecars and derived outputs (raw files are never edited):

```text
data/labels/aliases.json          # private raw session -> pseudonymous alias (P01...)
data/labels/<session>.json        # researcher segments, tags, feelings, questionnaires, notes
data/processed/<session>_features.csv
data/processed/study_v1/dataset.csv            # one row per 2-s epoch, 29 features + labels
data/processed/study_v1/questionnaires.csv
data/processed/study_v1/driving_metrics.csv
data/processed/study_v1/manifest.json          # hashes, counts, exclusions, settings
data/metadata/session_manifest.csv|json
artifacts/models/study_v1/                     # metrics.json, predictions, figures, model
```

The exported dataset uses aliases only; participant names never appear in it.
The legacy `data/sessions.db` and `data/neurodrive_session_*.csv` files are
demo/test data and are excluded from the library, export, and training.

## Testing And Diagnostics

Run the test suite:

```powershell
python -m unittest discover -s tests -v
```

Check whether `pylsl` can be imported:

```powershell
python tools\diagnostics\check_pylsl.py
```

Check the wheel axes and exercise the bridge without a headset:

```powershell
python tools\game_event_bridge.py --list
python tools\game_event_bridge.py --simulate --no-api --duration 10
```

Test the HUD page while the dashboard is running:

```powershell
python tools\hud_overlay.py --selftest-seconds 3
```

Start only the muselsl / OpenMuse helper (without the one-click launcher):

```powershell
python tools\start_muselsl.py
python tools\start_stream.py
```

Open the review dashboard directly:

```powershell
python tools\review_app.py
```

Export the study dataset and run the pre-registered analysis headlessly:

```powershell
python analysis\export_study_dataset.py
python analysis\manipulation_check.py
python analysis\train_study_model.py
python analysis\train_study_model.py --permutations 200 --no-rf   # faster draft run
```

## Additional Assets

The repository also keeps older assets for reference:

- `docs/VIVA_DEFENSE_PREP.md` - viva and presentation notes.
- `archive/legacy/train_anxiety_model.py` - old demo trainer (heuristic-anxiety target, random row split); not used for the study.
- `archive/legacy_models/` - legacy model files and metrics from the old ML variant.
- `references/`, `reports/` - reference papers and generated reports.
- `archive/legacy/` - old root-level copies (`anxiety_calculator.py`,
  `fypdashboard.html`, root `start_stream.py`, `index.html`, the old streaming
  smoke test, and the duplicate IEEE template).
- `archive/old_docs/`, `archive/backups/`, `archive/guides/` - historical
  versions kept for reference.

The active application uses `app.py`, `templates/`, `tools/`, `neurodrive/`,
`utils/`, `analysis/`, `review_assets/`, and `config/`.

## Notes For Developers

- The active live-session engine is `neurodrive/live_session.py`. It owns the LSL
  inlet, raw EEG writer, feature writer, marker outlet, reconnect loop, and
  session metadata.
- The dashboard server starts without a Muse connection. The LSL worker waits
  and reconnects; a lost stream does not close the session.
- Live features use `neurodrive/features.py` with a two-second rolling window,
  per-channel filtering, Welch PSD, relative band power, TBR, alpha/sum, and
  frontal alpha asymmetry. Display updates are throttled; raw EEG still records
  at the Muse rate.
- `app.py` discovers Muse-like streams by name/type or EEG streams with at least
  four channels. Channels are mapped by label to `AF7`, `AF8`, `TP9`, `TP10`.
- `tools/session_runner.py` owns the dashboard, HUD, bridge, and stream. Use it
  (or `START_NEURODRIVE.bat`) so **Stop NeuroDrive** closes every child process.
- `/hud` renders the compact overlay page. The HUD reads the same Socket.IO
  events as the dashboard and never modifies the game.
- `tools/game_event_bridge.py` posts event markers on the server LSL clock and
  writes continuous controls to `<session>_telemetry.csv`. It requires pygame.
- `tools/review_app.py` is a separate local app on `127.0.0.1:8000`. It reads
  `data/raw`, `data/labels`, `data/processed`, and `artifacts/models/study_v1`;
  it never modifies raw files. Label edits go to `data/labels/<session>.json`.
- `neurodrive/session_catalog.py` builds the manifest, auto-segments from
  `CALM_START`/`STRESS_START` markers, and flags unclosed sessions/segments,
  low quality, short conditions, and missing questionnaires.
- `analysis/build_features.py` supports label-JSON segments as well as markers;
  artifact checks run on the 1-45 Hz filtered epoch (pre-registered order), which
  removes the large DC offset in the Muse recordings. 3-class labels are
  `CALM`, `STRESS_MODERATE` (first minute), `STRESS_HIGH`.
- `analysis/train_study_model.py` implements the pre-registered LOSO pipeline
  (primary logistic regression, inner GroupKFold tuning, bootstrap CI,
  block-swap permutation, 3-class, personalisation, random forest sensitivity,
  driving correlations). The old `train_anxiety_model.py` is archived and must
  not be used for the study (heuristic-anxiety target, random row split).
- The live `anxiety` / `anxiety_label` values are a heuristic outcome for the
  dashboard and timeline; they are never model inputs or training labels.
- Heart rate stays unavailable unless a PPG/heart-rate stream is added. The
  current dashboard reports it as `N/A` rather than showing a false `0 BPM`.
- Muselsl defaults to `Muse-2474` at MAC `00:55:DA:B8:24:74` with `--model legacy`; override with `NEURODRIVE_MUSE_NAME`, `NEURODRIVE_MUSE_ADDRESS`, or `NEURODRIVE_MUSELSL_MODEL`. Set `NEURODRIVE_MUSE_ADDRESS=` (empty) to connect by name instead.
- OpenMuse uses `NEURODRIVE_ATHENA_ADDRESS`, defaulting to the Athena MAC in `tools/start_stream.py`. Connection tuning: `NEURODRIVE_ATHENA_SENSORS` (default `EEG`), `NEURODRIVE_ATHENA_SCAN`, `NEURODRIVE_ATHENA_AUTO_ADDRESS`, `NEURODRIVE_ATHENA_CONNECT_TIMEOUT`, `NEURODRIVE_ATHENA_STALE_TIMEOUT`; see `docs/ATHENA_CONNECTION.md`.
- The Flask route `/` renders `templates/fypdashboard.html`. The previous
  dashboard is preserved as `templates/fypdashboard_legacy.html` for
  `withouttheadband.py` simulation mode.
- `index.html` is archived under `archive/legacy/`. It is an alternate
  standalone interface that expects a Qt WebChannel bridge, so it is not the
  primary Flask dashboard.
- Older PyQt/backed-up versions are stored in `archive/backups/` and should not
  be treated as the active architecture.
