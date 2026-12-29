# External EEG Emotion Training & Combined Study Report

Generated: 2026-12-29T11:48:18

External archives were anonymised (EXT01–EXT31) and audited separately in `reports/external_eeg_audit_report.md`. This report uses only the external emotion stages (HAPPY/CALM=+1, FEAR/SAD=-1) as additional emotion training data. The external dataset has no calm-vs-stress driving segments, so the frozen local NeuroDrive driving test is unchanged and never used for model/variant selection.

## Protocol

- Channels: AF8 + TP9; 1–45 Hz band-pass + 50 Hz notch; trim 5 s; 2 s epochs / 1 s step; external stage cap 60 s.
- Local artifact amplitude threshold: 100 µV peak-to-peak. External artifact amplitude threshold: **300 µV** (local and external epochs are each filtered with the same pipeline; external recordings are noisier).
- External labels: HAPPY=+1, CALM=+1, FEAR=-1, SAD=-1. Local driving test: CALM=+1, STRESS=-1.
- Model/variant selection: emotion leave-one-session-out CV only; driving test is untouched.
- Questionnaires from the external dataset (DASS-21/concentration) are not used as features or labels.

## Summary comparison

| Feature family | Track | Selected variant + model | Emotion epochs | Emotion CV acc (bal) | Emotion 95% CI | Driving acc (bal) | Driving 95% CI | Majority | 80%? |
|---|---|---|---:|---:|---|---:|---|---:|---|
| qeeg | local-only | `bp_log` + `RBF_SVM_C1` | 2376 | 61.2% (61.1%) | 56.5–66.2% | 53.5% (54.0%) | 49.9–58.0% | 52.5% | NO |
| qeeg | external-only emotion | `bp_log_ratios` + `LinearSVM_C0.1` | 1424 | 54.7% (54.8%) | 51.3–58.6% | — | — | 51.4% | — |
| qeeg | combined emotion training | `bp_log` + `ExtraTrees300` | 3800 | 57.8% (57.8%) | 53.6–61.7% | 53.6% (53.9%) | 49.6–58.2% | 52.5% | NO |

## Data counts

| Family | External IDs | External epochs | Local emotion epochs | Combined epochs | Driving test epochs |
|---|---:|---:|---:|---:|---:|
| qeeg | 26 | 1424 | 2376 | 3800 | 8740 |

## Interpretation

- The external data adds emotion-video training epochs but no driving epochs. Driving results therefore test cross-dataset transfer from external/local emotion training to local calm-vs-stress driving.
- Only external participants/stages passing the configured artifact threshold contribute epochs. With the strict 100 µV external threshold, most external epochs are rejected because the classic Muse recordings contain large slow/line-noise excursions.
- Best combined driving accuracy in this run: **53.6%**; 80% target was NOT reached. No driving-tuned threshold or post-hoc test selection was applied.
- External emotion CV is participant-grouped and should be treated as exploratory because the valid external epoch count is small after artifact rejection.

## Output files

- Artifacts: `artifacts/external_study_ptp300/`
- `reports/external_eeg_audit_report.md` and `.csv`

