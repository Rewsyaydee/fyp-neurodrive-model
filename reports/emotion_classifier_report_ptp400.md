# NeuroDrive 4-Channel Emotion/Anxiety Classifier Report

Generated: 2026-12-29T12:51:12

Primary objective: classify **anxiety (FEAR+SAD) vs non-anxiety (HAPPY+CALM)** from emotion-video epochs using all four channels (AF7, AF8, TP9, TP10), pooling local NeuroDrive and anonymised external participants. Driving segments are only a frozen downstream test and are never used for feature/model selection.

## Protocol

- Local artifact amplitude threshold: 100 µV peak-to-peak; external threshold: **400 µV** (documented relaxed cleaning; classic Muse ±1000 µV rail check).
- Trim 5 s; external emotion stage cap 60 s; 2 s epochs / 1 s step; 1–45 Hz band-pass + 50 Hz notch; all four channels required clean per epoch.
- Primary metric: pooled participant-grouped leave-one-out CV accuracy (local + external held-out participants). Local-held-out and external-held-out breakdowns are reported separately.
- External emotion labels: HAPPY/CALM = non-anxiety (+1); FEAR/SAD = anxiety (−1).
- Driving test: frozen local CALM-vs-STRESS segments, evaluated once after the classifier is selected.

## Data

- Local emotion epochs: **708** from 12 sessions.
- External emotion epochs: **1010** from 8 participants.
- Pooled emotion epochs: **1718** from 20 participants/groups.

External participants contributing at least one clean epoch: **8**.

| External ID | Valid epochs | Total possible | Valid % |
|---|---:|---:|---:|
| EXT29 | 194 | 196 | 99.0% |
| EXT20 | 190 | 196 | 96.9% |
| EXT27 | 159 | 196 | 81.1% |
| EXT31 | 134 | 196 | 68.4% |
| EXT08 | 116 | 196 | 59.2% |
| EXT11 | 95 | 196 | 48.5% |
| EXT25 | 84 | 196 | 42.9% |
| EXT24 | 38 | 196 | 19.4% |

Local sessions contributing at least one clean 4-channel emotion epoch: **12** (valid epoch range 2–134).

## 4-Channel Emotion CV Results

| Family | Selected variant + model | CV acc (balanced) | CV macro F1 | ROC-AUC | CV 95% CI | Local held-out acc (bal) | External held-out acc (bal) | Driving acc (bal) | Driving majority | 80%? |
|---|---|---:|---:|---:|---|---:|---:|---:|---:|---|
| qeeg4 | `rel_4ch` + `RBF_SVM_C1` | 56.5% (56.6%) | 56.5% | 57.9% | [52.5%, 61.3%] | 61.3% (59.0%) | 53.2% (53.0%) | 49.0% (52.8%) | 58.7% | NO |
| mfcc4 | `v6_f0.25_h0.125_m26_c13_c0` + `LinearSVM_C0.1` | 58.8% (58.8%) | 58.8% | 59.9% | [55.4%, 62.8%] | 58.8% (57.3%) | 58.8% (58.7%) | 51.2% (52.4%) | 58.7% | NO |
| wavelet4 | `cwt_morlet_nc4_power` + `RBF_SVM_C1` | 57.0% (57.3%) | 56.9% | 57.4% | [52.1%, 61.6%] | 62.6% (60.9%) | 53.1% (52.8%) | 54.0% (57.1%) | 58.7% | NO |

## Domain breakdown

| Family | Domain | N epochs | Participants | Acc | Balanced acc | Macro F1 | ROC-AUC | Majority |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| qeeg4 | pooled | 1718 | 20 | 56.5% | 56.6% | 56.5% | 57.9% | 52.0% |
| qeeg4 | local held-out | 708 | 12 | 61.3% | 59.0% | 58.4% | 62.5% | 55.8% |
| qeeg4 | external held-out | 1010 | 8 | 53.2% | 53.0% | 51.8% | 52.6% | 50.6% |
| mfcc4 | pooled | 1718 | 20 | 58.8% | 58.8% | 58.8% | 59.9% | 52.0% |
| mfcc4 | local held-out | 708 | 12 | 58.8% | 57.3% | 57.1% | 58.0% | 55.8% |
| mfcc4 | external held-out | 1010 | 8 | 58.8% | 58.7% | 58.4% | 60.0% | 50.6% |
| wavelet4 | pooled | 1718 | 20 | 57.0% | 57.3% | 56.9% | 57.4% | 52.0% |
| wavelet4 | local held-out | 708 | 12 | 62.6% | 60.9% | 60.7% | 63.4% | 55.8% |
| wavelet4 | external held-out | 1010 | 8 | 53.1% | 52.8% | 50.3% | 50.9% | 50.6% |

## Interpretation

- Best pooled emotion accuracy in this run: **58.8%**; 80% target was NOT reached.
- Local epochs are unchanged at 100 µV; external epochs use relaxed cleaning because classic Muse recordings are noisier. Strict/relaxed sensitivity should be checked before claims.
- Model/variant selection used emotion CV only; driving was not used for selection.
- **Selection-bias caveat:** the variant/model shown for each family was selected as the best candidate on the same emotion CV used for the accuracy estimate, so this table is a selected-on-CV (optimistic) estimate rather than a fully nested estimate.
- No participant names or questionnaire PII are stored in this report.

## Artifacts

- `artifacts/emotion_classifier_study_ptp400/`

