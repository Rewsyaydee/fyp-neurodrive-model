# NeuroDrive Session Data Quality Audit

Automated audit of the session recordings used by the NeuroDrive FYP2 prototype. The report is generated from the data itself; it is not a clinical validation and it does not modify the dataset.

- **Generated (UTC):** 2026-12-08T02:37:45+00:00
- **Script:** `analysis/data_audit.py`
- **Data directory:** `data`
- **Database:** `data/sessions.db`
- **Model metrics:** `artifacts/models/model_metrics.json`
- **Privacy:** participant names are never printed; only aggregate counts are reported.
- **Environment:** Python 3.14.6; standard library only.

## 1. Executive summary

The corpus contains **38 CSV files** and a **29-session SQLite database**. Only **30 CSVs contain data rows**; **8 are header-only**. After schema classification, the usable corpus is **27 raw telemetry files** and **3 band-power files**.

- Raw telemetry: **579,817 rows**, **2,281.2 s** total (sum of per-file spans), with **23 current 22-column files** at 250–257 Hz and **4 older 15-column files** at roughly 63–86 Hz.
- Band-power: **796 rows**, of which **756** carry a signal label and **40** are `no signal`; no rows have a blank label.
- Sessions database: **29 sessions**, **2,089 window rows**, **24 sessions with windows** and **5 without**.
- **16 data-quality flags** were raised, including **2 critical** and **7 high-severity** items.

**Headline findings.**

1. **The band-power target is not independent of the features.** The recorded `anxiety` score can be reconstructed from the same-row `delta/theta/alpha/beta/gamma` band powers using the production formula (n=756, median absolute error=5.06e-07, maximum absolute error=2.2e-05). The `anxiety_label` is then a fixed threshold of that score. Supervised prediction of either target from these features is circular.
2. **The stored 100% model result is not usable as a study result.** `model_metrics.json` reports accuracy = 1.000 and macro F1 = 1.000, and its class supports match the `session_data` label counts exactly. No classifier training script is present, and the only training script in the repository produces a regressor with a different metric schema. This is a leakage warning and a reproducibility gap.
3. **The SQLite corpus is dominated by test/demo fixtures and schema drift.** 22 of 29 session records carry test/demo-style participant labels; 361 of 2089 windows contain raw ADC-scale feature values (mostly Baseline), and the DB contains several different feature-key sets.
4. **Signal and timestamp hygiene need work before modelling.** 8 CSVs are empty, raw EEG contains both zero-dropouts and 1450-count rails, sampling rates differ between recording generations, and `timestamp_epoch` is sometimes Unix time and sometimes a relative device clock.

## 2. Inventory and schema groups

All files are named `neurodrive_session_<YYYYMMDD_HHMM>.csv`. The raw and band tables below show the short stamp only; the empty-file table shows full names. A header signature is the first eight hex characters of a SHA-1 over the ordered column names.

| Signature | Schema | Files | Non-empty | Rows |
|---|---|---|---|---|
| 460ec48f | Band-power / anxiety estimate (11 columns) | 6 | 0 | 0 |
| 8f06e09f | Band-power / anxiety estimate (16 columns) | 4 | 3 | 796 |
| e97ef987 | Raw OpenMuse telemetry (15 columns) | 4 | 4 | 940 |
| 93401c8a | Raw OpenMuse telemetry (22 columns) | 24 | 23 | 578,877 |

**Schema drift:** 4 distinct header signatures were observed. The raw generation moved from a 15-column header (Timestamp + EEG + fNIRS/PPG + ACC/GYRO) to a 22-column header (adding quaternion and Euler orientation). The band-power generation moved from 11 columns (no `beta`, no derived ratios) to 16 columns. The empty files span both generations: 8 header-only files in total.

### 2.1 Header-only files

| File | Schema | Columns | Size (bytes) |
|---|---|---|---|
| neurodrive_session_20260513_2022.csv | Raw OpenMuse telemetry (22 columns) | 22 | 176 |
| neurodrive_session_20260530_230218.csv | Band-power / anxiety estimate (11 columns) | 11 | 109 |
| neurodrive_session_20260530_230320.csv | Band-power / anxiety estimate (11 columns) | 11 | 109 |
| neurodrive_session_20260530_231421.csv | Band-power / anxiety estimate (11 columns) | 11 | 109 |
| neurodrive_session_20260530_231819.csv | Band-power / anxiety estimate (11 columns) | 11 | 109 |
| neurodrive_session_20260531_075639.csv | Band-power / anxiety estimate (11 columns) | 11 | 109 |
| neurodrive_session_20260531_225555.csv | Band-power / anxiety estimate (11 columns) | 11 | 109 |
| neurodrive_session_20261111_172325.csv | Band-power / anxiety estimate (16 columns) | 16 | 178 |

These files contain a valid header but zero data rows. They should be excluded from row counts and treated as failed/aborted captures, not as evidence of the corresponding condition.

## 3. Raw telemetry audit

Definitions: **duration** is `max(Timestamp) − min(Timestamp)`; **median rate** is `1 / median(positive timestamp difference)`; **nominal rate** is inferred as the nearest common device rate within 8% of the median (otherwise the rounded median) because no sampling-rate metadata is recorded; **gap** is a positive timestamp difference greater than 0.1 s. **EEG zero/rail** is computed over the four EEG channels only and uses the rail rule `abs(abs(value) − 1450) ≤ 1e-6`. `Missing %` is over all measurement cells and therefore rises when optional sensors are blank.

| File | Cols | Rows | Duration (s) | Median Hz | Nominal Hz | Gaps >0.1 s | dt ≤0 | EEG zero % | EEG rail % | Missing % |
|---|---|---|---|---|---|---|---|---|---|---|
| 20260408_1054 | 15 | 166 | 2.6 | 63.1 | 64 | 0 | 0 | 32.4% | 6.2% | 50.0% |
| 20260408_1103 | 15 | 166 | 2.7 | 62.9 | 64 | 1 | 0 | 48.2% | 4.8% | 50.0% |
| 20260408_1126 | 15 | 303 | 3.3 | 85.5 | 86 | 0 | 0 | 13.9% | 5.4% | 35.6% |
| 20260408_2152 | 15 | 305 | 3.4 | 85.5 | 86 | 0 | 0 | 3.8% | 3.4% | 35.8% |
| 20260409_1743 | 22 | 23,872 | 93.2 | 256.2 | 256 | 0 | 0 | 10.2% | 5.3% | 81.0% |
| 20260414_2243 | 22 | 18,368 | 72.2 | 254.3 | 256 | 0 | 5 | 1.8% | 0.3% | 81.0% |
| 20260414_2314 | 22 | 11,138 | 43.4 | 256.5 | 256 | 0 | 0 | 10.8% | 9.4% | 81.0% |
| 20260415_2305 | 22 | 13,888 | 54.2 | 256.5 | 256 | 0 | 0 | 2.7% | 0.5% | 81.0% |
| 20260415_2321 | 22 | 27,141 | 105.8 | 256.5 | 256 | 0 | 0 | 2.3% | 1.6% | 66.7% |
| 20260415_2325 | 22 | 18,176 | 70.9 | 256.4 | 256 | 0 | 0 | 7.2% | 5.6% | 81.0% |
| 20260415_2334 | 22 | 384 | 1.5 | 256.3 | 256 | 0 | 0 | 21.2% | 19.7% | 81.0% |
| 20260416_0108 | 22 | 10,944 | 42.7 | 256.2 | 256 | 0 | 0 | 1.9% | 0.1% | 81.0% |
| 20260416_0125 | 22 | 67,328 | 265.6 | 253.4 | 256 | 0 | 8 | 1.9% | 0.8% | 81.0% |
| 20260416_1420 | 22 | 9,664 | 37.9 | 255.4 | 256 | 0 | 0 | 7.6% | 7.4% | 19.9% |
| 20260505_2351 | 22 | 7,552 | 29.4 | 256.7 | 256 | 0 | 1 | 4.6% | 1.0% | 81.0% |
| 20260505_2355 | 22 | 7,744 | 30.4 | 255.0 | 256 | 0 | 0 | 7.0% | 4.3% | 81.0% |
| 20260506_1700 | 22 | 12,352 | 49.6 | 249.8 | 250 | 0 | 3 | 21.0% | 18.7% | 81.0% |
| 20260506_1705 | 22 | 12,608 | 49.3 | 255.9 | 256 | 0 | 0 | 9.1% | 8.1% | 81.0% |
| 20260506_1709 | 22 | 66,960 | 261.0 | 256.5 | 256 | 0 | 0 | 10.3% | 11.2% | 81.0% |
| 20260507_1751 | 22 | 52,640 | 206.6 | 254.9 | 256 | 0 | 0 | 5.4% | 6.3% | 81.0% |
| 20260511_1618 | 22 | 4,962 | 19.5 | 254.4 | 256 | 0 | 0 | 8.3% | 11.3% | 81.0% |
| 20260511_1621 | 22 | 113,792 | 446.4 | 254.9 | 256 | 0 | 0 | 9.7% | 11.0% | 81.0% |
| 20260513_1529 | 22 | 18,752 | 73.7 | 254.6 | 256 | 0 | 1 | 15.8% | 9.7% | 5.3% |
| 20260513_1532 | 22 | 8,578 | 33.7 | 255.0 | 256 | 0 | 0 | 0.1% | 0.1% | 81.0% |
| 20260513_1537 | 22 | 15,296 | 60.1 | 254.6 | 256 | 0 | 1 | 0.0% | 0.0% | 81.0% |
| 20260513_1540 | 22 | 14,498 | 56.9 | 254.7 | 256 | 0 | 0 | 0.0% | 0.0% | 81.0% |
| 20260513_1553 | 22 | 42,240 | 165.6 | 255.0 | 256 | 0 | 0 | 6.0% | 5.9% | 81.0% |

Across the 27 non-empty raw files, the median sampling rate ranges from 62.9 to 256.7 Hz. The 23 current 22-column files are consistent with a 256 Hz Muse stream (some near 250 Hz); the 4 older 15-column files are near 63–86 Hz. A fixed 256 Hz assumption would therefore mis-scale the older files.

The high `Missing %` values in many 22-column files come from optional fNIRS/PPG/IMU columns that are almost entirely blank, not from missing EEG: pooled EEG missingness is 0.0%.

The largest positive timestamp gap is 0.101 s (20260408_1103); total `dt ≤ 0` steps across all raw files = 19. Gaps larger than 1 s: 0.

### 3.1 Per-channel EEG zero and rail fractions

Each cell is `zero % / rail %` for that file and channel. Values are computed over parsed numeric samples only; missing samples are excluded.

| File | AF7 | AF8 | TP9 | TP10 |
|---|---|---|---|---|
| 20260408_1054 | 30.7% / 3.0% | 37.3% / 4.2% | 31.9% / 11.4% | 29.5% / 6.0% |
| 20260408_1103 | 54.8% / 2.4% | 50.0% / 7.2% | 46.4% / 4.8% | 41.6% / 4.8% |
| 20260408_1126 | 9.2% / 2.3% | 15.2% / 10.2% | 21.1% / 6.6% | 9.9% / 2.6% |
| 20260408_2152 | 0.0% / 0.0% | 0.0% / 0.0% | 15.1% / 13.8% | 0.0% / 0.0% |
| 20260409_1743 | 4.1% / 0.5% | 8.0% / 3.9% | 23.3% / 16.2% | 5.4% / 0.8% |
| 20260414_2243 | 3.5% / 0.3% | 1.1% / 0.3% | 1.6% / 0.3% | 1.0% / 0.3% |
| 20260414_2314 | 17.5% / 16.8% | 4.0% / 0.5% | 6.9% / 2.0% | 14.8% / 18.4% |
| 20260415_2305 | 2.0% / 0.3% | 2.0% / 0.5% | 4.5% / 0.8% | 2.2% / 0.4% |
| 20260415_2321 | 1.0% / 0.3% | 0.5% / 0.1% | 1.2% / 0.2% | 6.4% / 5.7% |
| 20260415_2325 | 7.8% / 4.9% | 7.5% / 4.8% | 6.6% / 6.4% | 7.0% / 6.3% |
| 20260415_2334 | 19.3% / 21.6% | 18.0% / 22.7% | 23.2% / 17.7% | 24.5% / 16.7% |
| 20260416_0108 | 2.2% / 0.1% | 1.4% / 0.1% | 1.8% / 0.1% | 2.0% / 0.0% |
| 20260416_0125 | 1.1% / 0.1% | 0.6% / 0.1% | 5.0% / 2.8% | 1.0% / 0.1% |
| 20260416_1420 | 2.5% / 0.7% | 4.5% / 3.5% | 16.4% / 20.4% | 7.0% / 4.9% |
| 20260505_2351 | 4.2% / 0.9% | 2.3% / 0.3% | 6.3% / 2.2% | 5.5% / 0.5% |
| 20260505_2355 | 4.1% / 0.7% | 4.0% / 0.6% | 14.7% / 12.2% | 5.0% / 3.7% |
| 20260506_1700 | 20.5% / 21.6% | 24.2% / 17.3% | 22.9% / 13.5% | 16.5% / 22.2% |
| 20260506_1705 | 18.2% / 22.3% | 4.1% / 0.7% | 7.0% / 3.8% | 7.1% / 5.5% |
| 20260506_1709 | 19.3% / 20.5% | 1.0% / 0.4% | 3.0% / 2.4% | 18.0% / 21.2% |
| 20260507_1751 | 2.5% / 1.4% | 1.4% / 0.3% | 3.1% / 0.4% | 14.5% / 23.0% |
| 20260511_1618 | 12.9% / 17.8% | 2.6% / 0.6% | 3.8% / 0.8% | 13.9% / 26.1% |
| 20260511_1621 | 12.5% / 14.3% | 2.8% / 2.2% | 10.5% / 10.1% | 12.9% / 17.3% |
| 20260513_1529 | 13.2% / 6.4% | 15.7% / 6.4% | 16.2% / 10.7% | 18.1% / 15.2% |
| 20260513_1532 | 0.0% / 0.0% | 0.0% / 0.0% | 0.2% / 0.1% | 0.1% / 0.4% |
| 20260513_1537 | 0.0% / 0.0% | 0.0% / 0.0% | 0.0% / 0.0% | 0.0% / 0.0% |
| 20260513_1540 | 0.0% / 0.0% | 0.0% / 0.0% | 0.0% / 0.0% | 0.0% / 0.0% |
| 20260513_1553 | 11.3% / 11.5% | 0.8% / 0.1% | 1.9% / 0.4% | 9.9% / 11.4% |

**Pooled per-channel totals (all raw files):**

| Channel | Parsed samples | Zero % | Rail % | Missing % |
|---|---|---|---|---|
| EEG_AF7 | 579,817 | 8.4% | 8.0% | 0.0% |
| EEG_AF8 | 579,817 | 3.0% | 1.6% | 0.0% |
| EEG_TP9 | 579,817 | 6.8% | 4.9% | 0.0% |
| EEG_TP10 | 579,817 | 9.4% | 11.1% | 0.0% |
| All EEG | 2,319,268 | 6.9% | 6.4% | 0.0% |

The EEG columns are uncentred: typical values sit in the hundreds (approximately 700–900) rather than around zero, and 1450 behaves as an upper rail. This is consistent with raw ADC/count-like values rather than calibrated microvolts. The header does not document units, so this must be confirmed before any amplitude-based feature or clinical claim.

## 4. Band-power audit

Band-power files are audited separately because their schema and cadence differ from raw telemetry. **Signal rows** are rows whose label is neither blank nor `no signal`. Medians in this section use signal rows only.

| File | Rows | Duration (s) | Median interval (s) | high | medium | low | no signal | Epoch−ISO span (s) |
|---|---|---|---|---|---|---|---|---|
| 20260530_230218 | 0 | — | — | — | — | — | — | header only |
| 20260530_230320 | 0 | — | — | — | — | — | — | header only |
| 20260530_231421 | 0 | — | — | — | — | — | — | header only |
| 20260530_231819 | 0 | — | — | — | — | — | — | header only |
| 20260531_075639 | 0 | — | — | — | — | — | — | header only |
| 20260531_225555 | 0 | — | — | — | — | — | — | header only |
| 20260601_225359 | 28 | 27.4 | 0.614 | 0 | 0 | 0 | 28 | 0.018 |
| 20261021_124335 | 349 | 20.4 | 0.054 | 276 | 64 | 0 | 9 | 0.030 |
| 20261111_164102 | 419 | 62.7 | 0.194 | 64 | 352 | 0 | 3 | 0.245 |
| 20261111_172325 | 0 | — | — | — | — | — | — | header only |

### 4.1 Label distribution

| Label | Rows | Share of all band rows |
|---|---|---|
| medium | 416 | 52.3% |
| high | 340 | 42.7% |
| no signal | 40 | 5.0% |

No blank labels were found in non-empty band files (0 blank rows), but 40 rows carry the explicit `no signal` label (5.0% of all band rows). The CSVs contain no `low` and no `baseline` rows, so the CSV label space is not the same as the DB label space.

### 4.2 Band-power medians and anxiety distribution

| Band / derived value | Median (signal rows) |
|---|---|
| delta | 58.999 |
| theta | 8.829 |
| alpha | 2.475 |
| beta | 11.780 |
| gamma | 7.781 |

Anxiety over signal rows: n=756, median=63.55, IQR=53.34–78.79, range=43.16–99.68. The observed range never enters the `low` band (<33), which is consistent with the absence of low labels.

`heart_rate` is nonzero in **0** of 796 band rows; it is effectively absent.

### 4.3 Target-derivation check (leakage)

The production heuristic in `anxiety_calculator.py` computes the anxiety score from theta/beta, alpha/sum, high-frequency and slow-wave ratios. The audit re-implements that formula and compares it with the recorded `anxiety` column:

| Check | Result |
|---|---|
| Rows compared | 756 |
| Median absolute reconstruction error | 5.06e-07 |
| Maximum absolute reconstruction error | 2.2e-05 |
| Share within 1e-6 | 73.9% |
| Share within 1e-3 | 100.0% |
| Label/threshold agreement | 100.0% (756/756) |

This is a deterministic reconstruction, not a learned relationship. Consequently, `anxiety` and `anxiety_label` in these CSVs are derived columns, and any classifier trained on the same-row band powers to predict them is solving a circular task. Such a model cannot be interpreted as detecting anxiety.

### 4.4 Timestamp semantics

Observed `timestamp_epoch` scales: `{'relative_clock': 2, 'unix_epoch_like': 1}`. The 2026-10-21 file stores Unix-epoch seconds; the 2026-06-01 and 2026-11-11 files store a relative device clock. `timestamp_iso` is present in all files and is the only comparable time field. Epoch/ISO span differences are shown in the table above; they are small for the Unix-like file and reflect drift for the relative-clock files.

## 5. SQLite session database

Database: `data/sessions.db`. It was opened read-only. Participant names were used only to compute counts and are not included in this report or the JSON summary.

### 5.1 Schema and table sizes

| Table | Rows | Columns | Column names |
|---|---|---|---|
| session_data | 2,089 | 6 | id, session_id, window_index, timestamp_seconds, anxiety_label, feature_json |
| sessions | 29 | 11 | id, timestamp, participant_name, age, driving_experience, self_reported_anxiety, condition, duration_seconds, avg_anxiety_score, peak_anxiety, feature_data_json |

### 5.2 Sessions summary

| Metric | Value |
|---|---|
| Session records | 29 |
| Distinct participant labels | 20 |
| Likely test/demo records | 22 (75.9%) |
| Conditions | {'Baseline': 20, 'Calm Driving': 5, 'Stressful Driving': 4} |
| Driving experience | {'Beginner': 16, 'Expert': 4, 'Intermediate': 9} |
| Self-reported anxiety | {'Low': 9, 'Medium': 20} |
| Peak anxiety labels | {'High': 5, 'Low': 15, 'Medium': 9} |
| Age (median, range) | 22 (20–29) |
| Duration, s (median, IQR, range) | 150; 89–180; 5–240 |
| Total recorded duration, s | 3,999 |
| Sessions shorter than 30 s | 6 |
| Average anxiety score (median, range) | 0 (0–1.200) |
| Sessions with average anxiety = 0 | 15 of 29 |
| Distinct session timestamps | 16 |
| Maximum records sharing one timestamp | 10 |
| Timestamps (min–max) | 2026-04-05T14:36:12+00:00 – 2026-05-23T20:15:26+00:00 |
| Sessions with no usable feature payload (≤20 chars) | 6 |

The concentration of identical timestamps, repeated scenario templates, and test/demo-style labels is consistent with fixture/simulated records rather than independent participant sessions. Because names are redacted, the exact composition is available only as aggregate counts in the JSON summary.

### 5.3 Window-level data (`session_data`)

| Metric | Value |
|---|---|
| Window rows | 2,089 |
| Sessions with window rows | 24 |
| Sessions without window rows | 5 |
| Window label counts | {'Baseline': 377, 'High': 96, 'Low': 1176, 'Medium': 440} |
| Distinct feature-key sets | 4 |
| Exact duplicate feature vectors | 14 |
| Single-label sessions | 10 of 24 |
| Windows with \|feature\| > 100 | 361 ({'Baseline': 361}) |
| Maximum \|feature\| | 1.45e+09 |
| JSON parse errors | 0 |

**Feature payload variants.** The feature JSON is not one stable schema. The largest variants are:

| Rows | Key count | Keys |
|---|---|---|
| 990 | 16 | FAA, TBR, af7_a, af7_b, af8_a, af8_b, alpha_band, alpha_front, beta_asym, beta_band, beta_frontal, delta, gamma_band, temp_asym, theta, theta_band |
| 720 | 11 | FAA, TBR, af7_a, af7_b, af8_a, af8_b, alpha_front, beta_asym, beta_frontal, temp_asym, theta |
| 377 | 5 | FAA, TBR, alpha_front, beta_frontal, temp_asym |
| 2 | 1 | FAA |

ADC-scale values are concentrated in Baseline-labelled windows: 361 of 377 Baseline windows have at least one |feature| > 100 ({'Baseline': 361}). The other labels contain values in a small normalized range, so a classifier can separate Baseline from the rest on value scale alone; this is a shortcut, not physiology.

**Condition × window-label cross-tab.**

| Condition | Baseline | High | Low | Medium | Total |
|---|---|---|---|---|---|
| Baseline | 377 | 1 | 746 | 140 | 1264 |
| Calm Driving | 0 | 0 | 305 | 175 | 480 |
| Stressful Driving | 0 | 95 | 125 | 125 | 345 |

Condition does not map cleanly onto window label: the `Baseline` condition contributes 377 `Baseline` windows, 746 `Low`, 140 `Medium` and 1 `High` windows. Condition and target therefore need an explicit, documented mapping before either is used as a supervised label.

### 5.4 Database ↔ CSV linkage

There is no session UUID, CSV filename, participant code, or device identifier in either the `sessions` table or the CSV headers. Raw CSV timestamps are LSL-style relative clocks without a date. The database and the CSV corpus therefore cannot be joined row-for-row from the data alone; any linkage requires external recording notes. The database has 29 session rows, while the CSV corpus has 38 files, so the two collections are not one-to-one in size either.

## 6. Model metrics and leakage assessment

| Metric | Reported value |
|---|---|
| Accuracy | 1.0000 |
| Macro F1 | 1.0000 |
| CV accuracy | 0.9799 ± 0.0019 |
| Evaluation rows (support) | 2,089 |
| Classes | Baseline, High, Low, Medium |
| Class support | {'Baseline': 377, 'High': 96, 'Low': 1176, 'Medium': 440} |
| Largest/smallest class ratio | 12.25 |
| Confusion matrix diagonal only | True |
| Supports match session_data exactly | True |
| Feature names match session_data | True |

**Why this is a leakage warning, not a result.**

- Perfect test accuracy (1.000), macro F1 = 1.000, and a diagonal-only confusion matrix are reported for a four-class problem.
- Test accuracy (1.0000) is higher than the reported cross-validation mean (0.9799 ± 0.0019); the 0.0201 gap is unexplained.
- Class supports are imbalanced (96 to 1176; ratio 12.25:1), yet every minority class is classified perfectly.
- The reported class supports match the sessions.db session_data label counts exactly, identifying session_data as the evaluation source.
- Every feature name in model_metrics.json occurs in the sessions.db feature_json payloads; the CSV band-power schema does not use these names.
- No classifier training script is present in the repository, so the reported metrics cannot be reproduced from the checked-in code.
- The only model-training script in the repository trains a RandomForestRegressor and writes a different metric schema ('rmse', 'r2_score', etc.), not the classifier metrics stored here.
- The metrics file lacks provenance fields: data_hash, dataset, dataset_hash, feature_names, git_commit, n_samples, seed, split, split_method, trained_at.

The feature-importance names (`FAA`, `beta_frontal`, `beta_asym`, `theta`, `af7_a`, `TBR`, `temp_asym`, `alpha_front`) match the `session_data.feature_json` keys, and the class supports match the `session_data` label counts exactly. The CSV band-power corpus has only 756 signal rows, so the 2,089-window metrics cannot be reproduced from it. The metrics are therefore internally consistent with the database, but not with the CSV band-power schema and not reproducible from checked-in code. The 377 five-key Baseline windows lack `beta_asym`, `theta` and `af7_a`, so an eight-feature model also requires an undocumented imputation step. The 100% score should be omitted from the paper or reported only as a failed/leaky baseline with an explicit explanation.

## 7. Data-quality flags

Severity is defined as follows: **Critical** invalidates a reported scientific claim; **High** materially biases analysis or prevents reuse; **Medium** requires cleaning, harmonization, or metadata; **Low** is a documentation/quality improvement.

| ID | Severity | Area | Finding |
|---|---|---|---|
| DQ-01 | Critical | Target leakage | Recorded anxiety and anxiety_label are deterministic functions of the recorded band-power features, so supervised prediction of anxiety from those features is circular. |
| DQ-02 | Critical | Model metrics | model_metrics.json reports a perfect four-class result; it must be treated as a leakage/unreproducibility warning, not a study result. |
| DQ-03 | High | Metrics provenance | The metrics file is derived from sessions.db session_data, not from the CSV band-power corpus; the repository does not contain the classifier training code. |
| DQ-04 | High | Sampling frame | The sessions table contains many likely test/demo records and duplicated scenario templates, so it is not a representative participant sample. |
| DQ-05 | High | Feature integrity | session_data mixes normalized features with raw ADC-scale values, especially for Baseline windows, which creates a trivial shortcut for any classifier. |
| DQ-06 | High | Completeness | A substantial fraction of CSV files contain headers but no data rows, so the usable session count is much lower than the file count. |
| DQ-07 | High | Split leakage risk | session_data windows are strongly autocorrelated and sometimes duplicated; a row-wise random train/test split would leak adjacent windows across splits. |
| DQ-08 | High | Raw EEG quality | Raw EEG contains zero-dropout and rail/saturation samples; these must be rejected or interpolated before feature extraction. |
| DQ-09 | High | Timestamp consistency | timestamp_epoch changes meaning between band-power files: some files store Unix-epoch seconds while others store a relative device clock. |
| DQ-10 | Medium | Sensor validity | The heart_rate column is zero for every band-power row, so it cannot be used as a physiological covariate or feature. |
| DQ-11 | Medium | Label coverage | The band-power CSVs cover only medium/high anxiety plus no-signal rows; low and baseline classes are absent. |
| DQ-12 | Medium | Schema drift | Multiple incompatible CSV headers coexist (old/new raw and old/new band-power), and session_data contains several feature-key sets. |
| DQ-13 | Medium | Sampling rate | Raw files were recorded at different sampling rates, so naive pooling mixes incompatible time axes. |
| DQ-14 | Medium | Database completeness | Some sessions have metadata but no window-level rows; session-level and window-level analyses therefore use different sample sizes. |
| DQ-15 | Medium | Traceability | There is no explicit key linking SQLite sessions to CSV recordings, and raw CSV timestamps are relative LSL clock values without a date. |
| DQ-16 | Medium | Ground truth | No independent window-level criterion label is available; window labels are derived qEEG categories. |

Evidence for each flag is recorded in `reports/data_quality_summary.json`.

## 8. Implications for FYP2

1. **Do not report the stored 100% classification accuracy as a result.** It is a perfect four-class score on 2,089 windows, with class supports that exactly match the SQLite window labels, no classifier training script, and a dataset dominated by fixtures. Present it only as a leakage case study if at all.
2. **Separate target construction from feature construction.** The CSV `anxiety` and `anxiety_label` columns are deterministic functions of the same-row band powers. If the paper needs a supervised anxiety detector, the label must come from an independent criterion (validated self-report, observer rating, or a pre-registered task manipulation), and the features must not include the target formula or its inputs without an explicit, defensible protocol.
3. **Use participant- and session-grouped, time-ordered evaluation.** Windows from one session are highly autocorrelated; random row splits leak information. Report leave-one-participant-out or leave-one-session-out cross-validation, with a held-out participant set. Report per-fold metrics, confidence intervals, and class support for every fold.
4. **Clean the raw signal before feature extraction.** Define and report rules for zero-dropout, 1450-count rail, missing channels, DC offset, filtering, and resampling. The current raw files mix 15/22-column generations and 63–86/250–257 Hz rates; this must be harmonized to one sampling grid before any pooled analysis. Exclude the 8 header-only files and document every exclusion.
5. **Treat the SQLite corpus as engineering test data, not a participant sample.** Only 29 session records exist, 22 carry test/demo-style labels, 10 share one timestamp, and 5 have no window rows. Recruit real participants, counterbalance conditions, record a pseudonymous participant ID in both the database and the CSV, and pre-register exclusion rules. A power analysis should determine the target sample size; the current corpus cannot support one.
6. **Fix metadata and timestamp provenance.** Store UTC ISO timestamps and a monotonically increasing sample index in every file; record device, firmware/app version, units, sampling rate, and a session UUID. Add a foreign key from `session_data`/CSV rows to the session record. Without this, the CSV and DB cannot be audited as one dataset.
7. **Report data quality as part of the paper.** Include this audit as an appendix or supplementary table: file/session counts, missingness, artifact rates, class balance, exclusions, and the leakage check. State clearly that the qEEG anxiety score is a heuristic, not a clinical measure, and that no clinical validity is claimed.

## 9. Reproducibility and definitions

- Run `python analysis/data_audit.py` from the repository root.
- The script uses only the Python standard library and reads the data read-only (`sessions.db` is opened with SQLite `mode=ro`).
- Outputs: `reports/data_quality_report.md` (this file) and `reports/data_quality_summary.json` (machine-readable aggregates).
- **Zero fraction:** count of exact `0.0` values divided by parsed numeric values.
- **Rail fraction:** count of values with `abs(abs(value) - 1450) <= 1e-6` divided by parsed numeric values. This threshold is applied to EEG channels; other channels are summarized but the rail is not physiologically meaningful for them.
- **Missing fraction:** blank/non-numeric cells divided by the relevant cell count. Missing is not the same as zero.
- **Duration:** `max(timestamp) - min(timestamp)`, robust to small non-monotonic timestamp steps. Median rate uses positive differences only.
- **Signal rows (band-power):** rows whose `anxiety_label` is not blank and not `no signal`.
- **Likely fixture records:** count of session labels containing `test`, `demo`, `dummy`, `sample`, or one of five fixed demonstrator-style labels. This is a heuristic flag, not a factual claim about any individual; no names are output.
- **Anxiety reconstruction:** the exact production heuristic from `anxiety_calculator.py` is re-evaluated from the recorded bands. It is a data-provenance check, not a model fit.

## 10. Limitations

- The audit is header- and value-level. It does not perform spectral, EOG/EMG, motion, or cardiac artifact classification beyond zero/rail and missingness checks.
- Raw timestamps are relative LSL-style clocks. Duration and rate are derived from those clocks; small non-monotonic steps are counted but not corrected.
- The fixture classification is based on participant-label patterns. It is reported only in aggregate and may over- or under-count records; the underlying names are intentionally not exposed.
- The metrics provenance conclusion is based on exact support/feature-key matches and the absence of classifier code, not on executing the original (missing) training pipeline.
- No clinical validation, diagnosis, or participant-level inference is performed or implied by this audit.

---

Generated by `analysis/data_audit.py`. If the data changes, re-run the script; do not hand-edit the generated tables.
