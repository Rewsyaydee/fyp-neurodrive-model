# Data Directory Policy

This folder contains EEG session data from NeuroDrive.

## Rules

1. **Do not commit participant data to git.**
   Raw EEG, processed features, questionnaire responses, and participant
   identifiers are research data. They must stay outside the public repository.

2. **Use pseudonymous IDs.**
   Use `P01`, `P02`, ... in filenames and analysis. Keep the mapping from
   participant ID to name/contact in a separate private file or password-protected
   spreadsheet, not in this repository.

3. **Separate raw and derived data.**
   - `data/raw/` — immutable raw EEG and simulator telemetry.
   - `data/processed/` — filtered signals, windows, features.
   - `data/labels/` — condition and questionnaire labels.
   - `data/metadata/` — session manifests, checksums, exclusion notes.

4. **Keep a manifest.**
   For every session record: session ID, participant ID, date/time, condition
   order, simulator software/version, Muse model, file names, checksums, data
   quality pass/fail, and notes.

5. **Back up after every session.**
   Copy the raw file to a second location before leaving the lab.

6. **The old files in this folder are legacy test data.**
   They are unlabelled and must not be used to train or validate an emotion
   model. They can be used only for signal-quality/pipeline validation.

## Current legacy contents

- 28 raw OpenMuse EEG CSVs (22-column multi-stream format).
- 3 usable band-power CSVs with only ~89 seconds of data.
- Several empty band-power files.
- `sessions.db` with 29 demo/test session records.

See `reports/data_quality_report.md` for the audit.

## Live dashboard output

The current dashboard writes one continuous session to `data/raw/`:

```text
data/raw/<session_id>_eeg_raw.csv
data/raw/<session_id>_features.csv
data/raw/<session_id>_markers.csv
data/raw/<session_id>_session.json
```

`Start Segment` / `End Segment` adds condition markers without closing the raw
EEG file. `End Session` finalizes the files and keeps the dashboard open.

## Recommended new structure

```text
data/
├── raw/
│   └── P01/
│       └── P01_calm_2026-...csv.gz
├── processed/
│   └── P01/
│       └── P01_calm_features.parquet
├── labels/
│   └── P01_questionnaires.csv
├── metadata/
│   └── session_manifest.csv
└── README.md
```

`data/*.csv` and `data/*.db` are ignored by git from FYP2 onward. Existing
tracked files should be removed from the index before publishing the repository.
