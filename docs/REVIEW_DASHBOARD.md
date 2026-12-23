# NeuroDrive Review Dashboard

A standalone local app for sorting, labelling and reviewing recorded sessions.
It needs no Muse, OpenMuse, or game and reads only saved files.

- URL: `http://127.0.0.1:8000`
- Open with `START_REVIEW.bat`, or `START_NEURODRIVE.bat` -> `4) Review recorded sessions`
- Manual start: `.venv\Scripts\python.exe tools\review_app.py`
- Files: `tools/review_app.py`, `templates/review_*.html`, `review_assets/`
  (Plotly is vendored locally; the page works offline)

## Simple vs Details view

The review dashboard opens in a **simple one-screen view** designed for a
1920×1080 desktop: large type, no page scroll, and focused tabs. The **Details**
button in the top bar switches to the original full-length scrollable pages
with every panel visible. The choice is remembered in the browser
(`localStorage`), and the same toggle exists on the live dashboard.

In simple mode:
- **Library** shows big session cards (pagination 8 per page) and a **Study
  pipeline** slide-over drawer.
- **Session Review** shows a full-height timeline on the left and tabbed panels
  on the right (Segments / Questionnaires / Session labels / Stats & guide).
- **Compare** uses tabs for Paired anxiety / Self-report vs EEG / Quality / Table.
- **Model Results** shows headline metric tiles plus tabs for Primary /
  Manipulation / Per-participant / Secondary / Sensitivity / Exclusions / Run
  details.

## Pages (details view)

### 1. Session Library (`/`)
- One row per session in `data/raw/`.
- Cards at the top: Ready / Needs labels / Needs review / Incomplete / Empty / Excluded.
- Columns: actual session name, status, duration, quality bar, condition
  durations, tags, file availability, flags.
- Filters: search (session name / id / export alias / tag), status, tag.
- **Needs attention** queue: sessions that are not Ready yet.
- **Study pipeline** panel: *Export training dataset* and *Run study analysis*
  with live log output.
- Legacy demo data (`data/sessions.db`, `data/neurodrive_session_*.csv`) is
  counted in a separate collapsed section and never included in the library,
  export, or training.

### 2. Session Review (`/session/<raw id>`)
- **Timeline** (Plotly): anxiety and signal quality (row 1), band powers
  (row 2), G29 steering/throttle/brake (row 3). Segment bands are coloured by
  condition; event markers (hard brake, steering reversal, throttle drop,
  HUD event) are plotted on row 1. Click twice on the timeline to add a segment.
- **Segments & labels**: edit start/end (`mm:ss`), protocol condition, scenario
  tags, self-report feeling, notes; add/remove segments. Stats update live.
- **Session labels**: export alias (pseudonymous, used in exports), condition
  order (`Calm -> Stress` / `Stress -> Calm`), include/exclude + reason, session
  tags, notes.
- **Questionnaires in Review** are now a chronological guided checklist/wizard using the shared friendly form renderer:
  - **Pre-session** Form A (demographics/driving & simulator experience/motion sickness/caffeine/sleep/health/comfort/consent check; pseudonymous only),
  - **Baseline (pre-drive)** STAI-6 + SAM + short simulator-discomfort checklist,
  - **After calm drive** and **After stress drive** (shown in the actual order driven; STAI-6, SAM, NASA-TLX, post-condition ratings + optional open questions),
  - **Post-session** short simulator-discomfort checklist + Form G (plus optional open questions).
  Each step shows a status/time banner (`Saved during session — timing verified`, `Backfilled in Review — timing not verified`, `Skipped with reason`, or `Missing`). Large labeled choice buttons and sliders replace tiny numeric controls; values save with the labels and in `questionnaire_meta`.
- **Questionnaire gates in the live dashboard:** the protocol pauses at the scheduled moments and shows a modal; the researcher submits the form or explicitly skips it with a reason before the protocol continues. Markers: `QUESTIONNAIRE_<TIMEPOINT>_GATE`, `..._SAVED`, `..._SKIPPED`. Live answers are saved straight into `data/labels/<session>.json` with timing metadata.
- **Save labels** writes `data/labels/<session>.json`; raw files stay untouched. Detected protocol segments are shown with an **Accept detected segments** one-click action and condition order is auto-filled from markers.

### 3. Compare (`/compare`)
Only sessions with status **Ready** are included:
- paired mean EEG anxiety (calm vs stress) per participant + overall mean
- self-report change (STAI-6) vs EEG anxiety change scatter
- good-quality feature rows by condition
- session table with anxiety, STAI-6, SAM, quality and durations

### 4. Model Results (`/results`)
Reads `artifacts/models/study_v1/metrics.json` and shows the manipulation check,
primary LOSO metrics, CI, permutation p-value, confusion matrix/ROC, per-
participant performance, coefficients, 3-class, personalisation, random forest,
sensitivity analyses, driving correlations and participant eligibility.
Includes the same study pipeline buttons, so you can export and run the
analysis without leaving the app.

## Label model (3 layers + outcome)

Each segment is labelled with:

1. **Protocol condition** (ground truth for models)
   - `CALM`, `STRESS`
   - optional: `BASELINE`, `BASELINE_EO`, `BASELINE_EC`, `PRACTICE`, `STROOP`, `OTHER`
2. **Scenario tags** (multi-select): `calm_traffic`, `heavy_traffic`,
   `traffic_jam`, `rain`, `night`, `highway`, `attention_task`, `eyes_open`,
   `eyes_closed`, `happy`, `sad`, `fear`. Edit the list in `config/labels.json`.
3. **Self-report feeling** (optional): `calm`, `stressed`, `anxious`, `happy`,
   `sad`, `fear`, `fatigued`, `focused`, `neutral`.

The **EEG anxiety estimate** (`low`/`medium`/`high`, 0-100) is the outcome shown
in the timeline. It is never a training label or a model feature.

Derived labels (computed by `analysis/build_features.py`):
- `label_2class`: `CALM` / `STRESS`
- `label_3class`: `CALM`, `STRESS_MODERATE` (first 60 s of the stress segment),
  `STRESS_HIGH` (remaining stress time)

The slide-deck categories map naturally: EYE CLOSED/OPEN -> baseline segments;
CALM -> `CALM`; DRIVING (traffic jammed + rain) -> `STRESS` with tags
`heavy_traffic`, `rain`; STROOP -> `STROOP`; HAPPY/SAD/FEAR -> self-report/tags.

## Questionnaires

Defined in `neurodrive/questionnaires.py` and shown per time point:

| Timepoint | Instruments |
| --- | --- |
| Baseline | STAI-6, SAM (valence/arousal), SSQ-style pre |
| Post-calm | STAI-6, SAM, NASA-TLX raw, post-condition questions |
| Post-stress | STAI-6, SAM, NASA-TLX raw, post-condition questions |
| Post-session | SSQ-style post, post-session questions |

Scoring:
- **STAI-6**: 6 items 1-4; reverse items 1, 4, 5 (indices 0, 3, 4); raw 6-24;
  normalized = raw x 20 / 6. Missing item -> no total.
- **SAM**: valence and arousal 1-9.
- **NASA-TLX raw**: mean of the six 0-100 subscales.
- **SSQ-style**: 10 items 0-3; total 0-30; any item >= 2 is flagged.

Raw responses go to `data/labels/<session>.json` under `questionnaires`; scores
are always recomputed from raw responses.

## Status rules

| Status | Meaning |
| --- | --- |
| `empty` | No EEG samples and no feature rows |
| `incomplete` | Session still marked active or never closed normally |
| `needs_labels` | No saved segments |
| `needs_review` | Segments saved but a blocking flag remains (CALM/STRESS < 5 min, fewer than 70% all-4-channels-clean feature rows, required questionnaire missing, unclosed segment marker) |
| `ready` | Meets all pre-registered checks; eligible for export |
| `excluded` | Researcher unchecked "Include in study" with a reason |

Flags are additive: no telemetry, no game events, unclosed markers, low quality
(< 70% of live feature rows with all 4 channels clean), short session, short
calm/stress, missing questionnaire. The mean quality score is shown for
reference but readiness uses the all-4-clean percentage (`valid_pct`); the
exact per-epoch artifact gate is computed again during export from the filtered
EEG and raw rail/flat checks.

## Session names, aliases and privacy

- The review dashboard (Library, Session Review, Compare) displays the actual
  saved session name from each recording: `session.display_name` from
  `<session>_session.json`, falling back to the raw session id/folder name.
- Aliases are assigned chronologically (`P01`, `P02`, ...) into
  `data/labels/aliases.json` and can be edited on the Session Review page as the
  **Export alias (pseudonymous; used in exports)**.
- Exports and model outputs contain aliases only, never `display_name` or raw
  session names. The local manifest CSV/JSON records both `display_name` and
  `alias` for the researcher's review workflow.
- Raw file names are never modified.
- `data/labels/aliases.json` is private (inside `data/`, which is gitignored);
  do not share it.
- The review app binds to `127.0.0.1` only.

## After every recorded session

0. In the live dashboard, use **Details / Simple view** in the top bar if you
   need the detailed tables; the simple view is the default.
1. **Stop NeuroDrive** in the live dashboard.
2. Open **Review** (`START_REVIEW.bat` or launcher option 4).
3. The new session appears at the top as **Needs labels** with its flags.
4. Open it: check the timeline/quality; confirm or draw segments; assign
   condition + tags + feeling; enter questionnaire scores; fix any flags.
5. **Save labels** -> status becomes **Ready** (or Excluded).
6. Use **Export training dataset** and **Run study analysis** in the study
   pipeline (see `STUDY_MODEL.md`).

## Files written by the review app

```text
data/labels/aliases.json
data/labels/<session>.json
data/metadata/session_manifest.csv
data/metadata/session_manifest.json
data/metadata/jobs/<job_id>.log
```

Exports and model results are written by the pipeline:

```text
data/processed/study_v1/dataset.csv
data/processed/study_v1/questionnaires.csv
data/processed/study_v1/driving_metrics.csv
data/processed/study_v1/manifest.json
data/processed/study_v1/per_session/<alias>_features.csv
artifacts/models/study_v1/...
```

## Troubleshooting

| Symptom | Fix |
| --- | --- |
| Port 8000 already in use | The app opens the existing instance; stop the old console to restart |
| "No Ready sessions to export" | Label segments, meet 5 min per condition, >= 70% all-4-channels-clean feature rows, and complete post-calm/post-stress STAI-6 + SAM |
| Session shows Incomplete | The recording never closed normally (`ended_at`/`SESSION_END`); exclude it as a test session or label it as a pilot |
| Timeline empty | Session has no feature rows; check `data/raw/<id>_features.csv` |
| Export takes long | Epoch extraction filters and extracts 2-s epochs for every Ready session |
| Model analysis runs for a long time | The 1,000-permutation test reruns the full LOSO pipeline each time; use `--permutations 200` for a draft and the full run for the final result |

## Protocol-labelled sessions

The semi-autonomous data-collection protocol writes `segment_label` and
`stage_index` on every raw EEG row (see `docs/PROTOCOL.md`). Inter-stage
buffers appear as `segment_label = INTER_STAGE_BUFFER` with their own
`stage_index`, separate from adjacent stages. Sessions recorded with the
protocol also emit `PROTOCOL_<STAGE>_START/END` transition markers (including
each buffer) and `CALM_START/END` / `STRESS_START/END` markers for the two
driving scenarios, so the Library automatically derives the calm and stress
driving segments while emotion/baseline/buffer stages remain available in the
raw CSV and session metadata.
