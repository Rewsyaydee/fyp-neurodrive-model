# NeuroDrive 4-Channel Emotion/Anxiety Classifier Report

Generated: 2026-12-29T12:51:12

Primary objective: classify **anxiety (FEAR+SAD) vs non-anxiety (HAPPY+CALM)** from emotion-video epochs using all four channels (AF7, AF8, TP9, TP10), pooling local NeuroDrive and anonymised external participants. Driving segments are only a frozen downstream test and are never used for feature/model selection.

## Protocol

- Local artifact amplitude threshold: 100 µV peak-to-peak; external threshold: **300 µV** (documented relaxed cleaning; classic Muse ±1000 µV rail check).
- Trim 5 s; external emotion stage cap 60 s; 2 s epochs / 1 s step; 1–45 Hz band-pass + 50 Hz notch; all four channels required clean per epoch.
- Primary metric: pooled participant-grouped leave-one-out CV accuracy (local + external held-out participants). Local-held-out and external-held-out breakdowns are reported separately.
- External emotion labels: HAPPY/CALM = non-anxiety (+1); FEAR/SAD = anxiety (−1).
- Driving test: frozen local CALM-vs-STRESS segments, evaluated once after the classifier is selected.

## Data

- Local emotion epochs: **708** from 12 sessions.
- External emotion epochs: **740** from 8 participants.
- Pooled emotion epochs: **1448** from 20 participants/groups.

External participants contributing at least one clean epoch: **8**.

| External ID | Valid epochs | Total possible | Valid % |
|---|---:|---:|---:|
| EXT29 | 192 | 196 | 98.0% |
| EXT20 | 179 | 196 | 91.3% |
| EXT27 | 134 | 196 | 68.4% |
| EXT31 | 100 | 196 | 51.0% |
| EXT11 | 51 | 196 | 26.0% |
| EXT25 | 40 | 196 | 20.4% |
| EXT08 | 35 | 196 | 17.9% |
| EXT24 | 9 | 196 | 4.6% |

Local sessions contributing at least one clean 4-channel emotion epoch: **12** (valid epoch range 2–134).

## 4-Channel Emotion CV Results

| Family | Selected variant + model | CV acc (balanced) | CV macro F1 | ROC-AUC | CV 95% CI | Local held-out acc (bal) | External held-out acc (bal) | Driving acc (bal) | Driving majority | 80%? |
|---|---|---:|---:|---:|---|---:|---:|---:|---:|---|
| qeeg4 | `rel_4ch` + `RBF_SVM_C1` | 56.1% (56.3%) | 56.1% | 57.4% | [52.2%, 61.0%] | 61.7% (59.9%) | 50.8% (50.7%) | 49.1% (52.5%) | 58.7% | NO |
| mfcc4 | `v5_f0.25_h0.125_m26_c13_mean` + `LinearSVM_C0.1` | 57.5% (57.6%) | 57.5% | 57.8% | [54.0%, 61.3%] | 58.9% (56.2%) | 56.1% (55.9%) | 51.8% (55.0%) | 58.7% | NO |
| wavelet4 | `cwt_morlet_nc4_power` + `ExtraTrees300` | 56.8% (56.8%) | 56.8% | 60.0% | [52.1%, 62.2%] | 64.0% (61.6%) | 49.9% (49.7%) | 52.7% (56.6%) | 58.7% | NO |
| fusion4 | `fusion_mv5_wcwt` + `ExtraTrees300` | 59.1% (59.0%) | 59.0% | 61.9% | [54.4%, 64.7%] | 64.5% (61.7%) | 53.9% (53.8%) | 51.1% (56.1%) | 58.7% | NO |

## Domain breakdown

| Family | Domain | N epochs | Participants | Acc | Balanced acc | Macro F1 | ROC-AUC | Majority |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| qeeg4 | pooled | 1448 | 20 | 56.1% | 56.3% | 56.1% | 57.4% | 52.7% |
| qeeg4 | local held-out | 708 | 12 | 61.7% | 59.9% | 59.6% | 62.3% | 55.8% |
| qeeg4 | external held-out | 740 | 8 | 50.8% | 50.7% | 48.6% | 50.1% | 50.3% |
| mfcc4 | pooled | 1448 | 20 | 57.5% | 57.6% | 57.5% | 57.8% | 52.7% |
| mfcc4 | local held-out | 708 | 12 | 58.9% | 56.2% | 55.0% | 56.1% | 55.8% |
| mfcc4 | external held-out | 740 | 8 | 56.1% | 55.9% | 52.9% | 57.2% | 50.3% |
| wavelet4 | pooled | 1448 | 20 | 56.8% | 56.8% | 56.8% | 60.0% | 52.7% |
| wavelet4 | local held-out | 708 | 12 | 64.0% | 61.6% | 61.0% | 65.8% | 55.8% |
| wavelet4 | external held-out | 740 | 8 | 49.9% | 49.7% | 47.0% | 51.8% | 50.3% |
| fusion4 | pooled | 1448 | 20 | 59.1% | 59.0% | 59.0% | 61.9% | 52.7% |
| fusion4 | local held-out | 708 | 12 | 64.5% | 61.7% | 60.6% | 66.9% | 55.8% |
| fusion4 | external held-out | 740 | 8 | 53.9% | 53.8% | 51.7% | 55.7% | 50.3% |

## Interpretation

- Best pooled emotion accuracy in this run: **59.1%**; 80% target was NOT reached.
- Local epochs are unchanged at 100 µV; external epochs use relaxed cleaning because classic Muse recordings are noisier. Strict/relaxed sensitivity should be checked before claims.
- Model/variant selection used emotion CV only; driving was not used for selection.
- **Selection-bias caveat:** the variant/model shown for each family was selected as the best candidate on the same emotion CV used for the accuracy estimate, so this table is a selected-on-CV (optimistic) estimate rather than a fully nested estimate.
- No participant names or questionnaire PII are stored in this report.

## Artifacts

- `artifacts/emotion_classifier_study/`

