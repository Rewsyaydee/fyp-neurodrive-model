# External EEG Emotion Training & Combined Study Report

Generated: 2026-12-29T11:21:21

External archives were anonymised (EXT01–EXT31) and audited separately in `reports/external_eeg_audit_report.md`. This report uses only the external emotion stages (HAPPY/CALM=+1, FEAR/SAD=-1) as additional emotion training data. The external dataset has no calm-vs-stress driving segments, so the frozen local NeuroDrive driving test is unchanged and never used for model/variant selection.

## Protocol

- Channels: AF8 + TP9; 1–45 Hz band-pass + 50 Hz notch; trim 5 s; 2 s epochs / 1 s step; external stage cap 60 s.
- Local artifact amplitude threshold: 100 µV peak-to-peak. External artifact amplitude threshold: **100 µV** (local and external epochs are each filtered with the same pipeline; external recordings are noisier).
- External labels: HAPPY=+1, CALM=+1, FEAR=-1, SAD=-1. Local driving test: CALM=+1, STRESS=-1.
- Model/variant selection: emotion leave-one-session-out CV only; driving test is untouched.
- Questionnaires from the external dataset (DASS-21/concentration) are not used as features or labels.

## Summary comparison

| Feature family | Track | Selected variant + model | Emotion epochs | Emotion CV acc (bal) | Emotion 95% CI | Driving acc (bal) | Driving 95% CI | Majority | 80%? |
|---|---|---|---:|---:|---|---:|---|---:|---|
| qeeg | local-only | `bp_log` + `RBF_SVM_C1` | 2376 | 61.2% (61.1%) | 56.5–66.2% | 53.5% (54.0%) | 49.9–58.0% | 52.5% | NO |
| qeeg | external-only emotion | `bp_rel_ratios` + `LR_C1` | 228 | 57.5% (57.9%) | 52.3–63.8% | — | — | 54.4% | — |
| qeeg | combined emotion training | `bp_log` + `ExtraTrees300` | 2604 | 60.2% (60.1%) | 54.9–65.0% | 53.3% (53.6%) | 49.2–57.9% | 52.5% | NO |
| mfcc | local-only | `v6_f0.25_h0.125_m26_c13_c0` + `ExtraTrees300` | 2376 | 58.9% (58.9%) | 54.6–63.1% | 53.7% (54.2%) | 48.4–60.1% | 52.5% | NO |
| mfcc | external-only emotion | `v2_f0.25_h0.125_m26_c13` + `LinearSVM_C0.1` | 228 | 56.1% (56.5%) | 50.0–59.4% | — | — | 54.4% | — |
| mfcc | combined emotion training | `v6_f0.25_h0.125_m26_c13_c0` + `ExtraTrees300` | 2604 | 57.3% (57.2%) | 52.3–61.6% | 53.7% (54.2%) | 48.2–59.7% | 52.5% | NO |
| wavelet | local-only | `dwt_db4_L6_entropy` + `RBF_SVM_C1` | 2376 | 60.5% (60.5%) | 55.3–65.9% | 52.1% (52.6%) | 46.8–57.5% | 52.5% | NO |
| wavelet | external-only emotion | `dwt_db4_L6_full` + `LR_C1` | 228 | 59.2% (59.2%) | 40.6–69.8% | — | — | 54.4% | — |
| wavelet | combined emotion training | `dwt_db4_L6_entropy` + `RBF_SVM_C1` | 2604 | 60.5% (60.5%) | 55.6–65.8% | 52.2% (52.6%) | 46.7–57.7% | 52.5% | NO |

## Data counts

| Family | External IDs | External epochs | Local emotion epochs | Combined epochs | Driving test epochs |
|---|---:|---:|---:|---:|---:|
| qeeg | 26 | 228 | 2376 | 2604 | 8740 |
| mfcc | 26 | 228 | 2376 | 2604 | 8740 |
| wavelet | 26 | 228 | 2376 | 2604 | 8740 |

## Interpretation

- The external data adds emotion-video training epochs but no driving epochs. Driving results therefore test cross-dataset transfer from external/local emotion training to local calm-vs-stress driving.
- Only external participants/stages passing the configured artifact threshold contribute epochs. With the strict 100 µV external threshold, most external epochs are rejected because the classic Muse recordings contain large slow/line-noise excursions.
- Best combined driving accuracy in this run: **53.7%**; 80% target was NOT reached. No driving-tuned threshold or post-hoc test selection was applied.
- External emotion CV is participant-grouped and should be treated as exploratory because the valid external epoch count is small after artifact rejection.

## Output files

- Artifacts: `artifacts/external_study/`
- `reports/external_eeg_audit_report.md` and `.csv`

