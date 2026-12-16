# Data Dictionary and Data Management Plan

**Study:** NeuroDrive — EEG-based driver anxiety monitoring in a driving simulator
**Ethics approval:** `[ETHICS APPROVAL NO.]`
**Version:** `[VERSION]`  **Data freeze:** `[DATA FREEZE DATE]`
**Owner:** `Rusyaidi Bin Mohd Husni`  **Supervisor:** `Asst. Prof. Ts. Dr. Dini Oktarina Dwi Handayani`

> **No real participant data belongs in this repository.** This document
> defines the schema and storage rules; the `study/` folder contains blank
> templates only. Filled trackers, consent forms, raw EEG, questionnaires,
> telemetry, and predictions must live in the encrypted study-data root
> described below, outside git.

## 1. Principles

1. **Pseudonymous by design.** Participant IDs (`P01`–`P20`) are arbitrary study
   codes. They are not derived from names, student numbers, IC/passport numbers,
   phone numbers, or email addresses.
2. **Separate the linkage key.** The contact log and signed consent forms are
   stored separately from EEG/questionnaire data and are accessible only to the
   researcher and supervisor.
3. **Raw data are immutable.** Never edit a raw file in place. All cleaning,
   epoching, and scoring produce new versioned files.
4. **Minimum necessary data.** Collect only what is needed for eligibility,
   safety, analysis, and reproducibility. Do not add unrelated demographic or
   health questions.
5. **No identifiers in filenames or free-text fields.** Use the participant ID;
   never a name, phone, email, or IC number.
6. **Analysis-ready data are de-identified.** The final analysis dataset contains
   no contact details, signed forms, or free-text that could identify a person.
7. **Everything is versioned.** Record protocol, questionnaire, feature, and
   model versions. Freeze the analysis dataset before modelling.

## 2. Identifiers and linkage

| Identifier | Format | Example | Where it lives |
|---|---|---|---|
| Participant ID | `P` + two digits | `P01` | All study data, questionnaires, tracker |
| Session ID | participant + `S` + two digits | `P01_S01` | EEG, events, telemetry, scores |
| Condition ID | session + condition | `P01_S01_CALM` | Condition-level files |
| Segment ID | condition + segment | `P01_S01_STRESS_WARMUP` | 3-class labels |
| Epoch ID | session + condition + epoch | `P01_S01_CALM_E0001` | Feature/prediction tables |
| Researcher ID | `R` + two digits | `R01` | Session metadata; no personal details |
| Headset asset ID | lab asset code | `MUSE-01` | Session metadata; not a MAC address in filenames |

**Linkage key:** a single encrypted file (for example, `contact_log.enc.csv`)
maps `participant_id` to name/contact details and consent status. It is stored
in `00_admin/`, not with EEG data, and is never copied into the analysis
dataset. Destroy it when it is no longer needed, per `[RETENTION PERIOD]`.

The blank screening tracker does **not** contain a contact-value column. Record
phone/email only in the separate encrypted contact log (`study/10_contact_log_TEMPLATE.csv`
copied into `study/private/`), linked by participant ID. Never commit a filled
tracker or contact log.

**Administrative tracker codes**

| Field | Allowed values |
|---|---|
| `contact_method` | `WhatsApp`, `Phone`, `Email` |
| `driving_experience` | `Novice`, `Intermediate`, `Experienced` |
| `simulator_experience` | `None`, `<10h`, `10–50h`, `>50h` |
| `motion_sickness` | `None`, `Mild`, `Moderate`, `Severe` |
| `exclusion_flag` | `Yes`, `No` |
| `eligible` | `Yes`, `No`, `Hold` |
| `condition_order` | `Calm→Stress`, `Stress→Calm` |
| `confirmation`, `reminder_sent`, `attended`, `data_quality_pass` | `Yes`, `No`, `Pending` |
| `status` (schedule) | `Open`, `Confirmed`, `Attended`, `No-show`, `Backup` |
| `data_quality` (schedule) | `Pass`, `Fail`, `Pending` |

## 3. Recommended folder structure

Use an encrypted study-data root **outside the git repository**, for example:

```text
[STUDY_DATA_ROOT]/                      # encrypted, access-controlled, NOT in git
├── 00_admin/
│   ├── contact_log.enc.csv             # linkage key; restricted
│   ├── screening_tracker_filled.csv    # copy of 02, filled
│   ├── session_schedule_filled.csv     # copy of 03, filled
│   ├── consent_forms/                  # signed originals or scans; locked
│   ├── ethics/                         # approval letter, amendments
│   └── deviations/                     # protocol deviation log
├── 01_protocol/                        # frozen protocol, checklists, questionnaires
├── 02_raw/
│   ├── eeg/                            # XDF/CSV/OpenMuse recordings
│   ├── markers/                        # LSL event logs
│   └── telemetry/                      # simulator telemetry or G29 logs
├── 03_questionnaires/
│   ├── paper_scans/                    # scanned forms, if used
│   └── digital/                        # exported form responses
├── 04_processed/
│   ├── epochs/                         # cleaned epoch tables
│   ├── features/                       # feature tables
│   └── labels/                         # condition/segment labels
├── 05_models/                          # model artefacts, configs, seeds
├── 06_predictions/                     # out-of-fold predictions
├── 07_results/                         # tables, figures, reports
├── 08_logs/                            # session logs, quality flags, exclusions
├── 09_manifests/                       # checksums, data-freeze manifests
└── 10_backups/                         # encrypted backup copies
```

Inside the git repository, keep only:

```text
study/                                  # this pack: blank templates and docs
```

If a local working copy is needed, use `study_data/` at the repository root and
make sure it is ignored; never `git add` it.

## 4. File naming convention

```text
ND_{participant}_{session}_{datatype}_{version}.{ext}
ND_{participant}_{session}_{condition}_{datatype}_{version}.{ext}
```

- `ND` = NeuroDrive study prefix.
- `{participant}` = `P01`–`P20`.
- `{session}` = `S01` (use `S02` only for an approved repeat session).
- `{condition}` = `CALM`, `STRESS`, or `BASE` for condition-level files.
- `{datatype}` = lowercase, for example `eeg_raw`, `events`, `telemetry`,
  `features`, `questionnaires`, `predictions`, `quality`.
- `{version}` = `v1`, `v2`, ... Never overwrite; increment.
- Dates use ISO 8601 in metadata (`YYYY-MM-DD`), not in the filename.

**Examples**

| File | Contents |
|---|---|
| `ND_P01_S01_eeg_raw_v1.csv` | Continuous raw EEG for the session |
| `ND_P01_S01_raw_v1.xdf` | Original LabRecorder/XDF recording, if used |
| `ND_P01_S01_events_v1.csv` | LSL marker events for the session |
| `ND_P01_S01_telemetry_v1.csv` | Simulator telemetry or G29 input log |
| `ND_P01_S01_CALM_features_v1.csv` | Epoch features for the calm condition |
| `ND_P01_S01_questionnaires_v1.csv` | Long-format questionnaire responses |
| `ND_P01_S01_scores_v1.csv` | Scored questionnaire summary |
| `ND_P01_S01_predictions_v1.csv` | Out-of-fold model predictions |
| `ND_P01_S01_quality_v1.csv` | Quality flags for the session |
| `ND_P01_S01_session_v1.json` | Session metadata and device settings |

**Forbidden in filenames:** names, initials, email addresses, phone numbers, IC
or passport numbers, student IDs, dates of birth, or free-text notes.

## 5. Core tables

### 5.1 `participants.csv`

One row per enrolled participant. No contact details.

| Column | Type | Allowed values / units | Description |
|---|---|---|---|
| `participant_id` | string | `P01`–`P20` | Primary key |
| `age_years` | integer | 18–60 | Age at consent |
| `gender` | string | `Woman`, `Man`, `Non-binary`, `Prefer not to say`, `Other` | Optional; self-report |
| `licence_years` | number | ≥ 0 | Years holding a full licence |
| `driving_frequency` | string | `Daily`, `Several/week`, `Weekly`, `Monthly`, `Rarely` | Self-report |
| `annual_km_band` | string | `<5k`, `5–15k`, `15–30k`, `>30k`, `Unsure` | Self-report |
| `transmission` | string | `Automatic`, `Manual`, `Both`, `N/A` | Usual transmission |
| `simulator_experience` | string | `None`, `<10h`, `10–50h`, `>50h` | Self-report |
| `motion_sickness_history` | string | `None`, `Mild`, `Moderate`, `Severe` | Screening |
| `eligibility` | string | `Eligible`, `Not eligible`, `Hold` | Screening decision |
| `consent_version` | string | e.g. `v1` | Version of consent signed |
| `consent_date` | date | ISO 8601 | Date of consent |
| `enrolment_status` | string | `Screened`, `Enrolled`, `Completed`, `Withdrawn` | Current status |
| `condition_order` | string | `Calm→Stress`, `Stress→Calm` | Counterbalanced order |
| `withdrawal_date` | date | ISO 8601 or blank | If applicable |
| `notes` | string | free text | No names or contact details |

### 5.2 `sessions.csv`

One row per testing session.

| Column | Type | Allowed values / units | Description |
|---|---|---|---|
| `session_id` | string | `P01_S01` | Primary key |
| `participant_id` | string | `P01` | Foreign key |
| `session_date` | date | ISO 8601 | Local date |
| `start_time_local` | time | `HH:MM` | Local start |
| `end_time_local` | time | `HH:MM` | Local end |
| `condition_order` | string | `Calm→Stress`, `Stress→Calm` | As scheduled |
| `protocol_version` | string | e.g. `v1.0` | Frozen protocol |
| `researcher_id` | string | `R01` | Study staff code |
| `room` | string | `[LAB LOCATION]` | Lab/room |
| `simulator_software` | string | `City Car Driving 2.0` | Name |
| `simulator_version` | string | e.g. `1.0` | Record actual |
| `headset_asset_id` | string | `MUSE-01` | Lab asset code |
| `openmuse_version` | string | e.g. `0.1.8` | Record actual |
| `eeg_stream_name` | string | text | Actual LSL name |
| `eeg_stream_type` | string | text | Actual LSL type |
| `eeg_channels` | integer | 4 | Expected; record actual |
| `nominal_sampling_rate_hz` | number | e.g. 256 | Record actual |
| `marker_stream_name` | string | text | Actual LSL name |
| `questionnaire_version` | string | e.g. `v1` | Pack version |
| `data_quality_pass` | string | `Yes`, `No`, `Pending` | After review |
| `exclusion_reason` | string | code/text | If applicable |
| `notes` | string | free text | No identifiers |

### 5.3 `conditions.csv`

One row per condition within a session.

| Column | Type | Allowed values / units | Description |
|---|---|---|---|
| `condition_id` | string | `P01_S01_CALM` | Primary key |
| `session_id` | string | `P01_S01` | Foreign key |
| `condition` | string | `CALM`, `STRESS` | Condition |
| `order_index` | integer | 1, 2 | Presentation order |
| `start_lsl_s` | number | seconds | LSL clock at start |
| `end_lsl_s` | number | seconds | LSL clock at end |
| `duration_s` | number | seconds | Actual duration |
| `scenario_id` | string | e.g. `ROUTE_A_CALM` | Simulator scenario |
| `traffic_density` | string | `Sparse`, `Dense` | Setting |
| `time_pressure` | string | `None`, `Timer` | Setting |
| `warmup_end_lsl_s` | number | seconds or blank | Stress only: 1-min warm-up end |
| `valid_flag` | string | `Yes`, `No`, `Pending` | Quality decision |
| `exclusion_reason` | string | code/text | If invalid |
| `notes` | string | free text | No identifiers |

### 5.4 `condition_segments.csv`

Supports the secondary 3-class analysis. One row per segment.

| Column | Type | Allowed values | Description |
|---|---|---|---|
| `segment_id` | string | `P01_S01_STRESS_HIGH` | Primary key |
| `condition_id` | string | `P01_S01_STRESS` | Foreign key |
| `segment_label` | string | `CALM`, `STRESS_WARMUP`, `STRESS_HIGH` | Protocol segment |
| `start_lsl_s` | number | seconds | Start |
| `end_lsl_s` | number | seconds | End |
| `duration_s` | number | seconds | Duration |
| `label_3class` | string | `CALM`, `STRESS_MODERATE`, `STRESS_HIGH` | Demand-level label |
| `notes` | string | free text | — |

`label_3class` is a **demand-level** label, not a clinical severity rating:
calm condition → `CALM`; first minute of stress → `STRESS_MODERATE`; remaining
stress drive → `STRESS_HIGH`. If the final protocol changes the stress timing,
update this table and the analysis plan before data collection.

### 5.5 Raw EEG (`ND_*_eeg_raw_*.csv`)

Continuous, one row per sample, one file per session. Use the original XDF as the
archive and export CSV for analysis; never edit the raw file.

| Column | Type | Units | Description |
|---|---|---|---|
| `sample_index` | integer | — | Monotonic sample number |
| `lsl_time_s` | number | seconds | LSL timestamp |
| `host_time_iso` | string | ISO 8601 | Host clock at receipt |
| `eeg_af7_uv` | number | µV | AF7 |
| `eeg_af8_uv` | number | µV | AF8 |
| `eeg_tp9_uv` | number | µV | TP9 |
| `eeg_tp10_uv` | number | µV | TP10 |
| `battery_pct` | number | % | If available |
| `signal_quality_flag` | string | `OK`, `FLAT`, `NOISY`, blank | Optional per-sample flag |
| `source_file` | string | text | Original recording name |

- Missing samples are left **blank**, not filled with zero.
- Record the actual sampling rate and channel order in `sessions.csv`.
- If OpenMuse provides additional streams (for example, PPG), store them in
  separate files; do not add them to the EEG columns without documenting.

### 5.6 Processed EEG features (`ND_*_{condition}_features_*.csv`)

One row per epoch. Channel-suffixed columns use `{channel}_{band}_{measure}`.

**Channels:** `af7`, `af8`, `tp9`, `tp10`.
**Bands:** `delta` (1–4 Hz), `theta` (4–8 Hz), `alpha` (8–13 Hz), `beta`
(13–30 Hz), `gamma` (30–45 Hz).

| Column | Type | Units | Description |
|---|---|---|---|
| `epoch_id` | string | — | `P01_S01_CALM_E0001` |
| `participant_id` | string | — | `P01` |
| `session_id` | string | — | `P01_S01` |
| `condition` | string | — | `CALM`, `STRESS` |
| `segment_label` | string | — | `CALM`, `STRESS_WARMUP`, `STRESS_HIGH` |
| `epoch_index` | integer | — | Within condition |
| `epoch_start_lsl_s` | number | seconds | Start |
| `epoch_end_lsl_s` | number | seconds | End |
| `epoch_length_s` | number | seconds | e.g. 2.0 |
| `{channel}_{band}_abs` | number | µV² | Absolute band power |
| `{channel}_{band}_rel` | number | 0–1 | Relative power (band ÷ total) |
| `{channel}_theta_beta` | number | ratio | Theta ÷ beta |
| `{channel}_alpha_theta` | number | ratio | Alpha ÷ theta |
| `frontal_alpha_asymmetry` | number | log ratio | `ln(alpha_AF8) − ln(alpha_AF7)` |
| `n_samples` | integer | — | Samples in epoch |
| `bad_channels` | string | e.g. `AF7;TP9` | Channels rejected |
| `artifact_flag` | integer | 0/1 | 1 = rejected |
| `quality_score` | number | 0–1 | Higher = better |
| `label_2class` | string | `CALM`, `STRESS` | Primary label |
| `label_3class` | string | `CALM`, `STRESS_MODERATE`, `STRESS_HIGH` | Secondary label |
| `feature_version` | string | e.g. `v1` | Processing version |

Preprocessing parameters (filter, epoch length, rejection thresholds) must be
stored in a versioned configuration file and referenced by `feature_version`.
Log-transform power features before modelling if the analysis plan specifies it.
The `label_2class` and `label_3class` columns are stored for convenience; **drop
them from the feature matrix before fitting** to prevent label leakage.

### 5.7 LSL events (`ND_*_events_*.csv`)

One row per marker.

| Column | Type | Allowed values | Description |
|---|---|---|---|
| `event_id` | string | — | Unique ID |
| `session_id` | string | — | `P01_S01` |
| `condition` | string | `BASE`, `CALM`, `STRESS`, blank | Context |
| `segment_label` | string | `CALM`, `STRESS_WARMUP`, `STRESS_HIGH`, blank | Context |
| `marker` | string | vocabulary below | Event code |
| `lsl_time_s` | number | seconds | LSL timestamp |
| `host_time_iso` | string | ISO 8601 | Host time |
| `source` | string | `SIM`, `MANUAL`, `G29`, `AUTO` | How sent |
| `value` | string | optional | Extra value |
| `notes` | string | free text | No identifiers |

**Marker vocabulary**

| Marker | Meaning |
|---|---|
| `SESSION_START` | Recording/session started |
| `BASELINE_START` | Resting baseline block started |
| `BASELINE_EO_START` / `BASELINE_EO_END` | Eyes-open baseline boundaries |
| `BASELINE_EC_START` / `BASELINE_EC_END` | Eyes-closed baseline boundaries |
| `BASELINE_END` | Resting baseline block ended |
| `PRACTICE_START` / `PRACTICE_END` | Practice drive boundaries (not analysed) |
| `PRE_Q_START` / `PRE_Q_END` | Pre-condition questionnaires |
| `CALM_START` / `CALM_END` | Calm drive boundaries |
| `POST_CALM_Q_START` / `POST_CALM_Q_END` | Post-calm questionnaires |
| `STRESS_START` | Stress drive started |
| `STRESS_WARMUP_END` | End of 1-min stress warm-up |
| `STRESS_END` | Stress drive ended |
| `POST_STRESS_Q_START` / `POST_STRESS_Q_END` | Post-stress questionnaires |
| `SSQ_POST` | Post-session sickness checklist |
| `PAUSE` | Unscheduled pause |
| `STOP_RULE` | Session stopped for safety |
| `SESSION_END` | Session ended |
| `SYNC` | Clock-alignment marker |

### 5.8 Questionnaire responses (long format)

`ND_*_questionnaires_*.csv` — one row per item response.

| Column | Type | Allowed values | Description |
|---|---|---|---|
| `response_id` | string | — | Unique ID |
| `participant_id` | string | `P01` | — |
| `session_id` | string | `P01_S01` | — |
| `timepoint` | string | `PRE`, `BASELINE`, `POST_CALM`, `POST_STRESS`, `POST` | Administration point |
| `condition` | string | `N/A`, `CALM`, `STRESS` | Context |
| `instrument` | string | `DEMO`, `STAI6`, `SAM`, `NASA_TLX`, `SSCL`, `POST_COND`, `POST_SESSION` | Questionnaire |
| `item_id` | string | e.g. `stai_01`, `valence`, `mental`, `sscl_08` | Item |
| `response_value` | number | scale-specific | Numeric response |
| `response_label` | string | text | Label if applicable |
| `administered_at_iso` | string | ISO 8601 | Time |
| `order_index` | integer | — | Presentation order |
| `scorer_id` | string | `R01` | Scorer |
| `notes` | string | free text | No identifiers |

**Item conventions**

| Instrument | Items | Scale |
|---|---|---|
| `STAI6` | `stai_01`–`stai_06` | 1–4 |
| `SAM` | `valence`, `arousal` | 1–9 |
| `NASA_TLX` | `mental`, `physical`, `temporal`, `performance`, `effort`, `frustration` | 0–100 |
| `SSCL` | `sscl_01`–`sscl_10` | 0–3 |
| `POST_COND` | `stress_0_10`, `demand_1_5`, `realism_1_5`, `engagement_1_5`, `control_1_5`, `monitor_0_10` | Mixed |
| `POST_SESSION` | `overall_1_5`, `comfort_1_5`, `tired_1_5`, `motivation_1_5` | 1–5 |

Free-text answers are stored only in the locked study file, not in the shared
analysis dataset. If quotes are used, remove names and identifying details.

### 5.9 Questionnaire scores (`ND_*_scores_*.csv`)

One row per timepoint; derived from the long table.

| Column | Type | Units | Description |
|---|---|---|---|
| `participant_id` | string | — | — |
| `session_id` | string | — | — |
| `timepoint` | string | — | `PRE`, `BASELINE`, `POST_CALM`, `POST_STRESS`, `POST` |
| `condition` | string | — | `N/A`, `CALM`, `STRESS` |
| `stai6_raw` | number | 6–24 | After reverse scoring |
| `stai6_20_80` | number | 20–80 | `raw × 20/6` |
| `sam_valence` | number | 1–9 | Higher = pleasant |
| `sam_arousal` | number | 1–9 | Higher = activated |
| `tlx_mental` … `tlx_frustration` | number | 0–100 | Six subscales |
| `tlx_raw_mean` | number | 0–100 | Mean of six |
| `sscl_total` | number | 0–30 | Sum of 10 items |
| `sscl_max_item` | number | 0–3 | Highest item |
| `stress_rating_0_10` | number | 0–10 | Post-condition |
| `demand_1_5` | number | 1–5 | Post-condition |
| `realism_1_5` | number | 1–5 | Post-condition |
| `engagement_1_5` | number | 1–5 | Post-condition |
| `control_1_5` | number | 1–5 | Post-condition |
| `scored_by` | string | `R01` | Scorer |
| `scored_date` | date | ISO 8601 | Date |
| `notes` | string | free text | No identifiers |

### 5.10 Simulator telemetry / G29 log (`ND_*_telemetry_*.csv`)

One row per sample or fixed interval (e.g. 50 Hz).

| Column | Type | Units | Description |
|---|---|---|---|
| `timestamp_lsl_s` | number | seconds | LSL time |
| `host_time_iso` | string | ISO 8601 | Host time |
| `session_id` | string | — | — |
| `condition` | string | — | `CALM`, `STRESS` |
| `segment_label` | string | — | Segment |
| `source` | string | `SIM`, `G29` | Data source |
| `speed_kph` | number | km/h | Blank if unavailable |
| `rpm` | number | rpm | Blank if unavailable |
| `throttle_pct` | number | 0–100 | — |
| `brake_pct` | number | 0–100 | — |
| `clutch_pct` | number | 0–100 | If available |
| `steering_deg` | number | degrees | Signed |
| `gear` | integer/string | — | Shifter gear |
| `lane_offset_m` | number | metres | Blank if unavailable |
| `lane_departure_flag` | integer | 0/1 | If available |
| `collision_flag` | integer | 0/1 | If available |
| `event_code` | string | text | Simulator event |

**Fallback rule:** if telemetry is unavailable, `source = G29` and only the
input channels are populated. `speed_kph`, `rpm`, `lane_offset_m`,
`lane_departure_flag`, and `collision_flag` stay blank. Do not derive vehicle
speed from wheel input.

### 5.11 Model predictions (`ND_*_predictions_*.csv`)

One row per epoch or window prediction, out-of-fold only for reported results.

| Column | Type | Allowed values | Description |
|---|---|---|---|
| `prediction_id` | string | — | Unique ID |
| `participant_id` | string | `P01` | — |
| `session_id` | string | `P01_S01` | — |
| `condition` | string | `CALM`, `STRESS` | — |
| `segment_label` | string | — | — |
| `epoch_id` | string | — | Matches features |
| `model_id` | string | e.g. `logreg_l2` | Model family |
| `model_version` | string | e.g. `v1` | Artefact version |
| `feature_version` | string | e.g. `v1` | Feature config |
| `fold_id` | string | e.g. `LOSO_P01` | Validation fold |
| `predicted_probability_stress` | number | 0–1 | Probability of stress |
| `predicted_label` | string | `CALM`, `STRESS` | Thresholded |
| `threshold` | number | 0–1 | Decision threshold |
| `calibration_method` | string | `none`, `Platt`, `isotonic` | If used |
| `created_at` | string | ISO 8601 | Timestamp |
| `git_commit` | string | hash | Code version |
| `notes` | string | free text | — |

For 3-class predictions, add `predicted_probability_moderate`,
`predicted_probability_high`, and use `predicted_label` values `CALM`,
`STRESS_MODERATE`, `STRESS_HIGH`. Do not silently mix 2-class and 3-class files;
use separate model IDs and versions.

### 5.12 Quality flags (`ND_*_quality_*.csv`)

One row per flag.

| Column | Type | Allowed values | Description |
|---|---|---|---|
| `flag_id` | string | — | Unique ID |
| `session_id` | string | — | — |
| `condition` | string | `CALM`, `STRESS`, `ALL` | — |
| `segment_label` | string | — | Optional |
| `flag_code` | string | vocabulary below | Issue type |
| `severity` | string | `Info`, `Warning`, `Critical` | Impact |
| `start_lsl_s` | number | seconds | Start |
| `end_lsl_s` | number | seconds | End |
| `description` | string | text | What happened |
| `action_taken` | string | text | What was done |
| `reviewer_id` | string | `R01` | Reviewer |
| `created_at` | string | ISO 8601 | Timestamp |

**Flag vocabulary**

| Code | Typical trigger | Default severity |
|---|---|---|
| `EEG_FLATLINE` | Channel variance near zero | Critical |
| `EEG_DROPOUT` | Missing samples > 1 s | Warning/Critical |
| `EEG_NOISE` | Excessive high-frequency or 50 Hz noise | Warning |
| `EEG_SATURATION` | Amplitude clips | Warning |
| `LOW_BATTERY` | Headset below 20% or dropouts | Warning |
| `MARKER_MISSING` | Expected marker absent | Critical for affected segment |
| `MARKER_DUPLICATE` | Same marker repeated | Info/Warning |
| `CLOCK_DRIFT` | Sync offset > 1 s | Critical for alignment |
| `SHORT_CONDITION` | Drive < 5 min | Warning |
| `QUESTIONNAIRE_MISSING` | Incomplete required form | Warning |
| `SIM_CRASH` | Simulator freeze/crash | Critical |
| `G29_DISCONNECT` | Wheel/pedal dropout | Critical |
| `MOTION_SICKNESS` | Symptoms reported | Warning/Critical |
| `STOP_RULE` | Session stopped for safety | Critical |
| `PROTOCOL_DEVIATION` | Settings/procedure changed | Warning |
| `OTHER` | Anything else | Info |

### 5.13 Exclusions (`exclusions.csv`)

| Column | Type | Allowed values | Description |
|---|---|---|---|
| `exclusion_id` | string | — | Unique ID |
| `participant_id` | string | — | — |
| `session_id` | string | — | Optional |
| `condition` | string | `CALM`, `STRESS`, `ALL` | Optional |
| `stage` | string | `Screening`, `Recording`, `Analysis` | When decided |
| `reason_code` | string | e.g. `E3_HEALTH`, `Q_EEG_QUALITY` | Code |
| `reason_text` | string | text | Brief, no identifiers |
| `decision` | string | `Exclude condition`, `Exclude session`, `Exclude participant`, `Keep with flag` | Outcome |
| `reviewer_id` | string | `R01` | Reviewer |
| `date` | date | ISO 8601 | Date |
| `notes` | string | free text | — |

### 5.14 Live dashboard session files

The live dashboard writes one continuous session to `data/raw/`:

| File | Contents |
|---|---|
| `<session_id>_eeg_raw.csv` | `sample_index`, `lsl_time_s`, `host_time_iso`, `af7`, `af8`, `tp9`, `tp10`, `segment_label`, `stage_index` (protocol stage per sample; blank in legacy manual sessions) |
| `<session_id>_features.csv` | 2-second rolling relative band power, TBR, alpha/sum, high-frequency ratio, anxiety heuristic, signal quality, channel quality |
| `<session_id>_markers.csv` | `event_index`, `marker`, `label`, `lsl_time_s`, `host_time_iso`, `source`, `session_id` (includes `PROTOCOL_<STAGE>_START/END` transitions and driving `CALM/STRESS` markers) |
| `<session_id>_session.json` | Session name, participant, notes, stream details, counts, segments, markers, reconnect gaps, protocol summary/transitions |

Start/End Segment writes the condition markers used by
`analysis/build_features.py`:

```text
CALM_START / CALM_END
STRESS_START / STRESS_END
BASELINE_START / BASELINE_END
PRACTICE_START / PRACTICE_END
SEGMENT_START / SEGMENT_END
```

The dashboard also writes `STREAM_CONNECTED`, `STREAM_LOST`,
`SIGNAL_GAP_START`, `SIGNAL_GAP_END`, `SESSION_START`, and `SESSION_END`.
Do not run `tools/lsl_marker.py` at the same time as the dashboard; both create
a `NeuroDrive_Markers` stream.

## 6. Derived labels and variables

| Variable | Definition | Use |
|---|---|---|
| `label_2class` | `CALM` (calm condition) vs `STRESS` (stress condition) | Primary classification |
| `label_3class` | `CALM`, `STRESS_MODERATE` (first minute), `STRESS_HIGH` (remaining 5 min) | Secondary sensitivity analysis |
| `stai6_raw` | Sum of six STAI-6 items after reversing items 1, 4, 5 | Manipulation check |
| `stai6_20_80` | `stai6_raw × 20/6` | Comparable 20–80 scale |
| `sam_valence` / `sam_arousal` | 1–9 ratings, not summed | Manipulation check |
| `tlx_raw_mean` | Mean of six NASA-TLX subscales | Workload |
| `sscl_total` | Sum of 10 SSQ-style items | Safety/quality covariate |
| `stress_rating_0_10` | Post-condition stress rating | Manipulation check |
| `driving_performance` | Pre-specified telemetry metrics (see analysis plan) | Secondary correlation |

Labels come from the experimental condition/segment, never from EEG features.
Questionnaire scores may be used as manipulation-check outcomes or covariates,
not as training labels for the primary model.

## 7. Data flow

```text
Muse S Athena
   -> OpenMuse
   -> LSL EEG stream ─────────────┐
                                  ├-> LabRecorder / session recorder -> raw EEG
Marker script / simulator ────────┤                                  -> event log
G29 logger (fallback) ────────────┘
Simulator telemetry (if available) -> telemetry log
Questionnaires (paper/digital) -> scored response table
        |
        v
Cleaning + epoching (versioned config) -> epoch/feature tables
        |
        v
Labels + quality flags -> frozen analysis dataset
        |
        v
LOSO models -> out-of-fold predictions -> metrics/tables/figures
```

## 8. Data quality and missing-data conventions

- **Blank = missing.** Do not use `0` for missing EEG, questionnaire, or
  telemetry values. Use `NA` only for "not applicable" in categorical fields and
  document it.
- **Raw data are never overwritten.** All cleaning is scripted and writes a new
  version.
- **Condition validity:** at least 70% of 2-second epochs pass artifact checks,
  start/end markers are present, the drive is at least 5 minutes, and the
  required questionnaires are complete. Otherwise flag and review.
- **Session validity:** both conditions valid and the participant completed
  consent and safety checks. A session can be partially valid; record which
  condition is usable.
- **Artifact rejection:** pre-specified amplitude, flatline, and channel
  correlation checks; record thresholds in the feature config.
- **Synchronisation:** use `SYNC` markers at the start and end. If the estimated
  offset is greater than 1 second, flag `CLOCK_DRIFT` and do not use the affected
  windows without a documented correction.
- **Questionnaires:** if a required STAI-6 item is missing, do not compute a
  total; mark the form incomplete. For other scales, follow the pre-specified
  scoring rule and record any imputation.
- **Double scoring:** score at least 10% of forms twice; resolve discrepancies
  before freezing.

## 9. Git safety — what must never be committed

**Never commit any of the following:**

- Names, initials, phone numbers, email addresses, IC/passport numbers, student
  IDs, home addresses, or signatures.
- The filled contact log, filled screening tracker, filled schedule, consent
  forms, or any document linking a participant ID to a person.
- Raw EEG (`*.xdf`, `*.edf`, `*.bdf`, `*.fif`, `*.set`, `*.vhdr`, `*.vmrk`,
  `*.eeg`), raw marker logs, or raw telemetry.
- Questionnaire responses or scores containing participant-level data.
- Model predictions tied to a participant, or any analysis dataset with rows
  that could identify a person.
- Screenshots, photos, or videos of participants or screens containing their
  data.
- Encryption keys, passwords, `.env` files, or access tokens for the study
  drive.
- Any file under `study_data/`, `data/study/`, or the encrypted study-data root.

**Recommended `.gitignore` additions** (add to the repository's `.gitignore`;
this pack does not modify it):

```gitignore
# Study data — never commit
study_data/
data/study/
*.xdf
*.edf
*.bdf
*.fif
*.set
*.vhdr
*.vmrk
*.eeg
*_eeg_raw_*.csv
*_events_*.csv
*_telemetry_*.csv
*_questionnaires_*.csv
*_scores_*.csv
*_features_*.csv
*_predictions_*.csv
*_quality_*.csv
*_session_*.json
```

> Patterns such as `*consent*` are deliberately **not** used, because they would
> also ignore the blank template `study/07_consent_information_sheet.md`. Keep
> ignore rules scoped to the data folders and file types.

**Before every commit:**

1. Run `git status` and `git diff --cached`.
2. Confirm that only documents/templates/code are staged.
3. Never use `git add -f` on a data file.
4. If identifiable or sensitive data were committed by mistake, stop, notify
   `Asst. Prof. Ts. Dr. Dini Oktarina Dwi Handayani` and the ethics office, remove the data from history with
   an approved tool, and rotate any exposed credentials. A normal delete commit
   is not enough because the data remain in history.

## 10. Storage, backup, and access

| Control | Requirement |
|---|---|
| Encryption | Full-disk or container encryption (BitLocker/VeraCrypt) for the study root and backups |
| Access | Named researcher and supervisor accounts only; no shared passwords |
| Paper forms | Locked cabinet in `[LAB LOCATION]`; consent forms separate from data |
| Transfer | Encrypted USB drive or approved institutional storage; never WhatsApp/email for raw data |
| Backup | 3-2-1: working copy, encrypted local backup, encrypted offline backup; verify restore |
| Integrity | SHA-256 manifest for raw files and the frozen analysis dataset |
| Retention | `[RETENTION PERIOD]`, then secure deletion with a deletion log |
| Incident | Report suspected loss/breach to `Asst. Prof. Ts. Dr. Dini Oktarina Dwi Handayani` and the ethics office immediately |

## 11. Data freeze and versioning

Before modelling, create a **frozen analysis dataset**:

```text
09_manifests/
├── data_freeze_v1_manifest.csv   # file, sha256, rows, columns, created_at
├── data_freeze_v1_readme.md      # inclusion/exclusion decisions, counts
└── code_commit.txt               # git commit hash used to build the freeze
```

- `data_freeze_v1` is read-only. Any correction creates `v2` with a change note.
- The analysis plan and feature configuration are frozen before looking at
  outcome results.
- Model predictions record `model_version`, `feature_version`, and `git_commit`.
- Report the freeze version and exclusion counts in the FYP report.

## 12. Assumptions and open items

- Muse S Athena provides four EEG channels (AF7, AF8, TP9, TP10); if the final
  firmware/OpenMuse build exposes different channels or rates, record the actual
  values and extend the schema rather than repurposing columns.
- One session per participant (`S01`). A repeat session requires ethics/supervisor
  approval and a new `S02` ID.
- Simulator telemetry is not yet confirmed. The fallback is G29 input logging
  plus manual LSL markers; vehicle-state fields remain blank in that case.
- No video or audio is collected. If this changes, update the consent form,
  information sheet, and data dictionary before recording.
- Questionnaire copyright/permission status must be confirmed before data
  collection; see `06_questionnaire_pack.md`.
- `[ETHICS APPROVAL NO.]`, `[RETENTION PERIOD]`, and `[DATA FREEZE DATE]` must be
  completed before the first session.
