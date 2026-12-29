<div align="center">

# 🧠 NeuroDrive

### Real-time EEG anxiety monitoring for driving-simulator research

**Muse headset → live qEEG dashboard → guided City Car Driving 2.0 session → labelled study dataset → pre-registered LOSO model**

![Python](https://img.shields.io/badge/Python-3.12%2B-3776AB?logo=python&logoColor=white)
![Flask + Socket.IO](https://img.shields.io/badge/Flask-Socket.IO-000000?logo=flask&logoColor=white)
![Muse S Athena](https://img.shields.io/badge/EEG-Muse%20S%20Athena-ff69b4)
![City Car Driving 2.0](https://img.shields.io/badge/Simulator-City%20Car%20Driving%202.0-2ea043)
![Tests](https://img.shields.io/badge/tests-176%20passing-2ea043)

**Final Year Project · IIUM Computer Science (Data Science)**

**Authors**
RUSYAIDI BIN MOHD HUSNI · 2310491  
MUHAMAD IMRAN HUSAINI BIN MUNSHI · 2314889

**Supervisor:** DR DINI OKTARINA DWI HANDAYANI

</div>

> **FYP2 start here:** [`FYP2_START_HERE.md`](FYP2_START_HERE.md) · [`study/`](study/README.md) study pack · [`docs/paper/`](docs/paper/README.md) IEEE draft.
>
> **Simulator note:** the running system uses **City Car Driving 2.0**. Some historical MetaDrive references remain in `study/` and `docs/paper/` — align them before data collection/submission.

**Quick links:** [Quick Start](#quick-start) · [How It Works](#how-it-works) · [Protocol](#the-participant-session) · [Review & Study Model](#review-dashboard--study-pipeline) · [Data & Files](#data--files) · [Documentation](#documentation-map)

---

## What Is NeuroDrive?

NeuroDrive is a final-year project for **real-time EEG-based anxiety monitoring**. It reads Muse headset data through Lab Streaming Layer (LSL), estimates a non-clinical anxiety signal from qEEG band-power ratios, streams live metrics to a browser dashboard, and records raw EEG, features, markers, simulator events, and session metadata for research.

It can run with a real headset (Muse S Athena via OpenMuse, or Muse 2 / original Muse S via muselsl) or without hardware using **simulation mode** for demos and testing.

| Layer | What NeuroDrive does |
|---|---|
| 🎧 **Sense** | Reads 4-channel EEG (`AF7`, `AF8`, `TP9`, `TP10`), reconnects automatically, and shows signal quality live |
| 🧮 **Understand** | Computes qEEG band powers, ratios, and a 0–100 non-clinical anxiety estimate |
| 🎬 **Guide** | Runs a semi-autonomous protocol with prompts, emotion videos, original stereo audio, TTS, timers, and two manual driving-scenario gates |
| 🚗 **Drive** | Logs Logitech G29 controls and driving events while a compact HUD floats over City Car Driving 2.0 |
| 📝 **Review** | Labels sessions, completes questionnaires, compares Ready sessions, exports the frozen dataset, and runs the study analysis |
| 📈 **Learn** | Evaluates a pre-registered LOSO calm-vs-stress model with participant-level validation |

### ✨ What’s new in this build

- ⏱️ **Ten 10-second spoken inter-stage buffers** — one after every timed data-collection stage. Each buffer speaks “Ten-second buffer. Please remain still.” and has its own timer, CSV label (`INTER_STAGE_BUFFER`), stage index, and transition markers.
- 🗣️ **Natural neural TTS cues** — pre-generated 48 kHz stereo WAV cues (`static/protocol/tts/`) are played by the server-side audio player, with Windows SAPI as the fallback if a cue is missing or unplayable.
- 🎧 **Original stereo stage audio** — played by one server-side player (`neurodrive/audio.py`) while videos remain visually muted to prevent double/blocked audio.
- ⚡ **Smoother protocol flow** — local vendored Socket.IO client with HTTP polling fallback, reused/preloaded stage videos, throttled EEG/trend drawing, and locally interpolated timers reduce lag across the dashboard, HUD, and overlays.
- 🎯 **Quality-aware live anxiety heuristic** — uses the median across clean channels, smooths over recent valid epochs, exposes `anxiety_reliable` / `clean_channel_count`, and the dashboard/HUD suppress or warn on low-confidence scores when fewer than two channels are clean. This is a heuristic robustness change, not a trained/validated model.
- 🩺 **Device-specific signal collection profiles** — Muse 2 / original Muse S (option `1`) keeps the strict 5 s all-4-channel preflight gate. Muse S Athena (option `2`) uses the legacy less-strict profile: starts when the EEG stream connects and treats an epoch as usable with at least 3 of 4 channels clean. 50 Hz/clipping warnings remain non-blocking for both.
- 📝 **Timed questionnaires in the live session** — pre-session Form A, baseline (STAI-6 + SAM + short simulator-discomfort checklist), post-stress/post-calm forms right after each drive, and post-session forms are prompted as gates in the protocol. Submission or explicit skip-with-reason is logged, and Review shows a guided chronological wizard with sliders and timing status.
- 👁️ **60-second eye baselines** — all four eye-closed/open blocks are 60 s; every other original duration is unchanged.
- 🪟 **Compact in-game HUD** — top-center prompt banner, mini HUD, and a clickable bottom control bar with Pause/Play, Next Stage, Start Scenario, Hide HUD, and Exit.
- 🏷️ **Actual session names in Review** — Library, Session Review, and Compare show saved names such as `mainmin`, while exports keep pseudonymous aliases (`P01`, `P02`, ...).
- ✅ **176 passing tests** — protocol timing/buffers, questionnaire gates/scoring, audio/TTS cues, signal gate/profiles, artifact checks, 50 Hz/clipping diagnostics, external EEG ingestion/audit, 4-channel emotion-classifier feature helpers, CSV alignment, review catalog, HUD tools, Muse device selection/auto-discovery, and study model tests.

---

## Quick Start

| I want to… | Do this | Notes |
|---|---|---|
| 🎥 **Record a participant** | Double-click **`START_NEURODRIVE.bat`** | One-click Windows launcher; choose Muse S Athena (OpenMuse) or Muse 2 / original Muse S (muselsl) |
| 📚 **Review saved sessions** | Double-click **`START_REVIEW.bat`** | Runs at `http://127.0.0.1:8000`; no headset or game needed |
| 🧪 **Try without hardware** | `START_NEURODRIVE.bat` → option `3` | Simulation uses the legacy dashboard/API on port `5001` |
| ✅ **Run the tests** | `.venv\Scripts\python.exe -m unittest discover -s tests` | Current suite: **176 tests** |

### 🚀 One-click Windows launcher

Double-click **`START_NEURODRIVE.bat`** in the project root. On first run it:

1. Finds Python 3.12+ (or downloads and installs Python 3.12.10 for the current user).
2. Creates a project-local `.venv`.
3. Installs full requirements on Python 3.12 (Muse 2 / original Muse S + Athena), or the Athena-only set on Python 3.13/3.14.
4. Installs the tested OpenMuse 0.1.8 build from GitHub.
5. Installs HUD dependencies (`PySide6`, `pygame`) from `requirements-overlay.txt` if missing.
6. Starts `start.py`, which asks for the session ID and headset choice.

> Internet access is required on the first run. Later runs reuse `.venv`. The `.venv` is machine-specific and can be large (~500 MB); delete it before copying the project to another PC. The launcher detects a broken environment and rebuilds it automatically.
>
> If automatic setup cannot run, the launcher prints the manual download link and tries an existing system Python as a fallback.

**Launcher menu:**

- `1` — Muse 2 / original Muse S via muselsl (auto-detects `MuseS-XXXX`; remembers the selected headset)
- `2` — Muse S Athena (Gen 3) via OpenMuse
- `3` — simulation mode without a headband
- `4` — review recorded sessions (Session Library, no headset needed)
- `5` — exit

The launcher is local process automation only. It is not a CI/CD pipeline and does not build, test, or deploy to a remote service.

### 🛠️ Manual launcher & requirements

After the one-click launcher has created `.venv`, start manually with:

```powershell
.\.venv\Scripts\python.exe start.py
```

**Environment requirements**

| Python | Install |
|---|---|
| 3.12 | `pip install -r requirements.txt` (full Muse 2 + Athena stack) |
| 3.13 / 3.14 | `pip install -r requirements-athena.txt` (Athena-only; pinned full requirements such as `numpy==1.26.4` have no wheels here) |

For Muse S Athena, install OpenMuse separately:

```bash
pip install https://github.com/DominiqueMakowski/OpenMuse/zipball/main
```

HUD dependencies (installed automatically by the one-click launcher):

```bash
pip install -r requirements-overlay.txt
```

The review dashboard and study model use packages already in `requirements.txt` (Flask, pandas, numpy, scipy, scikit-learn, matplotlib). Plotly is vendored in `review_assets/plotly.min.js`, so Review works offline.

Protocol TTS cues are pre-generated and committed under `static/protocol/tts/`, so no extra runtime package is needed. To regenerate cues with another neural voice, optionally install `edge-tts`:

```bash
pip install edge-tts
python tools/generate_tts_assets.py --voice en-GB-SoniaNeural
```

The Socket.IO browser client is vendored at `static/vendor/socket.io.min.js`; dashboards and overlays do not need a CDN.

> **Muse tip:** keep the headset on and nearby, and **not paired in Windows Bluetooth settings**. Run only one backend at a time (`muselsl` or `OpenMuse`).
>
> On Windows, OpenMuse installs into `%APPDATA%\Python\Python3XX\Scripts`, which is not on `PATH` by default. `start.py` and `tools/start_stream.py` check there automatically. To use a custom location, set `NEURODRIVE_OPENMUSE` to the full path of `OpenMuse.exe`.

---

## How It Works

NeuroDrive is a web-first Flask application with one live-session engine, one central protocol state machine, and two local dashboards (live + review).

```text
Muse S Athena (OpenMuse)  /  Muse 2 & original Muse S (muselsl)
                    │  LSL via pylsl
                    ▼
      LiveSessionManager  (neurodrive/live_session.py)
        ├─ raw EEG + qEEG features + markers + session JSON  →  data/raw/
        ├─ ProtocolStateMachine (config/protocol.json)
        │    └─ timers · prompts · media · TTS · buffers · study markers
        ├─ StageAudioPlayer (neurodrive/audio.py, server-side stereo audio)
        └─ Socket.IO real-time events
             ├─► Browser dashboard (templates/fypdashboard.html)
             ├─► Compact stage banner (/stage-overlay) + HUD (/hud)
             └─► Flask API (app.py)  ◄── G29 bridge / City Car Driving 2.0

Logitech G29  →  tools/game_event_bridge.py
        ├─ hard-brake / steering / lift-off events  →  <session>_game_events.csv
        └─ continuous controls at 50 Hz              →  <session>_telemetry.csv

START_NEURODRIVE.bat → start.py → tools/session_runner.py
        owns dashboard + HUD + bridge + OpenMuse/muselsl
        stops everything cleanly when NeuroDrive stops; the game stays open

START_REVIEW.bat → tools/review_app.py  (127.0.0.1:8000)
        data/raw + data/labels → frozen dataset → pre-registered LOSO analysis
```

### 🧩 Main pieces

| Component | Superpower |
|---|---|
| `app.py` | Flask + Socket.IO server and live REST API |
| `neurodrive/live_session.py` | Continuous session engine: LSL inlet, EEG writer, features, markers, reconnect loop, metadata |
| `neurodrive/protocol.py` | Exact-deadline protocol state machine with pause/resume/next/exit and manual gates |
| `neurodrive/audio.py` | Single server-side stereo audio player for emotion stages |
| `neurodrive/features.py` | Per-channel filtering, Welch PSD, relative bands, TBR, alpha/sum, frontal alpha asymmetry |
| `neurodrive/session_catalog.py` | Session discovery, auto-segments, labels/aliases, quality flags, manifest, timeline payload |
| `neurodrive/questionnaires.py` | STAI-6, SAM, NASA-TLX, SSQ-style and post-condition scoring |
| `templates/fypdashboard.html` | Live dashboard: protocol view, 4-channel EEG graph, session naming, metrics, details/simple view |
| `templates/hud_overlay.html` + `tools/hud_overlay.py` | Transparent click-through HUD, compact prompt banner, and protocol control bar over City Car Driving 2.0 |
| `tools/game_event_bridge.py` | G29 event detection + 50 Hz control telemetry on the shared LSL clock |
| `tools/session_runner.py` | One owner for dashboard, HUD, event bridge, and OpenMuse/muselsl |
| `tools/review_app.py` + `templates/review_*.html` + `review_assets/` | Standalone Session Library & Review dashboard on port `8000` |
| `analysis/export_study_dataset.py` | Ready sessions → frozen `data/processed/study_v1/` dataset + manifest |
| `analysis/manipulation_check.py` | H1 manipulation check (STAI-6, SAM arousal/valence, supporting measures) |
| `analysis/train_study_model.py` | Pre-registered LOSO model, confidence intervals, permutation test, secondary analyses, figures |

### 🧮 The anxiety estimate

The runtime does **not** treat an incoming anxiety channel as the final answer. It calculates a non-clinical heuristic estimate from EEG band powers:

- Theta/Beta ratio
- Inverse Alpha/Sum ratio
- Fast-wave dominance using beta (or gamma as a proxy when beta is unavailable)
- Slow-wave contribution from delta and theta

Each live feature row reports `anxiety` (`0–100`), `anxiety_label` (`low`, `medium`, `high`, or `no signal`), `anxiety_method`, and diagnostic ratios saved to CSV.

> **Important research note:** this is a research-aligned demo estimate, **not** a clinically validated diagnostic model. The live anxiety value is an outcome shown in the dashboard/timeline — it is **never** a model input or training label. Self-report questionnaires (STAI-6, SAM) are the manipulation check; the ground-truth model labels are the experimental CALM/STRESS driving segments.

---

## The Participant Session

A NeuroDrive session is a guided ride, not a blank recorder.

1. **Name + connect** — enter the session name, turn on the headset, and wait for `Muse stream detected`. Recording starts automatically when the EEG stream connects.
2. **Guided protocol** — the dashboard switches to the dark in-tab **Protocol view** with a huge prompt, stage timer/progress bar, emotion media, setup button, and live 4-channel EEG graph.
3. **Manual simulator gates** — when prompted, configure the scenario in City Car Driving 2.0 and click **Start Scenario 1** or **Start Scenario 2** in the dashboard or HUD control bar.
4. **Auto-save** — after `EYE_OPEN_POST` and its final 10-second buffer, `COMPLETED` writes `SESSION_END`, flushes/closes files, and shows **THANK YOU** with Download ZIP and Open Session Review buttons.
5. **Review** — open Review, check the timeline, label CALM/STRESS and other segments, complete questionnaires, then export/train.

### 🎬 Session timeline

```text
START
  │
  ▼
CONNECTED_BUFFER (10 s)  ← restarts cleanly if the EEG stream drops early
  │
  ▼
Phase A · eyes + emotion slides
  EYE_CLOSED_PRE (60 s) → buffer (10 s)
  → EYE_OPEN_PRE (60 s) → buffer (10 s)
  → HAPPY (60 s)        → buffer (10 s)
  → CALM (60 s)         → buffer (10 s)
  → SAD (60 s)          → buffer (10 s)
  → FEAR (60 s)         → buffer (10 s)
  │
  ▼
⏸ SIMULATOR_SETUP_1   ← manual: configure high traffic + heavy rain, click Start Scenario 1
  │
  ▼
DRIVING_HIGH_TRAFFIC_RAIN (360 s) → buffer (10 s)
  │
  ▼
⏸ SIMULATOR_SETUP_2   ← manual: configure low traffic + clear, click Start Scenario 2
  │
  ▼
DRIVING_LOW_TRAFFIC_CLEAR (360 s) → buffer (10 s)
  │
  ▼
  EYE_CLOSED_POST (60 s) → buffer (10 s)
  → EYE_OPEN_POST (60 s) → buffer (10 s)
  │
  ▼
COMPLETED · auto-save ✅
```

**The buffer rule:** every timed data-collection stage ends with a spoken 10-second `INTER_STAGE_BUFFER` (`kind: inter_stage_buffer`, prompt `BUFFER`). Each buffer announces “Ten-second buffer. Please remain still.”, has no video, and has its own countdown, CSV label, stage index, and markers. There is no extra buffer after `CONNECTED_BUFFER` or immediately after clicking **Start Scenario 1/2**.

- **Exact timers:** transitions use scheduled deadlines, so late scheduler ticks do not accumulate drift.
- **CSV labels stay aligned:** every raw EEG row is labelled from the sample’s own LSL timestamp against stage history; buffer rows never bleed into adjacent stages.
- **Driving study markers:** `DRIVING_HIGH_TRAFFIC_RAIN` emits `STRESS_START/END`; `DRIVING_LOW_TRAFFIC_CLEAR` emits `CALM_START/END`. The driving END marker fires before the following buffer, so buffers never enter driving segments. The emotion `CALM` stage never emits a study `CALM` marker.
- **Original audio:** stereo audio for `HAPPY/CALM/SAD/FEAR` plays through one server-side pygame mixer; videos stay visually muted to avoid double audio or browser autoplay blocks. Audio pauses/resumes with Pause/Play and stops immediately on stage end, Next Stage, Exit, completion, or session stop.
- **TTS:** stage announcements, including every 10-second buffer, play pre-generated neural WAV cues (`Edge TTS`, default `en-US-AriaNeural`) through the server-side cue channel. If a cue file is missing or unplayable, announcements fall back to Windows SAPI (`System.Speech` via PowerShell, no extra pip package). Cues stop on stage changes, Pause, and Exit; the completion cue is allowed to finish. Configure under `tts` (`enabled`, `rate`, `volume`, `voice`) or mute with `NEURODRIVE_TTS=0`. Regenerate cues with `tools/generate_tts_assets.py`.
- **Preflight signal check:** the protocol does not auto-start while electrodes are bad. It records the stream but waits for **5 continuous seconds with all four channels clean** (`signal_check` in `config/protocol.json`). The dashboard/stage banner show `SIGNAL CHECK`, the bad channel names, and progress; a researcher **Start anyway** button (or `POST /api/protocol/start-anyway`) overrides it and logs `SIGNAL_CHECK_OVERRIDE`. Markers: `SIGNAL_CHECK_STARTED`, `SIGNAL_CHECK_PASSED`, `SIGNAL_CHECK_OVERRIDE`.
- **Signal health and labels:** live quality now matches the offline rule (raw rail/flat/NaN + filtered amplitude), and every feature CSV row carries `bad_channels`, `artifact_flag`, `valid_channel_count`, and `bad_reasons`. Review readiness uses the percentage of rows with **all 4 channels clean**. At session end a label draft is saved to `data/labels/<session>.json` if no labels file exists, so segments are not lost; questionnaires still must be completed in Review.
- **Questionnaire timing and gates:** the protocol holds at short questionnaire gates and never skips silently:
  - **Pre-session Form A** before the protocol starts,
  - **Baseline** (STAI-6 + SAM + short simulator discomfort checklist) after the resting eye-baseline stages and before the emotion videos/driving,
  - **Post-stress / post-calm** after the 10 s buffer following each drive (selected from the drive just completed),
  - **Post-session** (short discomfort checklist + Form G) before completion.
  Each gate is saved with `source: "live_gate"`, `administered_at_iso`, and `delay_s`, or explicitly **skipped with a logged reason** (`QUESTIONNAIRE_<TIMEPOINT>_SKIPPED` marker and metadata). Live responses are written directly into `data/labels/<session>.json`; Review shows a guided wizard in actual session order and flags backfilled forms (`source: "review_backfill"`) as timing-not-verified.
- **Questionnaires in Review:** shared sliders/labeled buttons replace tiny numeric controls (STAI-6 labeled 4-point choices, SAM 9-point sliders, NASA-TLX 0–100 sliders with clear performance direction, post-condition/post-session sliders, short discomfort checklist labeled buttons). Added Form A, Form F/G optional open questions, and auto-detected condition order. The 10-item checklist is labelled **“Simulator discomfort checklist (short form)”** and is not presented as the full validated SSQ.

<details>
<summary><b>📋 Full protocol table (24 configured states including COMPLETED)</b></summary>

| # | Stage id | CSV `segment_label` | Duration | Advance |
|---:|---|---|---:|---|
| 0 | `CONNECTED_BUFFER` | `CONNECTED_BUFFER` | 10 s | Auto |
| 1 | `EYE_CLOSED_PRE` | `EYE_CLOSED_PRE` | 60 s | Auto |
| 2 | `BUFFER_AFTER_EYE_CLOSED_PRE` | `INTER_STAGE_BUFFER` | 10 s | Auto |
| 3 | `EYE_OPEN_PRE` | `EYE_OPEN_PRE` | 60 s | Auto |
| 4 | `BUFFER_AFTER_EYE_OPEN_PRE` | `INTER_STAGE_BUFFER` | 10 s | Auto |
| 5 | `HAPPY` | `HAPPY` | 60 s | Auto + video |
| 6 | `BUFFER_AFTER_HAPPY` | `INTER_STAGE_BUFFER` | 10 s | Auto |
| 7 | `CALM` | `CALM` | 60 s | Auto + video |
| 8 | `BUFFER_AFTER_CALM` | `INTER_STAGE_BUFFER` | 10 s | Auto |
| 9 | `SAD` | `SAD` | 60 s | Auto + video |
| 10 | `BUFFER_AFTER_SAD` | `INTER_STAGE_BUFFER` | 10 s | Auto |
| 11 | `FEAR` | `FEAR` | 60 s | Auto + video |
| 12 | `BUFFER_AFTER_FEAR` | `INTER_STAGE_BUFFER` | 10 s | Auto |
| 13 | `SIMULATOR_SETUP_1` | `SIMULATOR_SETUP_PAUSE` | Paused | **Start Scenario 1** button |
| 14 | `DRIVING_HIGH_TRAFFIC_RAIN` | `DRIVING_HIGH_TRAFFIC_RAIN` | 360 s | Auto |
| 15 | `BUFFER_AFTER_DRIVING_HIGH_TRAFFIC_RAIN` | `INTER_STAGE_BUFFER` | 10 s | Auto |
| 16 | `SIMULATOR_SETUP_2` | `SIMULATOR_SETUP_PAUSE` | Paused | **Start Scenario 2** button |
| 17 | `DRIVING_LOW_TRAFFIC_CLEAR` | `DRIVING_LOW_TRAFFIC_CLEAR` | 360 s | Auto |
| 18 | `BUFFER_AFTER_DRIVING_LOW_TRAFFIC_CLEAR` | `INTER_STAGE_BUFFER` | 10 s | Auto |
| 19 | `EYE_CLOSED_POST` | `EYE_CLOSED_POST` | 60 s | Auto |
| 20 | `BUFFER_AFTER_EYE_CLOSED_POST` | `INTER_STAGE_BUFFER` | 10 s | Auto |
| 21 | `EYE_OPEN_POST` | `EYE_OPEN_POST` | 60 s | Auto |
| 22 | `BUFFER_AFTER_EYE_OPEN_POST` | `INTER_STAGE_BUFFER` | 10 s | Auto |
| 23 | `COMPLETED` | — (recording stopped) | — | Auto-finalize |

The former Numerical Stroop stage is not part of this protocol. Every value is editable in `config/protocol.json`; see [`docs/PROTOCOL.md`](docs/PROTOCOL.md).

</details>

### 🎮 Controls & HUD

The dashboard protocol top bar and the floating HUD control bar provide **Pause/Play**, **Next Stage**, **Start Scenario** (when paused at a setup gate), **Hide HUD**, and **Exit**.

- **Pause / Play** — freezes/resumes the timer, video, and original stage audio from the exact remaining time. During a user pause, CSV rows keep the current stage label/index and `PROTOCOL_<STAGE>_PAUSE/RESUME` markers record the interval.
- **Next Stage** — ends the current stage at the click timestamp and starts the next stage with its full timer (including entering the next 10-second buffer).
- **Exit** — confirms, writes an `exit` end transition and `PROTOCOL_EXIT`, saves/finalizes the session, hides the overlay, and returns to the normal dashboard.
- **Hide HUD / dismissal** — **Hide HUD** or `Esc` on the focused control bar hides overlay windows without stopping recording; `Ctrl+Alt+3` toggles hidden/restore; overlay windows auto-dismiss on protocol exit/completion.
- **City Car Driving 2.0** is launched manually by you and is **never closed** by NeuroDrive. Run it in **Borderless Windowed** mode. The HUD is a separate transparent click-through window and never modifies game files.

**HUD hotkeys (global, work while the game has focus):**

| Hotkey | Action |
|---|---|
| `Ctrl+Alt+1` | Participant HUD |
| `Ctrl+Alt+2` | Researcher panel |
| `Ctrl+Alt+3` | Toggle HUD hidden/restore (recording continues) |
| `Ctrl+Alt+C` | Start / end CALM segment |
| `Ctrl+Alt+X` | Start / end STRESS segment |
| `Ctrl+Alt+B` | Start / end BASELINE segment |
| `Ctrl+Alt+S` | Start / end segment (`CALM` default) |
| `Ctrl+Alt+M` | Custom marker |

The HUD is a compact top-center stage banner + mini HUD + bottom-center control bar; the dark full prompt view stays inside the browser tab. See [`docs/HUD_OVERLAY.md`](docs/HUD_OVERLAY.md) for setup, troubleshooting, and research-validity notes.

### 📡 Auto-reconnect

The dashboard starts even when the Muse is off and waits for the stream. A lost stream does **not** end the session or reset timed stage progress; `STREAM_LOST` / `SIGNAL_GAP` markers record what happened. Both launcher paths scan over Bluetooth and restart their backend if it exits or stalls. Muse S Athena streams EEG only by default through OpenMuse; Muse 2 / original Muse S uses muselsl with `--model auto` and saves the discovered address locally.

- Use **Reconnect Muse** in the dashboard top bar for an immediate supervisor reconnect.
- Diagnose drops and 50 Hz/clipping issues with `python tools/check_muse_athena.py --doctor`.
- More detail: [`docs/ATHENA_CONNECTION.md`](docs/ATHENA_CONNECTION.md).

---

## Review Dashboard & Study Pipeline

Open **`START_REVIEW.bat`** (or `START_NEURODRIVE.bat` → `4`). It runs at **`http://127.0.0.1:8000`**, needs no Muse/OpenMuse/game, and only reads saved files. Raw recordings are never modified.

```text
Session Library  →  Session Review  →  Save labels  →  Export dataset  →  Run study analysis  →  Compare / Model Results
```

The review dashboard opens in a **simple one-screen view** (larger type, no page scroll); click **Details** in the top bar for full-length pages. The choice is remembered per browser.

| Page | What you can do |
|---|---|
| 📚 **Session Library** (`/`) | Session cards (8 per page, search/filter), status, quality, conditions, tags, flags, Needs attention queue, Study pipeline drawer |
| 🔍 **Session Review** (`/session/<id>`) | Full-height timeline (anxiety, quality, bands, G29 controls, events), segment editor, questionnaires, session labels, stats/guide |
| ⚖️ **Compare** (`/compare`) | Ready sessions only: paired CALM vs STRESS anxiety, self-report vs EEG change, quality bars, comparison table |
| 📈 **Model Results** (`/results`) | Headline metrics, manipulation check, per-participant results, secondary/sensitivity analyses, exclusions, run details |

**Simple vs details:** simple mode uses big cards and tabbed panels; details mode shows every panel at once. The same toggle appears on the live dashboard.

### ✅ When is a session Ready?

A session becomes **Ready** (eligible for export/analysis) when it has:

- valid **CALM** and **STRESS** segments of at least **5 minutes each**,
- at least **70%** of live feature rows with **all 4 channels clean** (mean quality is shown for reference, not used as the pass rule),
- required **post-calm** and **post-stress STAI-6 + SAM** questionnaires complete,
- no blocking flags (unclosed segments, low quality, short conditions, missing questionnaire),
- not excluded by the researcher.

Statuses: `Ready`, `Needs labels`, `Needs review`, `Incomplete / test`, `Empty`, `Excluded`.

### 🏷️ Session names, aliases & privacy

- **Review UI shows actual saved session names** from each recording (`session.display_name` in `<session>_session.json`, falling back to the raw session id/folder), e.g. `mainmin`, `imranbetul`, `350petang`.
- **Export aliases** (`P01`, `P02`, ...) are assigned chronologically in `data/labels/aliases.json`. They remain editable on Session Review as **Export alias (pseudonymous; used in exports)**.
- **Exports and model outputs contain aliases only** — never `display_name` or raw session names.
- The local manifest (`data/metadata/session_manifest.csv|json`) records both `display_name` and `alias` for the researcher’s local review workflow.
- `data/labels/aliases.json` is private (inside gitignored `data/`) — do not share it. The review app binds to `127.0.0.1` only.
- Raw file names are never modified.

### 🧪 Labels & questionnaires

Each segment carries:

1. **Protocol condition** (ground truth for models): `CALM`, `STRESS`, plus optional `BASELINE`, `BASELINE_EO`, `BASELINE_EC`, `PRACTICE`, `STROOP`, `OTHER`.
2. **Scenario tags** (multi-select): `calm_traffic`, `heavy_traffic`, `traffic_jam`, `rain`, `night`, `highway`, `attention_task`, `eyes_open`, `eyes_closed`, `happy`, `sad`, `fear` (edit in `config/labels.json`).
3. **Self-report feeling** (optional): `calm`, `stressed`, `anxious`, `happy`, `sad`, `fear`, `fatigued`, `focused`, `neutral`.

**Questionnaires:** Baseline, Post-calm, Post-stress, and Post-session tabs with STAI-6, SAM, NASA-TLX, SSQ-style checklist, post-condition and post-session questions. Scores update live and are saved in `data/labels/<session>.json`.

- **STAI-6:** 6 items (1–4); reverse items 1, 4, 5; raw 6–24; normalized = raw × 20 / 6.
- **SAM:** valence and arousal (1–9).
- **NASA-TLX raw:** mean of six 0–100 subscales.
- **SSQ-style:** 10 items (0–3); total 0–30; any item ≥ 2 is flagged.
- Raw responses are stored; scores are always recomputed from raw responses.

### 📦 Study pipeline

Use **Study pipeline** in the Library, or run headlessly:

```powershell
# 1) Export Ready sessions into the frozen dataset
.\.venv\Scripts\python.exe analysis\export_study_dataset.py

# 2) Run the H1 manipulation check
.\.venv\Scripts\python.exe analysis\manipulation_check.py

# 3) Run the pre-registered model analysis (full 1,000 permutations)
.\.venv\Scripts\python.exe analysis\train_study_model.py

# Faster draft run
.\.venv\Scripts\python.exe analysis\train_study_model.py --permutations 200 --no-rf
```

**Pipeline outputs**

- `data/processed/study_v1/`: `dataset.csv` (one row per 2-s epoch, 29 pre-specified features + labels), `questionnaires.csv`, `driving_metrics.csv`, `manifest.json` (hashes, counts, exclusions, settings), and `per_session/<alias>_features.csv`.
- `artifacts/models/study_v1/`: `metrics.json`, predictions, figures, model, manipulation-check summary, and run manifest.

**Pre-registered analysis:** primary LOSO L2 logistic regression (inner GroupKFold tuning; training-fold-only imputation/scaling), balanced accuracy with participant-level bootstrap CI, block-swap permutation test, 3-class model, personalisation, random forest sensitivity, sensitivity analyses, and exploratory G29 driving correlations. Derived labels: `label_2class` (`CALM`/`STRESS`) and `label_3class` (`CALM`, `STRESS_MODERATE` = first 60 s of stress, `STRESS_HIGH` = remaining stress).

> **Research validity:** the live qEEG anxiety estimate is an outcome, never a feature or training label. Self-report is the manipulation check. Only **Ready** sessions are exported; legacy/demo data is excluded. See [`docs/STUDY_MODEL.md`](docs/STUDY_MODEL.md) and [`docs/REVIEW_DASHBOARD.md`](docs/REVIEW_DASHBOARD.md).

<details>
<summary><b>🖥️ Manual launch commands for Muse 2 / original Muse S, Muse S Athena, and Simulation</b></summary>

#### Muse 2 / original Muse S (muselsl)

Option `1` has no hard-coded headset address. It resolves the target from environment variables, then `data/metadata/muse_device.json` (local and git-ignored), then BLE auto-discovery. Newly discovered headsets are saved to that file for the next launch. The protocol defaults to `--model auto`; `--model athena` and `--model legacy` can still be selected explicitly.

```bash
python tools/check_muse_athena.py --scan   # list nearby Muse names and MAC addresses
muselsl list
muselsl stream --address AA:BB:CC:DD:EE:FF --model auto
# or save it once in data/metadata/muse_device.json and use START_NEURODRIVE.bat -> 1
# another terminal:
python app.py
```

If option `2` / OpenMuse logs missing characteristics such as `273e0013-...` or `273e0014-...`, the headset is an original Muse S or Muse 2 rather than an Athena: use option `1` instead. See [`docs/MUSE_CONNECTION.md`](docs/MUSE_CONNECTION.md).

Dashboard: `http://localhost:5000`

#### Muse S Athena (OpenMuse)

If OpenMuse is already streaming LSL data:

```bash
python run.py
# or
python app.py
```

Dashboard: `http://localhost:5000`

Connection tuning variables: `NEURODRIVE_ATHENA_ADDRESS`, `NEURODRIVE_ATHENA_SENSORS` (default `EEG`), `NEURODRIVE_ATHENA_SCAN`, `NEURODRIVE_ATHENA_AUTO_ADDRESS`, `NEURODRIVE_ATHENA_CONNECT_TIMEOUT`, `NEURODRIVE_ATHENA_STALE_TIMEOUT`. See [`docs/ATHENA_CONNECTION.md`](docs/ATHENA_CONNECTION.md).

#### Simulation mode

```bash
python withouttheadband.py
```

Dashboard: `http://localhost:5001`

Simulation generates synthetic delta, theta, alpha, beta, gamma, and heart-rate values through the same anxiety estimator, writes legacy `data/neurodrive_simulation_*.csv` files, and uses the preserved legacy dashboard (`templates/fypdashboard_legacy.html`).

</details>

---

## Data & Files

Raw recordings are immutable. Labels live in sidecars; the review app never edits raw files.

```text
data/
├─ raw/
│  ├─ <session>_eeg_raw.csv      # raw EEG + segment_label + stage_index on every row
│  ├─ <session>_features.csv     # live qEEG features, quality, heuristic anxiety
│  ├─ <session>_markers.csv      # PROTOCOL_* markers (incl. buffers) + CALM/STRESS driving markers
│  ├─ <session>_session.json     # session metadata, display_name, protocol transitions/summary
│  ├─ <session>_game_events.csv  # G29 hard brake / steering reversal / throttle lift-off
│  └─ <session>_telemetry.csv    # continuous G29 controls at 50 Hz
├─ labels/
│  ├─ aliases.json               # private session id -> pseudonymous alias (P01, P02, ...)
│  └─ <session>.json             # researcher segments, tags, feelings, questionnaires, notes
├─ processed/
│  ├─ <session>_features.csv     # optional per-session processed features
│  └─ study_v1/                  # frozen export: dataset.csv, questionnaires.csv, driving_metrics.csv, manifest.json
└─ metadata/
   ├─ session_manifest.csv|json  # local review manifest (display_name + alias + flags/status)
   └─ jobs/                      # review pipeline job logs

artifacts/models/study_v1/       # metrics.json, predictions, figures, model, run manifest
static/protocol/
├─ images/                       # emotion slide JPGs
├─ videos/                       # 60 s WebM videos (visually muted, audio track stripped)
├─ audio/                        # original stereo OGG audio for server-side player
└─ tts/                          # pre-generated neural TTS cue WAV files
static/vendor/
└─ socket.io.min.js              # vendored Socket.IO browser client (no CDN needed)

config/                          # protocol.json, hud.json, game_events.json, labels.json, study_model.json
```

**Good to know**

- The launcher writes `<session>_game_events.csv` and `<session>_telemetry.csv`. Do not run `tools/g29_logger.py` at the same time as the bridge; both open the wheel.
- `Start Segment` / `End Segment` do not close the EEG file; they write `CALM_START/END`, `STRESS_START/END`, `BASELINE_START`, `PRACTICE_START`, or `SEGMENT_START` markers. Manual segment controls are disabled while the autonomous protocol is running.
- Raw and feature files flush every second, so a forced close loses at most ~1 second of data.
- Legacy `data/sessions.db` and `data/neurodrive_session_*.csv` are demo/test data and are excluded from the library, export, and training.
- Legacy files and old models live under `archive/`; active code is `app.py`, `templates/`, `tools/`, `neurodrive/`, `utils/`, `analysis/`, `review_assets/`, and `config/`.
- Emotion assets (`static/protocol/images|videos|audio`) are regenerated from `TarkeezNeuroslide.pptx` with `.venv\Scripts\python.exe tools\extract_protocol_assets.py` (requires ffmpeg; video audio tracks are stripped because the server-side player handles sound).
- Neural TTS cues (`static/protocol/tts/*.wav`) are regenerated with `.venv\Scripts\python.exe tools\generate_tts_assets.py` (requires the optional `edge-tts` package; pre-generated cues are already included).
- Label segment repair and readiness audit: `.venv\Scripts\python.exe tools\repair_label_segments.py` (dry run; add `--apply` to recover segment gaps from real markers) and `.venv\Scripts\python.exe tools\study_readiness_report.py` (writes `reports/study_readiness_report.md` + CSV).

---

## Testing & Diagnostics

```powershell
# Full test suite
.\.venv\Scripts\python.exe -m unittest discover -s tests -v

# pylsl import check
.\.venv\Scripts\python.exe tools\diagnostics\check_pylsl.py

# List / simulate wheel axes without a headset
.\.venv\Scripts\python.exe tools\game_event_bridge.py --list
.\.venv\Scripts\python.exe tools\game_event_bridge.py --simulate --no-api --duration 10

# HUD page self-test while the dashboard is running
.\.venv\Scripts\python.exe tools\hud_overlay.py --selftest-seconds 3

# Start only a stream helper
.\.venv\Scripts\python.exe tools\start_muselsl.py
.\.venv\Scripts\python.exe tools\start_stream.py

# Open the review dashboard directly
.\.venv\Scripts\python.exe tools\review_app.py
```

---

## Documentation Map

| Document | What’s inside |
|---|---|
| [`FYP2_START_HERE.md`](FYP2_START_HERE.md) | FYP2 rescue pack index and paper/study links |
| [`docs/PROTOCOL.md`](docs/PROTOCOL.md) | Full protocol stages, 10 s spoken buffers, CSV labels, markers, controls, audio/TTS |
| [`docs/REVIEW_DASHBOARD.md`](docs/REVIEW_DASHBOARD.md) | Review pages, labels, questionnaires, Ready rules, names/aliases, privacy |
| [`docs/STUDY_MODEL.md`](docs/STUDY_MODEL.md) | Study dataset schema, pre-registered LOSO model, analyses, outputs |
| [`reports/model_comparison_report.md`](reports/model_comparison_report.md) | Head-to-head qEEG / MFCC / wavelet / strict 4-channel comparison (15 sessions) |
| [`reports/qeeg_study_report.md`](reports/qeeg_study_report.md) | Matched AF8+TP9 qEEG band-power baseline study |
| [`reports/mfcc_study_report.md`](reports/mfcc_study_report.md) · [`reports/wavelet_study_report.md`](reports/wavelet_study_report.md) · [`reports/mfcc_study_4ch_report.md`](reports/mfcc_study_4ch_report.md) | Latest emotion-to-driving study reports |
| [`reports/emotion_classifier_report_local_only.md`](reports/emotion_classifier_report_local_only.md) | Local-only 4-channel emotion/anxiety classifier baseline (participant-grouped CV) |
| [`reports/emotion_classifier_report.md`](reports/emotion_classifier_report.md) | Pooled local + external 4-channel emotion/anxiety classifier (external 300 µV relaxed cleaning) |
| [`reports/emotion_classifier_report_ptp100.md`](reports/emotion_classifier_report_ptp100.md) · [`reports/emotion_classifier_report_ptp400.md`](reports/emotion_classifier_report_ptp400.md) | External cleaning sensitivity for the pooled emotion classifier (100 / 400 µV) |
| [`reports/study_readiness_report.md`](reports/study_readiness_report.md) | Current data-readiness and pre-registered eligibility audit |
| [`reports/external_eeg_audit_report.md`](reports/external_eeg_audit_report.md) | Anonymised audit of the external 31-participant EEG dataset (emotion/attention/baseline stages, quality/exclusions) |
| [`reports/external_study_report.md`](reports/external_study_report.md) | External emotion-training and combined-training experiment (strict 100 µV external epoch threshold) |
| [`reports/external_study_report_ptp300.md`](reports/external_study_report_ptp300.md) | Exploratory external qEEG training sensitivity at a 300 µV external threshold |
| [`docs/HUD_OVERLAY.md`](docs/HUD_OVERLAY.md) | City Car Driving 2.0 HUD setup, controls, hotkeys, troubleshooting |
| [`docs/MUSE_CONNECTION.md`](docs/MUSE_CONNECTION.md) | Muse 2 / original Muse S (muselsl) device selection, auto-discovery, troubleshooting |
| [`docs/ATHENA_CONNECTION.md`](docs/ATHENA_CONNECTION.md) | Muse S Athena/OpenMuse connection supervisor, reconnect, doctor |
| [`docs/guides/SETUP.md`](docs/guides/SETUP.md) | Detailed setup and operating guide |
| [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) | System architecture and design decisions |
| [`docs/PROJECT_STRUCTURE.md`](docs/PROJECT_STRUCTURE.md) | Repository structure and data flow |
| [`docs/VIVA_DEFENSE_PREP.md`](docs/VIVA_DEFENSE_PREP.md) | Viva and presentation notes |
| [`study/README.md`](study/README.md) | Study pack: screening, consent, questionnaires, analysis plan, data dictionary |
| [`docs/paper/README.md`](docs/paper/README.md) | IEEE paper workspace and draft status |
| [`analysis/README.md`](analysis/README.md) | Dataset export, manipulation check, model pipeline, data audit |

---

## API & Real-Time Events

<details>
<summary><b>🌐 Live dashboard API (port 5000)</b></summary>

- `GET /` — live dashboard page
- `GET /hud` — compact HUD page used by the overlay
- `GET /api/state` — full session, stream, marker, protocol, and latest-feature state
- `GET /api/stream/probe` — check for an advertising EEG stream without starting a session
- `GET /api/protocol/config` — central protocol configuration for UI preloading (also returns `questionnaire_schema`)
- `GET /api/questionnaire-schema` — questionnaire definitions, timepoints and required/scheduled rules
- `POST /api/questionnaire` — save the currently due live questionnaire gate (`{timepoint, answers}`) or skip with reason (`{timepoint, skip_reason}`)
- `POST /api/protocol/start-scenario` — resume from a manual setup pause (`{"gate": "SIMULATOR_SETUP_1"}`)
- `POST /api/protocol/start-anyway` — override the preflight signal check and start the protocol (logs `SIGNAL_CHECK_OVERRIDE`)
- `POST /api/protocol/pause` / `POST /api/protocol/resume` — freeze/resume a timed stage from its exact remaining time
- `POST /api/protocol/next-stage` — immediately advance to the next stage
- `POST /api/protocol/exit` — stop protocol, finalize/save session, return to normal dashboard
- `GET /api/eeg/recent?seconds=10` — recent raw EEG samples for the 4-channel graph
- `GET /api/muse/status` — Muse/OpenMuse supervisor state
- `POST /api/muse/reconnect` — request an immediate OpenMuse reconnect
- `POST /api/session/start` / `POST /api/session/end` / `POST /api/session/close` — session lifecycle
- `POST /api/segment/start` / `POST /api/segment/end` / `POST /api/marker` — manual markers
- `GET /api/sessions`, `GET /api/session/<id>`, `GET /api/session/<id>/download` — saved sessions and ZIP
- `GET /api/status`, `GET /data/<filename>`, `GET /artifacts/<path>` — compatibility/status and file serving

**Socket.IO events:** `state_update`, `metrics_update`, `marker_update`, `eeg_chunk`, and `connected`.

</details>

<details>
<summary><b>📚 Review dashboard API (port 8000)</b></summary>

`tools/review_app.py` exposes:

- `GET /api/sessions` — local manifest with `display_name`, alias, status, flags
- `GET /api/session/<id>` — full timeline/summary/labels detail
- `POST /api/session/<id>/labels` — save segments, tags, questionnaires, notes
- `GET /api/compare` — Ready-session comparison rows (with `display_name` + alias)
- `GET /api/results` — study model metrics and figures
- `POST /api/jobs/export`, `POST /api/jobs/train`, `GET /api/jobs/<id>` — background pipeline jobs
- `GET /api/taxonomy`, `GET /api/questionnaire-schema`, `GET /api/health`

</details>

---

## Project Map

| Path | Purpose |
|---|---|
| `START_NEURODRIVE.bat`, `start.py`, `tools/session_runner.py` | Recommended Windows one-click entry point and process owner |
| `START_REVIEW.bat`, `tools/review_app.py` | Headset-free review dashboard and study pipeline UI |
| `app.py`, `static.py` | Live Flask + Socket.IO server and routes |
| `neurodrive/protocol.py`, `config/protocol.json` | Protocol state machine and all stage timings/prompts/media |
| `neurodrive/live_session.py` | Recording engine: LSL, EEG, features, markers, reconnect, metadata |
| `neurodrive/audio.py`, `neurodrive/tts.py` | Server-side stage audio and TTS |
| `neurodrive/session_catalog.py`, `neurodrive/questionnaires.py` | Review catalog, labels/aliases, quality flags, scoring |
| `analysis/` | Feature building, export, manipulation check, pre-registered LOSO model |
| `templates/`, `review_assets/` | Live dashboard, HUD, stage overlay, review pages, vendored Plotly/assets |
| `config/` | `protocol.json`, `hud.json`, `game_events.json`, `labels.json`, `study_model.json` |
| `tests/` | Protocol, live session, features, game events, HUD, review, study model tests |
| `docs/`, `study/`, `docs/paper/` | Guides, study pack, and paper workspace |
| `archive/` | Legacy models, old dashboards, backups kept for reference |

<details>
<summary><b>🛠️ Notes for developers</b></summary>

- The active live-session engine is `neurodrive/live_session.py`; it owns the LSL inlet, raw EEG writer, feature writer, marker outlet, reconnect loop, and session metadata.
- The dashboard server starts without a Muse connection. The LSL worker waits and reconnects; a lost stream does not close the session.
- Live features use `neurodrive/features.py` with a two-second rolling window, per-channel filtering, Welch PSD, relative band power, TBR, alpha/sum, and frontal alpha asymmetry. Display updates are throttled; raw EEG still records at the Muse rate.
- `app.py` discovers Muse-like streams by name/type or EEG streams with at least four channels and maps channels by label to `AF7`, `AF8`, `TP9`, `TP10`.
- `tools/session_runner.py` owns the dashboard, HUD, bridge, and stream. Use it (or `START_NEURODRIVE.bat`) so **Stop NeuroDrive** closes every child process while leaving the game open.
- `/hud` renders the compact overlay page; the HUD reads the same Socket.IO events as the dashboard and never modifies the game. `/stage-overlay` is the compact top-center stage banner.
- `tools/game_event_bridge.py` posts event markers on the server LSL clock and writes continuous controls to `<session>_telemetry.csv`. It requires pygame.
- `tools/review_app.py` is a separate local app on `127.0.0.1:8000`; it reads `data/raw`, `data/labels`, `data/processed`, and `artifacts/models/study_v1` and never modifies raw files. Label edits go to `data/labels/<session>.json`.
- `neurodrive/session_catalog.py` builds the manifest, auto-segments from `CALM_START`/`STRESS_START` markers, displays saved session names (`display_name`), and flags unclosed sessions/segments, low quality, short conditions, and missing questionnaires.
- `analysis/build_features.py` supports label-JSON segments as well as markers. Artifact checks run on the 1–45 Hz filtered epoch in the pre-registered order, removing the large DC offset in Muse recordings. 3-class labels are `CALM`, `STRESS_MODERATE` (first minute), and `STRESS_HIGH`.
- `analysis/train_study_model.py` implements the pre-registered LOSO pipeline: primary logistic regression, inner GroupKFold tuning, bootstrap CI, block-swap permutation, 3-class, personalisation, random forest sensitivity, and driving correlations.
- The old `train_anxiety_model.py` and legacy model pickles are archived and must **not** be used for study results (heuristic-anxiety target, random row split).
- Heart rate stays unavailable unless a PPG/heart-rate stream is added; the dashboard reports `N/A` rather than a false `0 BPM`.
- Muselsl resolves the headset from `NEURODRIVE_MUSE_ADDRESS` / `NEURODRIVE_MUSE_NAME` / `NEURODRIVE_MUSELSL_MODEL`, then the local git-ignored `data/metadata/muse_device.json`, then BLE auto-discovery; the default protocol is `auto`. Set `NEURODRIVE_MUSE_ADDRESS=` (empty) to force auto-discovery or name-based selection instead of using the saved address.
- OpenMuse defaults to the Athena MAC in `tools/start_stream.py`; see [`docs/ATHENA_CONNECTION.md`](docs/ATHENA_CONNECTION.md) for connection tuning and diagnostics.
- `index.html`, the old root `fypdashboard.html`, the old root `start_stream.py`, and old streaming smoke tests are archived under `archive/legacy/`. Older PyQt/backed-up versions are in `archive/backups/` and should not be treated as the active architecture.
- Run the test suite with `.venv\Scripts\python.exe -m unittest discover -s tests -v`.

</details>

<details>
<summary><b>🗃️ Legacy & additional assets</b></summary>

- `archive/legacy/train_anxiety_model.py` — old demo trainer (heuristic-anxiety target, random row split); not used for the study.
- `archive/legacy_models/` — legacy model files and metrics from the old ML variant.
- `references/`, `reports/` — reference papers and generated reports.
- `archive/legacy/` — old root-level copies (`anxiety_calculator.py`, `fypdashboard.html`, root `start_stream.py`, `index.html`, old streaming smoke test, duplicate IEEE template).
- `archive/old_docs/`, `archive/backups/`, `archive/guides/` — historical versions kept for reference.
- `docs/VIVA_DEFENSE_PREP.md` — viva and presentation notes.

</details>

---

<div align="center">

**NeuroDrive · FYP2 · IIUM Computer Science (Data Science)**

*Real EEG. Real driving. Honest research.*

</div>
