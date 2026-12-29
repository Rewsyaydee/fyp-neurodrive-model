# NeuroDrive 4-Channel Emotion/Anxiety Classifier Report

Generated: 2026-12-29T12:51:12

Primary objective: classify **anxiety (FEAR+SAD) vs non-anxiety (HAPPY+CALM)** from emotion-video epochs using all four channels (AF7, AF8, TP9, TP10), pooling local NeuroDrive and anonymised external participants. Driving segments are only a frozen downstream test and are never used for feature/model selection.

## Protocol

- Local artifact amplitude threshold: 100 µV peak-to-peak; external threshold: **100 µV** (documented relaxed cleaning; classic Muse ±1000 µV rail check).
- Trim 5 s; external emotion stage cap 60 s; 2 s epochs / 1 s step; 1–45 Hz band-pass + 50 Hz notch; all four channels required clean per epoch.
- Primary metric: pooled participant-grouped leave-one-out CV accuracy (local + external held-out participants). Local-held-out and external-held-out breakdowns are reported separately.
- External emotion labels: HAPPY/CALM = non-anxiety (+1); FEAR/SAD = anxiety (−1).
- Driving test: frozen local CALM-vs-STRESS segments, evaluated once after the classifier is selected.

## Data

- Local emotion epochs: **708** from 12 sessions.
- External emotion epochs: **153** from 3 participants.
- Pooled emotion epochs: **861** from 15 participants/groups.

External participants contributing at least one clean epoch: **3**.

| External ID | Valid epochs | Total possible | Valid % |
|---|---:|---:|---:|
| EXT20 | 90 | 196 | 45.9% |
| EXT29 | 51 | 196 | 26.0% |
| EXT27 | 12 | 196 | 6.1% |

Local sessions contributing at least one clean 4-channel emotion epoch: **12** (valid epoch range 2–134).

## 4-Channel Emotion CV Results

| Family | Selected variant + model | CV acc (balanced) | CV macro F1 | ROC-AUC | CV 95% CI | Local held-out acc (bal) | External held-out acc (bal) | Driving acc (bal) | Driving majority | 80%? |
|---|---|---:|---:|---:|---|---:|---:|---:|---:|---|
| qeeg4 | `rel_ratios_4ch` + `LinearSVM_C0.1` | 59.5% (58.7%) | 58.6% | 57.2% | [54.7%, 64.1%] | 61.6% (59.4%) | 49.7% (48.4%) | 46.1% (49.0%) | 58.7% | NO |
| mfcc4 | `v7_f0.50_h0.25_m40_c20` + `RBF_SVM_C1` | 58.1% (57.9%) | 57.9% | 59.8% | [54.6%, 61.3%] | 59.3% (58.4%) | 52.3% (51.3%) | 48.1% (48.8%) | 58.7% | NO |
| wavelet4 | `cwt_morlet_nc5.5_std` + `ExtraTrees300` | 60.9% (60.0%) | 59.9% | 61.1% | [56.2%, 65.3%] | 63.1% (60.9%) | 50.3% (49.2%) | 51.2% (55.7%) | 58.7% | NO |

## Domain breakdown

| Family | Domain | N epochs | Participants | Acc | Balanced acc | Macro F1 | ROC-AUC | Majority |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| qeeg4 | pooled | 861 | 15 | 59.5% | 58.7% | 58.6% | 57.2% | 54.5% |
| qeeg4 | local held-out | 708 | 12 | 61.6% | 59.4% | 58.8% | 57.8% | 55.8% |
| qeeg4 | external held-out | 153 | 3 | 49.7% | 48.4% | 39.8% | 45.4% | 51.6% |
| mfcc4 | pooled | 861 | 15 | 58.1% | 57.9% | 57.9% | 59.8% | 54.5% |
| mfcc4 | local held-out | 708 | 12 | 59.3% | 58.4% | 58.4% | 61.0% | 55.8% |
| mfcc4 | external held-out | 153 | 3 | 52.3% | 51.3% | 47.1% | 49.7% | 51.6% |
| wavelet4 | pooled | 861 | 15 | 60.9% | 60.0% | 59.9% | 61.1% | 54.5% |
| wavelet4 | local held-out | 708 | 12 | 63.1% | 60.9% | 60.3% | 62.5% | 55.8% |
| wavelet4 | external held-out | 153 | 3 | 50.3% | 49.2% | 42.3% | 50.5% | 51.6% |

## Interpretation

- Best pooled emotion accuracy in this run: **60.9%**; 80% target was NOT reached.
- Local epochs are unchanged at 100 µV; external epochs use relaxed cleaning because classic Muse recordings are noisier. Strict/relaxed sensitivity should be checked before claims.
- Model/variant selection used emotion CV only; driving was not used for selection.
- **Selection-bias caveat:** the variant/model shown for each family was selected as the best candidate on the same emotion CV used for the accuracy estimate, so this table is a selected-on-CV (optimistic) estimate rather than a fully nested estimate.
- No participant names or questionnaire PII are stored in this report.

## Artifacts

- `artifacts/emotion_classifier_study_ptp100/`

