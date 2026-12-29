# NeuroDrive 4-Channel Emotion/Anxiety Classifier Report

Generated: 2026-12-29T12:51:12

Primary objective: classify **anxiety (FEAR+SAD) vs non-anxiety (HAPPY+CALM)** from emotion-video epochs using all four channels (AF7, AF8, TP9, TP10), using local NeuroDrive sessions only (local-only baseline). Driving segments are only a frozen downstream test and are never used for feature/model selection.

## Protocol

- Local artifact amplitude threshold: 100 µV peak-to-peak; no external data used.
- Trim 5 s; 2 s epochs / 1 s step; 1–45 Hz band-pass + 50 Hz notch; all four channels required clean per epoch.
- Primary metric: leave-one-session-out CV accuracy across local sessions.
- External emotion labels: HAPPY/CALM = non-anxiety (+1); FEAR/SAD = anxiety (−1).
- Driving test: frozen local CALM-vs-STRESS segments, evaluated once after the classifier is selected.

## Data

- Local emotion epochs: **708** from 12 sessions.
- External emotion epochs: **0** from 0 participants.
- Pooled emotion epochs: **708** from 12 participants/groups.

Local sessions contributing at least one clean 4-channel emotion epoch: **12** (valid epoch range 2–134).

## 4-Channel Emotion CV Results

| Family | Selected variant + model | CV acc (balanced) | CV macro F1 | ROC-AUC | CV 95% CI | Local held-out acc (bal) | External held-out acc (bal) | Driving acc (bal) | Driving majority | 80%? |
|---|---|---:|---:|---:|---|---:|---:|---:|---:|---|
| qeeg4 | `full_4ch` + `RBF_SVM_C1` | 60.5% (59.5%) | 59.5% | 61.8% | [54.6%, 65.9%] | 60.5% (59.5%) | — (—) | 54.1% (56.8%) | 58.7% | NO |
| mfcc4 | `v7_f0.50_h0.25_m40_c20` + `RBF_SVM_C10` | 61.4% (60.0%) | 59.9% | 61.9% | [58.3%, 65.6%] | 61.4% (60.0%) | — (—) | 47.3% (48.6%) | 58.7% | NO |
| wavelet4 | `cwt_morlet_nc4_power` + `RBF_SVM_C1` | 62.1% (61.6%) | 61.6% | 65.0% | [58.3%, 66.9%] | 62.1% (61.6%) | — (—) | 57.1% (59.2%) | 58.7% | NO |
| fusion4 | `fusion_mv5_wcwt` + `ExtraTrees300` | 65.1% (62.4%) | 61.4% | 68.0% | [58.8%, 70.1%] | 65.1% (62.4%) | — (—) | 51.7% (56.0%) | 58.7% | NO |

## Domain breakdown

| Family | Domain | N epochs | Participants | Acc | Balanced acc | Macro F1 | ROC-AUC | Majority |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| qeeg4 | pooled | 708 | 12 | 60.5% | 59.5% | 59.5% | 61.8% | 55.8% |
| qeeg4 | local held-out | 708 | 12 | 60.5% | 59.5% | 59.5% | 61.8% | 55.8% |
| mfcc4 | pooled | 708 | 12 | 61.4% | 60.0% | 59.9% | 61.9% | 55.8% |
| mfcc4 | local held-out | 708 | 12 | 61.4% | 60.0% | 59.9% | 61.9% | 55.8% |
| wavelet4 | pooled | 708 | 12 | 62.1% | 61.6% | 61.6% | 65.0% | 55.8% |
| wavelet4 | local held-out | 708 | 12 | 62.1% | 61.6% | 61.6% | 65.0% | 55.8% |
| fusion4 | pooled | 708 | 12 | 65.1% | 62.4% | 61.4% | 68.0% | 55.8% |
| fusion4 | local held-out | 708 | 12 | 65.1% | 62.4% | 61.4% | 68.0% | 55.8% |

## Interpretation

- Best local-only emotion accuracy in this run: **65.1%**; 80% target was NOT reached.
- Local epochs use the strict 100 µV rule; no external data is used in this run.
- Model/variant selection used emotion CV only; driving was not used for selection.
- **Selection-bias caveat:** the variant/model shown for each family was selected as the best candidate on the same emotion CV used for the accuracy estimate, so this table is a selected-on-CV (optimistic) estimate rather than a fully nested estimate.
- No participant names or questionnaire PII are stored in this report.

## Artifacts

- `artifacts/emotion_classifier_local_only/`

