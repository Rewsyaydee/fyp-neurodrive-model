# Semi-autonomous EEG data-collection protocol

The live dashboard runs a hands-free 23-stage protocol (24 configured states
including `COMPLETED`) after the Muse S Athena stream connects. It includes ten
10-second spoken inter-stage buffers, one after every timed data-collection
stage. Timers, prompts, media, TTS announcements and study markers all come
from one central config file: `config/protocol.json`.

## Automatic start flow

1. Start `START_NEURODRIVE.bat` and choose Muse S Athena (OpenMuse).
2. The launcher waits for the headset, starts the recording session, and opens
   the live dashboard automatically when the EEG stream connects.
3. **Muse 2 / original Muse S (option 1):** a **preflight signal check** runs
   first: wait for 5 continuous seconds with all four channels clean (override
   only with **Start anyway**). **Muse S Athena (option 2):** the legacy/relaxed
   profile skips this block and starts as soon as the EEG stream connects;
   warnings remain visible but non-blocking.
4. On first clean live EEG samples the protocol reaches the **Pre-session
   questionnaire gate**; complete Form A or skip with a logged reason, then
   `CONNECTED_BUFFER` (10 s) starts. Every CSV row during this window is tagged
   `CONNECTED_BUFFER` (stage 0). If the stream drops before the 10 s finishes,
   the buffer restarts on reconnection.
5. After the buffer, Stage 1 starts automatically. Every timed stage is followed
   by a 10-second spoken buffer before the next stage begins; no clicks are
   needed until the questionnaire/setup gates described below.
6. The protocol pauses at scheduled **questionnaire gates**:
   - **Baseline** after the eye-baseline stages (`BUFFER_AFTER_EYE_OPEN_PRE`)
     before `HAPPY` (STAI-6, SAM, short simulator-discomfort checklist).
   - **After stress drive / after calm drive** after the 10 s buffer following
     each driving stage, selected from the drive just completed.
   - **Post-session** before `COMPLETED` (short simulator-discomfort checklist +
     Form G).
   Each gate must be **saved** or **skipped with a reason**; the protocol waits
   until the researcher acts. Responses and `questionnaire_meta`
   (`status`, `source`, `administered_at_iso`, `delay_s`, `skip_reason`) are
   written directly to `data/labels/<session>.json`. Markers:
   `QUESTIONNAIRE_<TIMEPOINT>_GATE`, `..._SAVED`, `..._SKIPPED`.

## Stage sequence and default durations

All values are editable in `config/protocol.json`.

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

The former Numerical Stroop stage is not part of this protocol.

- Every timed data-collection stage (`EYE_CLOSED_PRE`, `EYE_OPEN_PRE`, `HAPPY`,
  `CALM`, `SAD`, `FEAR`, `DRIVING_HIGH_TRAFFIC_RAIN`,
  `DRIVING_LOW_TRAFFIC_CLEAR`, `EYE_CLOSED_POST`, `EYE_OPEN_POST`) is followed
  by its own 10-second buffer stage (`kind: "inter_stage_buffer"`, prompt
  `BUFFER`, CSV label `INTER_STAGE_BUFFER`). Buffers have no video and play the
  spoken cue “Ten-second buffer. Please remain still.”; they can be paused,
  skipped or exited like any timed stage.
- No extra buffer follows `CONNECTED_BUFFER` or the manual **Start Scenario**
  clicks. Clicking **Start Scenario 1/2** starts the corresponding driving stage
  immediately.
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
above the compact overlay banner and the game during driving):

- **Pause / Play** — freezes the running stage timer, video, and original stage
  audio; resuming continues from the exact frozen remaining time. A spoken cue
  that is playing is cancelled on pause and is not replayed on resume. During a
  user pause CSV rows keep the current stage `segment_label` / `stage_index`, and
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
- **Hide HUD / dismissal** — the control bar includes **Hide HUD** and `Esc`
  (when the control bar is focused) hides all overlay windows without stopping
  recording; `Ctrl+Alt+3` toggles hidden/restore, and `Ctrl+Alt+1` /
  `Ctrl+Alt+2` restore the participant/researcher HUD. On protocol exit or
  completion the overlay dismisses automatically.

Timer transitions use exact scheduled deadlines (boundary timestamps are carried
into the next stage, so transitions do not drift even if the scheduler wakes
late). Raw CSV row labels are resolved from the stage history using the sample's
own LSL timestamp, so rows and transition markers stay aligned across stage
changes, buffers, pauses, skips, and exit.

## Raw EEG CSV columns

`data/raw/<session>_eeg_raw.csv` now appends two columns to every row:

```text
sample_index,lsl_time_s,host_time_iso,af7,af8,tp9,tp10,segment_label,stage_index
```

Each incoming sample is labelled in real time with the active protocol state.
During inter-stage buffers `segment_label` is `INTER_STAGE_BUFFER` with the
buffer's own `stage_index` (2, 4, 6, 8, 10, 12, 15, 18, 20, 22). During both
manual simulator pauses `segment_label` is `SIMULATOR_SETUP_PAUSE`;
`stage_index` is `13` for Scenario 1 setup and `16` for Scenario 2 setup.
Older raw CSV files without these columns still load normally.

## Transition markers and study compatibility

`data/raw/<session>_markers.csv` (and the LSL marker stream) records discrete
transition timestamps on every stage change and pause:

- `PROTOCOL_<STAGE_ID>_START` / `PROTOCOL_<STAGE_ID>_END` with a label
  containing `index=<stage_index>; segment_label=<label>` (and the reason, for
  example `stream_lost`, `manual_next`, `exit`, or `session_ended`). Each buffer
  uses its own stage id, for example
  `PROTOCOL_BUFFER_AFTER_HAPPY_START` / `_END`.
- `PROTOCOL_<STAGE_ID>_PAUSE` / `PROTOCOL_<STAGE_ID>_RESUME` for user
  pause/resume, plus `PROTOCOL_EXIT` on early exit.
- For driving stages, the protocol also emits the existing study markers:
  - `DRIVING_HIGH_TRAFFIC_RAIN` → `STRESS_START` / `STRESS_END`
  - `DRIVING_LOW_TRAFFIC_CLEAR` → `CALM_START` / `CALM_END`
  so the review dashboard and study export automatically derive calm/stress
  driving segments. Driving `STRESS_END` / `CALM_END` are emitted at the driving
  end boundary, before the following inter-stage buffer, so buffers never enter
  the driving segments. The emotion `CALM` stage does **not** emit a study
  `CALM_START` marker.
- The same transitions (including LSL timestamps) are saved in
  `<session>_session.json` under `protocol.transitions`.
- Manual segment buttons/hotkeys are rejected while the protocol is running
  (`running` or `paused`) to prevent conflicting labels.

## Dashboard and overlay presentation

- On connection the dashboard switches to a near-black **Protocol view**
  confined inside the browser tab: huge prompt, stage timer/progress bar, media
  for emotion stages, setup button, and live 4-channel EEG graph (AF7, AF8,
  TP9, TP10; 10-second window). The desktop is never darkened and browser/window
  switching remains available. Inter-stage buffers show a `BUFFER` prompt with
  the 10-second countdown and an `INTER-STAGE BUFFER` label.
- The PySide overlay (`tools/hud_overlay.py`) keeps the compact in-game HUD and
  a click-through **stage banner** (`/stage-overlay`):
  - The banner is a compact top-center prompt + timer box only (no full-screen
    dark backdrop, no desktop covering, no media video in the overlay).
  - The mini HUD card and clickable control bar remain; the control bar sits
    bottom-center and includes Pause/Play, Next Stage, Start Scenario when
    paused, Hide HUD, and Exit.
  - `Ctrl+Alt+3` toggles the HUD hidden/restore; `Esc` while the control bar is
    focused hides the HUD; overlay windows auto-dismiss on exit/completion.
  - The dashboard, HUD, and stage banner load the vendored Socket.IO client
    (`/static/vendor/socket.io.min.js`) and fall back to HTTP polling when
    Socket.IO is unavailable; timers interpolate locally between updates.
- **Text-to-speech** announcements are spoken server-side once per stage
  transition. Cues are pre-generated neural WAV files (Edge TTS, default voice
  `en-US-AriaNeural`) stored in `static/protocol/tts/` and mapped per stage by
  the optional `tts_audio` field in `config/protocol.json`. A dedicated
  preloaded cue channel in `StageAudioPlayer` plays them; if a cue file is
  missing or cannot be played, announcements fall back to Windows SAPI
  (`System.Speech` through PowerShell, no new pip dependency). Speech settings
  are under `tts` (`enabled`, `rate`, `volume`, `voice`); set `NEURODRIVE_TTS=0`
  or `"tts": {"enabled": false}` to mute. Every inter-stage buffer announces
  “Ten-second buffer. Please remain still.” (shared `buffer.wav` cue). Cues are
  stopped on stage changes, Pause, and Exit; the completion cue is allowed to
  finish after the session finalizes. Regenerate cues with
  `tools/generate_tts_assets.py`.
- **Original stage audio** is played by a single server-side player
  (`neurodrive/audio.py`, pygame mixer) only during the four emotion stages.
  The dashboard and overlay video elements remain visually muted
  (`video_muted: true`) and the WebM files have their audio tracks stripped, so
  audio is never blocked by browser autoplay rules or doubled between surfaces.
  Audio pauses/resumes with Pause/Play and stops immediately on stage end, Next
  Stage, Exit, completion, or session stop, so one stage's sound never bleeds
  into another or into the following buffer. Configure under `audio` (`enabled`,
  `volume`) in `config/protocol.json`; `NEURODRIVE_AUDIO=0` mutes.

## Assets from `TarkeezNeuroslide.pptx` and TTS cues

The four emotion slides embed both a static JPEG and a 60-second MP4 with stereo
audio. They are extracted to compact 720p VP9 WebM videos with the audio track
stripped (the browser and overlay only render them visually) plus OGG Vorbis
stereo audio files for the single server-side stage player:

```text
static/protocol/images/{happy,calm,sad,fear}.jpg
static/protocol/videos/{happy,calm,sad,fear}.webm
static/protocol/audio/{happy,calm,sad,fear}.ogg
```

Regenerate them with ffmpeg installed:

```powershell
.venv\Scripts\python.exe tools\extract_protocol_assets.py
```

The pre-generated neural TTS cues live in `static/protocol/tts/` as 48 kHz
stereo 16-bit WAV files (`buffer.wav` is shared by all ten inter-stage
buffers). To regenerate them with another voice, install the optional
`edge-tts` package and run:

```powershell
.venv\Scripts\python.exe tools\generate_tts_assets.py
.venv\Scripts\python.exe tools\generate_tts_assets.py --voice en-GB-SoniaNeural
.venv\Scripts\python.exe tools\generate_tts_assets.py --list
```

The generator reads cue text and filenames from `config/protocol.json`. It
converts Edge TTS MP3 output with ffmpeg when available on `PATH`, otherwise
with the already-installed pygame mixer.

## API additions

- `GET /api/protocol/config` — public protocol config used by UI preloading,
  including `questionnaire_schema`.
- `GET /api/questionnaire-schema` — questionnaire **schema** (instruments,
  timepoints, required/scheduled rules).
- `POST /api/questionnaire` — save the due live questionnaire gate
  (`{"timepoint": "...", "answers": {...}}`) or skip with reason
  (`{"timepoint": "...", "skip_reason": "..."}`).
- `POST /api/protocol/start-anyway` — override the preflight signal gate and
  start the protocol; logs `SIGNAL_CHECK_OVERRIDE` with the bad channels.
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
  segment label, prompt, remaining/elapsed seconds, media, manual gate info)
  and a `signal_check` snapshot (status, good seconds, bad channels, override).

## Preflight signal check and data quality

- Config lives in `config/protocol.json` under `signal_check` (`enabled`,
  `required_good_seconds`, `max_wait_seconds`, `min_valid_fraction`). It applies
  to the strict profile (Muse 2 / original Muse S). The `athena_legacy` profile
  used by option 2 disables the blocking preflight and accepts 3-of-4-channel
  epochs as usable for Review; override with `NEURODRIVE_SIGNAL_PROFILE=strict`
  if the strict gate is wanted for Athena.
- While waiting under the strict profile, the session records the EEG stream but
  keeps the protocol in `waiting_for_stream`; the dashboard, HUD, and stage
  banner show `SIGNAL CHECK` and the bad channel names. It never auto-starts on
  timeout; a researcher can use **Start anyway** to override and log
  `SIGNAL_CHECK_OVERRIDE`.
- Markers: `SIGNAL_CHECK_STARTED`, `SIGNAL_CHECK_PASSED`,
  `SIGNAL_CHECK_OVERRIDE`, `SIGNAL_CHECK_INTERRUPTED`.
- Live quality checks now mirror the offline rules: raw rail/flat/NaN checks
  plus filtered 100 µV peak-to-peak amplitude. Feature rows write
  `artifact_flag`, `valid_channel_count`, `bad_reasons`, and
  `channel_quality`. Under the strict profile, Review readiness uses the
  percentage of rows with **all four channels clean** (`valid_pct ≥ 70%`); under
  `athena_legacy`, rows with at least **3 of 4 channels clean** count as valid
  and the legacy `quality >= 70` fallback applies when per-channel counts are
  missing. The saved `signal_profile` in the session JSON determines the rule
  for new sessions; older sessions are inferred from the stream name.
- OpenMuse raw EEG uses a 0–1450 µV unipolar encoding with ~725 µV midpoint;
  the EEG graph/filter removes this offset and raw CSV values are kept
  unmodified. Check contact before each session with
  `tools/check_muse_athena.py --doctor`.
- When a session ends, a draft `data/labels/<session>.json` is saved from
  manual or protocol driving markers if no labels file exists (never
  overwritten). Questionnaires remain empty until completed in Review or at
  live gates.

## Questionnaire gates and questionnaire schedule

- `config/protocol.json` `questionnaire_gates` defines the gate points:
  `pre_session` before `CONNECTED_BUFFER`; `baseline` before `HAPPY`;
  `post_stress` after the drive with `study_condition: STRESS` (after its
  10-second buffer); `post_calm` after the `CALM` drive buffer; `post_session`
  before `COMPLETED`. The drive gates follow the actual drive order, so they
  stay correct when stress/calm order is counterbalanced.
- Each gate exposes a `questionnaire_gate` object in `/api/state` and
  `protocol` snapshots. `save_questionnaire()` validates the form, writes the
  answer into `data/labels/<session>.json`, records timing metadata in
  `questionnaire_meta`, logs `QUESTIONNAIRE_<TP>_SAVED`, and resumes the
  protocol. Explicit skips require a reason, log `QUESTIONNAIRE_<TP>_SKIPPED`,
  and record `status: "skipped"` + `skip_reason`.
- Primary analysis rule is unchanged: `post_calm` and `post_stress` STAI-6 + SAM
  are required for the manipulation check. `schedule_completeness()` separately
  reports full-session completion (pre-session, baseline, NASA-TLX/post-condition,
  post-session) and skipped/missing timepoints; Review shows both statuses.
- **Simulator discomfort checklist (short form):** the existing 10-item
  `ssq` adaptation is retained for continuity and clearly labelled as a short
  form, **not** the validated full 16-item SSQ (Kennedy et al., 1993). Do not
  report its total as an original SSQ score.
