# Semi-autonomous EEG data-collection protocol

The live dashboard runs a hands-free 13-stage protocol after the Muse S Athena
stream connects. Timers, prompts, media, TTS announcements and study markers
all come from one central config file: `config/protocol.json`.

## Automatic start flow

1. Start `START_NEURODRIVE.bat` and choose Muse S Athena (OpenMuse).
2. The launcher waits for the headset, starts the recording session, and opens
   the live dashboard automatically when the EEG stream connects.
3. On first live EEG samples the protocol enters `CONNECTED_BUFFER` (10 s).
   Every CSV row during this window is tagged `CONNECTED_BUFFER` (stage 0).
   If the stream drops before the 10 s finishes, the buffer restarts on
   reconnection.
4. After the buffer, Stage 1 starts automatically. No clicks are needed until
   the two simulator setup pauses.

## Stage sequence and default durations

All values are editable in `config/protocol.json`.

| # | Stage id | CSV `segment_label` | Duration | Advance |
|---:|---|---|---:|---|
| 0 | `CONNECTED_BUFFER` | `CONNECTED_BUFFER` | 10 s | Auto |
| 1 | `EYE_CLOSED_PRE` | `EYE_CLOSED_PRE` | 120 s | Auto |
| 2 | `EYE_OPEN_PRE` | `EYE_OPEN_PRE` | 120 s | Auto |
| 3 | `HAPPY` | `HAPPY` | 60 s | Auto + video |
| 4 | `CALM` | `CALM` | 60 s | Auto + video |
| 5 | `SAD` | `SAD` | 60 s | Auto + video |
| 6 | `FEAR` | `FEAR` | 60 s | Auto + video |
| 7 | `SIMULATOR_SETUP_1` | `SIMULATOR_SETUP_PAUSE` | Paused | **Start Scenario 1** button |
| 8 | `DRIVING_HIGH_TRAFFIC_RAIN` | `DRIVING_HIGH_TRAFFIC_RAIN` | 360 s | Auto |
| 9 | `SIMULATOR_SETUP_2` | `SIMULATOR_SETUP_PAUSE` | Paused | **Start Scenario 2** button |
| 10 | `DRIVING_LOW_TRAFFIC_CLEAR` | `DRIVING_LOW_TRAFFIC_CLEAR` | 360 s | Auto |
| 11 | `EYE_CLOSED_POST` | `EYE_CLOSED_POST` | 120 s | Auto |
| 12 | `EYE_OPEN_POST` | `EYE_OPEN_POST` | 120 s | Auto |
| 13 | `COMPLETED` | — (recording stopped) | — | Auto-finalize |

The former Numerical Stroop stage is not part of this protocol.

- Manual setup prompts are shown on the dashboard with large **Start Scenario
  1** / **Start Scenario 2** buttons. The timer stays `PAUSED` until clicked.
- At `COMPLETED` the session is saved automatically: `SESSION_END` is written,
  CSV files are flushed and closed, and the dashboard shows **THANK YOU** with
  Download ZIP and Open Session Review buttons.
- `Stop NeuroDrive` remains available at any time as an emergency stop and
  safely saves the partial session.

## Manual protocol controls

Controls are available in the dashboard protocol top bar and in a small
clickable floating **protocol control bar** owned by the HUD overlay (visible
above both the full-screen dark stage overlay and the game during driving):

- **Pause / Play** — freezes the running stage timer and video; resuming
  continues from the exact frozen remaining time. During a user pause CSV rows
  keep the current stage `segment_label` / `stage_index`, and
  `PROTOCOL_<STAGE>_PAUSE` / `PROTOCOL_<STAGE>_RESUME` markers record the exact
  pause interval. Pause/Play is disabled during manual simulator setup gates
  and after completion.
- **Next Stage** — ends the current stage immediately at the click timestamp
  and starts the next stage with its full timer. From a manual setup pause it
  advances to the corresponding driving stage.
- **Exit** — confirms, stops the protocol, writes an `exit` end transition and
  `PROTOCOL_EXIT` marker, saves/finalizes the session (`SESSION_END`), hides the
  overlay/control bar, and returns the browser to the normal dashboard with the
  saved session still available for Download ZIP / review.

Timer transitions use exact scheduled deadlines (boundary timestamps are carried
into the next stage, so transitions do not drift even if the scheduler wakes
late). Raw CSV row labels are resolved from the stage history using the sample's
own LSL timestamp, so rows and transition markers stay aligned across stage
changes, pauses, skips, and exit.

## Raw EEG CSV columns

`data/raw/<session>_eeg_raw.csv` now appends two columns to every row:

```text
sample_index,lsl_time_s,host_time_iso,af7,af8,tp9,tp10,segment_label,stage_index
```

Each incoming sample is labelled in real time with the active protocol state.
During both manual simulator pauses `segment_label` is `SIMULATOR_SETUP_PAUSE`;
`stage_index` is `7` for Scenario 1 setup and `9` for Scenario 2 setup.
Older raw CSV files without these columns still load normally.

## Transition markers and study compatibility

`data/raw/<session>_markers.csv` (and the LSL marker stream) records discrete
transition timestamps on every stage change and pause:

- `PROTOCOL_<STAGE_ID>_START` / `PROTOCOL_<STAGE_ID>_END` with a label
  containing `index=<stage_index>; segment_label=<label>` (and the reason, for
  example `stream_lost`, `manual_next`, `exit`, or `session_ended`).
- `PROTOCOL_<STAGE_ID>_PAUSE` / `PROTOCOL_<STAGE_ID>_RESUME` for user
  pause/resume, plus `PROTOCOL_EXIT` on early exit.
- For driving stages, the protocol also emits the existing study markers:
  - `DRIVING_HIGH_TRAFFIC_RAIN` → `STRESS_START` / `STRESS_END`
  - `DRIVING_LOW_TRAFFIC_CLEAR` → `CALM_START` / `CALM_END`
  so the review dashboard and study export automatically derive calm/stress
  driving segments. The emotion `CALM` stage does **not** emit a study
  `CALM_START` marker.
- The same transitions (including LSL timestamps) are saved in
  `<session>_session.json` under `protocol.transitions`.
- Manual segment buttons/hotkeys are rejected while the protocol is running
  (`running` or `paused`) to prevent conflicting labels.

## Dashboard and overlay presentation

- On connection the dashboard switches to a full-screen near-black **Protocol
  view**: huge prompt, stage timer/progress bar, media for emotion stages, setup
  button, and live 4-channel EEG graph (AF7, AF8, TP9, TP10; 10-second window).
- The PySide overlay (`tools/hud_overlay.py`) now also hosts a click-through
  full-screen **stage overlay** (`/stage-overlay`):
  - Slides, eye-closed/open stages and completion stay full-screen dark with a
    giant high-contrast prompt and video/image.
  - Driving and setup stages show a full-screen dark announcement first
    (`announcement_seconds`, default 5 s), then shrink to a large persistent
    top banner so the game/simulator remains visible and configurable.
  - `Ctrl+Alt+3` hides both the mini HUD and the stage overlay.
- **Text-to-speech** announcements are spoken server-side once per stage
  transition (Windows SAPI `System.Speech` through PowerShell, no new pip
  dependency). Speech settings are in `config/protocol.json` under `tts`
  (`enabled`, `rate`, `volume`, `voice`); set `NEURODRIVE_TTS=0` or
  `"tts": {"enabled": false}` to mute.
- Dashboard and overlay show prompts on both surfaces; videos are muted by
  default (`video_muted: true`) so audio does not double between windows and
  the TTS announcement stays clear.

## Assets from `TarkeezNeuroslide.pptx`

The four emotion slides embed both a static JPEG and a 60-second MP4. They are
extracted and the videos compressed to compact 720p VP9/Opus WebM files:

```text
static/protocol/images/{happy,calm,sad,fear}.jpg
static/protocol/videos/{happy,calm,sad,fear}.webm   (~1.7-2.2 MB each)
```

Regenerate them with ffmpeg installed:

```powershell
.venv\Scripts\python.exe tools\extract_protocol_assets.py
```

## API additions

- `GET /api/protocol/config` — public protocol config used by UI preloading.
- `POST /api/protocol/start-scenario` — body `{"gate": "SIMULATOR_SETUP_1"}`
  or `"SIMULATOR_SETUP_2"`; rejected with 409 outside the matching pause.
- `POST /api/protocol/pause` / `POST /api/protocol/resume` — freeze/resume a
  running timed stage (409 when not allowed).
- `POST /api/protocol/next-stage` — immediately skip to the next stage.
- `POST /api/protocol/exit` — stop the protocol, finalize/save the session, and
  return the protocol to the `exited` state.
- `GET /api/eeg/recent?seconds=10` — recent raw samples for initial EEG graph
  load (live streaming uses Socket.IO `eeg_chunk` events).
- `/api/state` now includes a `protocol` snapshot (state, stage id/index,
  segment label, prompt, remaining/elapsed seconds, media, manual gate info).
