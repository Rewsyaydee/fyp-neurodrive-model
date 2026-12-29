# Data-quality audit

This directory contains a reproducible, dependency-free audit of the
NeuroDrive session data. It is intended to support the FYP2 IEEE paper's data
section/appendix, not to validate the anxiety model clinically.

## Files

| File | Purpose |
|---|---|
| `data_audit.py` | Audits the legacy CSV/database corpus and writes the data-quality report. |
| `build_features.py` | Converts a raw recording + label JSON (or markers) into a 2-s epoch feature table with 2/3-class labels. |
| `export_study_dataset.py` | Exports Ready sessions into the frozen `data/processed/study_v1/` dataset + manifest. |
| `manipulation_check.py` | H1 manipulation check (STAI-6, SAM, NASA-TLX, SSQ, stress rating). |
| `train_study_model.py` | Pre-registered LOSO model, bootstrap CI, permutation test, secondary analyses and figures. |
| `qeeg_study.py` | Matched AF8+TP9 qEEG band-power emotion/driving study. |
| `mfcc_study.py`, `mfcc_study_4ch.py` | 2-channel and strict 4-channel MFCC emotion/driving studies. |
| `wavelet_study.py` | 2-channel DWT/CWT wavelet emotion/driving study. |
| `external_eeg_ingest.py` | Anonymises and audits the external 31-participant EEG dataset into `EXT01`–`EXT31`. |
| `external_study.py` | External-only and combined emotion training on AF8+TP9 features. |
| `emotion_classifier_study.py` | Pooled 4-channel emotion/anxiety classifier (FEAR+SAD vs HAPPY+CALM) with participant-grouped CV, relaxed external cleaning and frozen driving test. |
| `compare_studies.py` | Builds the head-to-head reports from saved metrics. |
| `README.md` | This guide. |

The old demo trainer (`train_anxiety_model.py`) and legacy model pickles were
moved to `archive/legacy/` and `archive/legacy_models/`; do not use them for
study results (heuristic-anxiety target, random row split).

## Study pipeline

```powershell
python analysis\export_study_dataset.py
python analysis\manipulation_check.py
python analysis\train_study_model.py
```

See `docs/REVIEW_DASHBOARD.md` and `docs/STUDY_MODEL.md` for the labelling
workflow, dataset schema, pre-registered model pipeline, and outputs.

## Build features from a new recording

After a pilot session recorded with `tools/record_session.py` and
`tools/lsl_marker.py`:

```bash
python analysis/build_features.py --session-id P01_S01
```

The script reads `data/raw/P01_S01_eeg_raw.csv` and
`data/raw/P01_S01_events.csv` (or `_markers.csv`), finds the calm/stress
intervals, extracts 2-second epochs with a 1-second step, and writes
`data/processed/P01_S01_features.csv`. Labels are experimental conditions, not
EEG-derived anxiety scores. See `--help` for window, step, trim, and output
options.


## Requirements

- Python 3.10 or newer (tested with Python 3.14).
- No third-party packages. The script uses only the standard library
  (`csv`, `sqlite3`, `json`, `statistics`, `math`, and friends).
- The repository's existing data layout:

```text
data/*.csv
data/sessions.db
artifacts/models/model_metrics.json
```

## Run

From the repository root:

```bash
python analysis/data_audit.py
```

Optional arguments (single line for PowerShell/CMD):

```bash
python analysis/data_audit.py --data-dir data --reports-dir reports --db data/sessions.db --metrics artifacts/models/model_metrics.json
```

`--quiet` suppresses the console summary. The script exits non-zero only when
the data directory or CSV corpus is missing; missing optional inputs (database
or metrics file) are reported as `"exists": false` rather than crashing.

## Outputs

The script writes exactly two files:

| File | Purpose |
|---|---|
| `reports/data_quality_report.md` | Human-readable audit with tables, flags, and an "Implications for FYP2" section. |
| `reports/data_quality_summary.json` | Machine-readable aggregates for reuse in the paper or further analysis. |

It does **not** modify or delete any CSV, database, model, or code file.
`sessions.db` is opened with SQLite `mode=ro` (read-only). Re-running the
script overwrites the two generated output files.

## What is audited

### 1. CSV inventory and schema drift

- Counts all `data/*.csv` files, including header-only/empty files.
- Groups files by exact ordered header signature (SHA-1 prefix).
- Identifies the two raw generations and two band-power generations:
  - raw: 15-column (Timestamp + EEG + fNIRS/PPG + ACC/GYRO) and 22-column
    (adds quaternion and Euler orientation);
  - band-power: 11-column (no `beta`/ratios) and 16-column (adds `beta` and
    derived ratios).
- Reports row counts, ragged rows, duplicate header names, and file sizes.

### 2. Raw telemetry

For every non-empty raw file:

- duration (`max(Timestamp) - min(Timestamp)`);
- median sampling rate (`1 / median(positive timestamp difference)`) and an
  inferred nominal rate;
- timestamp gaps (`> 0.1 s` and `> 1 s`), non-monotonic steps, duplicate
  timestamps, and invalid timestamps;
- zero and rail/saturation fractions. A rail is a value with
  `abs(abs(value) - 1450) <= 1e-6`, reflecting the observed upper bound of the
  EEG columns;
- per-channel zero/rail/missing fractions for `EEG_AF7`, `EEG_AF8`, `EEG_TP9`,
  and `EEG_TP10`, plus pooled totals across all raw files;
- missingness across all measurement columns, which exposes blank optional
  fNIRS/PPG/IMU fields.

### 3. Band-power files

For every band-power file:

- row count, duration, median interval, sequence monotonicity;
- label distribution (`high`, `medium`, `low`, `no signal`, blank);
- count of `no signal` rows and rows with missing labels;
- medians of `delta`, `theta`, `alpha`, `beta`, `gamma`, and the anxiety score
  over signal rows;
- `heart_rate` availability;
- timestamp consistency, including whether `timestamp_epoch` is Unix-epoch-like
  or a relative device clock;
- a **target-derivation check**: the production formula in
  `anxiety_calculator.py` is re-evaluated from the recorded bands and compared
  with the recorded `anxiety` column, and `anxiety_label` is checked against
  the score thresholds. A near-zero reconstruction error demonstrates that the
  target is derived from the same-row features (target leakage for supervised
  prediction).

### 4. SQLite database

For `data/sessions.db`:

- table list and row counts;
- `sessions` table schema and aggregate summaries: conditions, driving
  experience, self-reported anxiety, peak labels, age, durations, average
  anxiety score, distinct timestamps;
- aggregate counts of likely test/demo records (based on participant-label
  patterns; names are never printed);
- `session_data` window counts, label counts, feature-key variants, duplicate
  feature vectors, single-label sessions, and ADC-scale outliers;
- condition-by-window-label cross-tabulation;
- a statement of whether the database and CSV corpus have an explicit link
  (currently they do not).

### 5. Model metrics

`artifacts/models/model_metrics.json` is audited for red flags, including:

- perfect accuracy/F1 and diagonal-only confusion matrix;
- class support and imbalance;
- exact support/feature-key matches against `session_data`;
- whether classifier training code or metric-writing code exists in the
  repository;
- missing provenance metadata (dataset hash, seed, split method, etc.).

These checks are warnings. The script does not claim to have reproduced or
validated the original model.

## Key definitions

- **Empty file:** a CSV with a header but zero data rows.
- **Zero fraction:** exact `0.0` values divided by parsed numeric values.
  Missing values are excluded.
- **Missing fraction:** blank/non-numeric cells divided by the relevant cell
  count. Missing is not the same as zero.
- **Rail fraction:** values with `abs(abs(value) - 1450) <= 1e-6` divided by
  parsed numeric values. This threshold is meaningful for the EEG channels;
  other channels are summarized but not interpreted with it.
- **Signal row (band-power):** a row whose `anxiety_label` is neither blank nor
  `no signal`.
- **Likely fixture record:** a session participant label containing `test`,
  `demo`, `dummy`, `sample`, or one of five fixed demonstrator-style labels.
  This is a heuristic aggregate indicator, not a claim about an individual;
  no names are output.

## Privacy

Participant names are read only in memory to compute counts. The report and
JSON contain no participant names, no absolute user paths, and no row-level
records. All human-readable results are aggregate statistics.

## Limitations

- The audit is header/value-level. It does not perform spectral, EOG/EMG,
  motion, or cardiac artifact classification.
- Raw timestamps are relative LSL-style clocks; duration and rate are derived
  from them. Small non-monotonic steps are counted, not corrected.
- The fixture indicator is pattern-based and may over- or under-count records.
- The model-metrics provenance conclusion is based on exact support/feature-key
  matches and the absence of classifier code, not on executing the original
  training pipeline.
- The re-implemented anxiety formula must be kept in sync with
  `anxiety_calculator.py`. If the production formula changes, re-run the audit;
  a mismatch is itself a useful signal.

## Troubleshooting

- **`ERROR: data directory not found`** - run from the repository root or pass
  `--data-dir`.
- **No report generated** - check that `reports/` is writable and that the
  script completed without an exception.
- **Unicode glyphs look odd in a Windows console** - the files are UTF-8; some
  terminals render characters such as `±`, `−`, or `≤` with a fallback glyph.
  Open the Markdown in a UTF-8-capable editor.
