# NeuroDrive Model Comparison Report

Generated: 2026-12-29T12:51:57

Head-to-head comparison of the matched **AF8 + TP9** feature families on the same audited sessions, labels, epochs (2 s window / 1 s step, 5 s trim), leave-one-session-out emotion CV, candidate models and frozen driving test. The strict 4-channel MFCC run is shown separately for transparency.

## Dataset and split summary

- Sessions included: **15** (Mansur, ailhakim, aiman, aliya, dhina, fatehbotakrotu, imranbetulmunshi, irdhina, jemansyahmadi, khadijah, mainmin, nadia, pojey, salsabila, syahmiwajdi_2)
- Complete-questionnaire sessions in the shared study subset: **13** of 15 (minimum target 12 complete participants: **met**)
- Shared AF8+TP9 valid epochs: emotion **2376** (+1=1200, -1=1176); driving **8740** (+1/CALM=4148, -1/STRESS=4592)
- Majority-class driving baseline: **52.5%**
- Questionnaires are used only for the complete-questionnaire sensitivity subset; they are not MFCC/qEEG/wavelet training features or labels.

## Main comparison table

| Pipeline | Channels | Selected variant | Selected model | Emotion CV acc (balanced) | Emotion 95% CI | Emotion AUC | Driving acc (balanced) | Driving 95% CI | Majority baseline | 80% target |
|---|---|---|---|---:|---|---:|---:|---|---:|---|
| qEEG band-power (matched baseline) | AF8, TP9 | `bp_log` | `RBF_SVM_C1` | 61.2% (61.1%) | 56.5–66.2% | 0.639 | 53.5% (54.0%) | 49.9–58.0% | 52.5% | NO |
| MFCC | AF8, TP9 | `v6_f0.25_h0.125_m26_c13_c0` | `ExtraTrees300` | 58.9% (58.9%) | 54.6–63.1% | 0.624 | 53.7% (54.2%) | 48.4–60.1% | 52.5% | NO |
| Wavelet | AF8, TP9 | `dwt_db4_L6_entropy` | `RBF_SVM_C1` | 60.5% (60.5%) | 55.3–65.9% | 0.644 | 52.1% (52.6%) | 46.8–57.5% | 52.5% | NO |
| MFCC (strict 4-channel) | AF7, AF8, TP9, TP10 | `v7_f0.50_h0.25_m40_c20` | `RBF_SVM_C10` | 61.4% (60.0%) | 58.3–65.6% | 0.619 | 47.3% (48.6%) | 42.3–51.2% | 58.7% | NO |

### Additional metrics

| Pipeline | Sessions | Emotion epochs | Driving epochs | Emotion macro F1 | Driving macro F1 | Driving AUC |
|---|---:|---:|---:|---:|---:|---:|
| qEEG band-power (matched baseline) | 15 | 2376 | 8740 | 0.610 | 0.533 | 0.554 |
| MFCC | 15 | 2376 | 8740 | 0.589 | 0.535 | 0.553 |
| Wavelet | 15 | 2376 | 8740 | 0.605 | 0.519 | 0.535 |
| MFCC (strict 4-channel) | 15 | 708 | 2095 | 0.599 | 0.473 | 0.489 |

## Sensitivity analyses

| Pipeline | Analysis | n test epochs | Driving acc | Driving balanced acc |
|---|---|---:|---:|---:|
| qEEG band-power (matched baseline) | complete_questionnaire_sessions_only | 7657 | 53.6% | 54.0% |
| qEEG band-power (matched baseline) | driving_trim_0s | 8967 | 53.5% | 53.9% |
| qEEG band-power (matched baseline) | driving_trim_30s | 7517 | 53.5% | 54.1% |
| MFCC | complete_questionnaire_sessions_only | 7657 | 54.7% | 55.1% |
| MFCC | driving_trim_0s | 8967 | 54.1% | 54.6% |
| MFCC | driving_trim_30s | 7517 | 52.6% | 53.3% |
| Wavelet | complete_questionnaire_sessions_only | 7657 | 51.8% | 52.1% |
| Wavelet | driving_trim_0s | 8967 | 51.9% | 52.4% |
| Wavelet | driving_trim_30s | 7517 | 51.4% | 51.9% |

## Per-session driving accuracy

| Session | n (2ch) | qEEG acc | MFCC 2ch acc | Wavelet acc | MFCC 4ch acc | Majority |
|---|---:|---:|---:|---:|---:|---:|
| Mansur | 593 | 51.9% | 53.6% | 47.7% | 45.5% | 50.4% |
| ailhakim | 646 | 73.2% | 78.2% | 69.5% | 56.3% | 53.1% |
| aiman | 684 | 42.4% | 46.6% | 33.9% | — | 57.9% |
| aliya | 679 | 45.5% | 39.3% | 36.8% | 36.4% | 52.3% |
| dhina | 675 | 61.2% | 68.4% | 66.2% | 48.6% | 50.8% |
| fatehbotakrotu | 644 | 48.6% | 51.5% | 51.1% | 47.9% | 50.9% |
| imranbetulmunshi | 314 | 54.8% | 50.3% | 55.1% | — | 61.2% |
| irdhina | 393 | 51.1% | 52.9% | 51.6% | 46.5% | 54.4% |
| jemansyahmadi | 572 | 51.9% | 58.9% | 52.6% | — | 50.2% |
| khadijah | 616 | 58.8% | 62.2% | 58.1% | 48.1% | 51.6% |
| mainmin | 769 | 49.9% | 41.9% | 49.0% | 21.3% | 58.9% |
| nadia | 638 | 51.9% | 44.2% | 49.8% | — | 50.9% |
| pojey | 675 | 52.1% | 50.5% | 51.8% | 63.2% | 51.1% |
| salsabila | 240 | 62.1% | 61.3% | 60.4% | 36.7% | 55.8% |
| syahmiwajdi_2 | 602 | 53.6% | 52.0% | 56.1% | 51.6% | 53.6% |

## Per-session driving balanced accuracy

| Session | qEEG bal | MFCC 2ch bal | Wavelet bal | MFCC 4ch bal |
|---|---:|---:|---:|---:|
| Mansur | 52.1% | 53.8% | 47.9% | 45.9% |
| ailhakim | 72.7% | 77.7% | 69.1% | 61.6% |
| aiman | 44.9% | 47.9% | 35.4% | — |
| aliya | 44.7% | 37.9% | 35.7% | 44.6% |
| dhina | 61.4% | 68.5% | 66.3% | 48.7% |
| fatehbotakrotu | 49.0% | 51.9% | 51.5% | 48.1% |
| imranbetulmunshi | 47.3% | 42.9% | 46.4% | — |
| irdhina | 48.8% | 51.5% | 48.9% | 46.9% |
| jemansyahmadi | 52.0% | 59.0% | 52.7% | — |
| khadijah | 59.8% | 63.2% | 59.3% | 45.3% |
| mainmin | 52.1% | 47.0% | 52.5% | 29.8% |
| nadia | 51.6% | 43.8% | 49.5% | — |
| pojey | 52.9% | 51.1% | 52.7% | 35.3% |
| salsabila | 60.5% | 58.1% | 57.6% | 50.5% |
| syahmiwajdi_2 | 55.5% | 53.9% | 57.4% | 49.1% |

## Raw signal-quality audit (sampled windows)

Sampled 8 evenly spaced 512-sample windows per session. Line ratio is the median dominant 50/60 Hz peak over the 1–45 Hz in-band baseline; clipping is the maximum percentage of samples at the device rails in any sampled window. Diagnostic only.

| Session | Encoding | Line ratio | Line Hz | Max clipped % | Issues | Emotion valid/total | Driving valid/total |
|---|---|---:|---:|---:|---|---:|---:|
| Mansur | unipolar | 19.1 | 50.0 | 33.6 | mains, mains_clipping | 161/192 | 593/698 |
| ailhakim | unipolar | 14.4 | 50.0 | 21.3 | clipping, mains, mains_clipping | 185/192 | 646/694 |
| aiman | unipolar | 57.1 | 50.0 | 41.4 | mains_clipping | 186/192 | 684/808 |
| aliya | unipolar | 22.1 | 50.0 | 43.0 | mains, mains_clipping | 176/192 | 679/751 |
| dhina | unipolar | 38.4 | 50.0 | 0.0 | mains | 190/192 | 675/694 |
| fatehbotakrotu | unipolar | 16.7 | 50.0 | 0.0 | mains | 188/192 | 644/694 |
| imranbetulmunshi | unipolar | 36.3 | 50.0 | 36.7 | mains, mains_clipping | 99/192 | 314/694 |
| irdhina | unipolar | 19.8 | 50.0 | 73.6 | mains, mains_clipping | 192/192 | 393/683 |
| jemansyahmadi | unipolar | 38.5 | 50.0 | 45.1 | clipping, mains_clipping | 73/192 | 572/674 |
| khadijah | unipolar | 42.1 | 50.0 | 0.0 | mains | 166/192 | 616/694 |
| mainmin | unipolar | 18.5 | 50.0 | 0.2 | mains | 155/192 | 769/817 |
| nadia | unipolar | 49.2 | 50.0 | 53.7 | clipping, mains, mains_clipping | 189/192 | 638/674 |
| pojey | unipolar | 60.7 | 50.0 | 39.1 | mains, mains_clipping | 169/192 | 675/694 |
| salsabila | unipolar | 32.4 | 50.0 | 40.8 | mains, mains_clipping | 123/192 | 240/687 |
| syahmiwajdi_2 | unipolar | 6.5 | 50.0 | 41.4 | mains, mains_clipping | 124/192 | 602/653 |

## Previous vs current run

| Pipeline | Run | Sessions | Selected variant + model | Emotion CV acc (balanced) | Driving acc (balanced) |
|---|---|---:|---|---:|---:|
| qEEG band-power (matched baseline) | current | 15 | `bp_log` + `RBF_SVM_C1` | 61.2% (61.1%) | 53.5% (54.0%) |
| MFCC | previous | 9 | `v6_f0.25_h0.125_m26_c13_c0` + `ExtraTrees300` | 59.9% (60.0%) | 55.1% (56.7%) |
| MFCC | current | 15 | `v6_f0.25_h0.125_m26_c13_c0` + `ExtraTrees300` | 58.9% (58.9%) | 53.7% (54.2%) |
| Wavelet | previous | 6 | `dwt_db4_L6_log_energy` + `LR_C0.1` | 57.3% (57.3%) | 45.5% (48.7%) |
| Wavelet | current | 15 | `dwt_db4_L6_entropy` + `RBF_SVM_C1` | 60.5% (60.5%) | 52.1% (52.6%) |
| MFCC (strict 4-channel) | previous | 9 | `v3_f0.25_h0.125_m20_c13` + `ExtraTrees300` | 54.6% (55.5%) | 59.0% (56.3%) |
| MFCC (strict 4-channel) | current | 15 | `v7_f0.50_h0.25_m40_c20` + `RBF_SVM_C10` | 61.4% (60.0%) | 47.3% (48.6%) |

## External emotion-training experiment — Strict external (100 µV epoch threshold)

External data has no driving segments; it is used only for emotion training (HAPPY/CALM=+1, FEAR/SAD=-1). Driving results remain on the frozen local test set.

| Family | External IDs | External epochs | Combined epochs | External-only CV acc (bal) | Combined selected variant + model | Combined emotion CV acc (bal) | Driving acc (bal) | Majority | 80%? |
|---|---:|---:|---:|---:|---|---:|---:|---:|---|
| qeeg | 26 | 228 | 2604 | 57.5% (57.9%) | `bp_log` + `ExtraTrees300` | 60.2% (60.1%) | 53.3% (53.6%) | 52.5% | NO |
| mfcc | 26 | 228 | 2604 | 56.1% (56.5%) | `v6_f0.25_h0.125_m26_c13_c0` + `ExtraTrees300` | 57.3% (57.2%) | 53.7% (54.2%) | 52.5% | NO |
| wavelet | 26 | 228 | 2604 | 59.2% (59.2%) | `dwt_db4_L6_entropy` + `RBF_SVM_C1` | 60.5% (60.5%) | 52.2% (52.6%) | 52.5% | NO |

## External emotion-training experiment — Exploratory external (300 µV epoch threshold)

External data has no driving segments; it is used only for emotion training (HAPPY/CALM=+1, FEAR/SAD=-1). Driving results remain on the frozen local test set.

| Family | External IDs | External epochs | Combined epochs | External-only CV acc (bal) | Combined selected variant + model | Combined emotion CV acc (bal) | Driving acc (bal) | Majority | 80%? |
|---|---:|---:|---:|---:|---|---:|---:|---:|---|
| qeeg | 26 | 1424 | 3800 | 54.7% (54.8%) | `bp_log` + `ExtraTrees300` | 57.8% (57.8%) | 53.6% (53.9%) | 52.5% | NO |

## 4-Channel Emotion Classifier — Local-only 4-channel emotion classifier

Binary anxiety target: FEAR+SAD = anxiety (-1), HAPPY+CALM = non-anxiety (+1). Local epochs use the strict 100 µV rule; external epochs use the stated relaxed threshold. Primary metric is participant-grouped leave-one-out CV over all pooled participants/groups. Driving is a frozen downstream test only and is never used for feature or model selection.

- Local emotion epochs: 708 from 12 sessions; external: 0 from 0 participants; pooled: 708 from 12 participants/groups.

| Family | Selected variant + model | Pooled/local CV acc (bal) | 95% CI | Local held-out acc (bal) | External held-out acc (bal) | Driving acc (bal) | Majority | 80%? |
|---|---|---:|---|---:|---:|---:|---:|---|
| qeeg4 | `full_4ch` + `RBF_SVM_C1` | 60.5% (59.5%) | 54.6–65.9% | 60.5% (59.5%) | — | 54.1% (56.8%) | 58.7% | NO |
| mfcc4 | `v7_f0.50_h0.25_m40_c20` + `RBF_SVM_C10` | 61.4% (60.0%) | 58.3–65.6% | 61.4% (60.0%) | — | 47.3% (48.6%) | 58.7% | NO |
| wavelet4 | `cwt_morlet_nc4_power` + `RBF_SVM_C1` | 62.1% (61.6%) | 58.3–66.9% | 62.1% (61.6%) | — | 57.1% (59.2%) | 58.7% | NO |
| fusion4 | `fusion_mv5_wcwt` + `ExtraTrees300` | 65.1% (62.4%) | 58.8–70.1% | 65.1% (62.4%) | — | 51.7% (56.0%) | 58.7% | NO |

Note: per-family variant/model selection used the same participant-grouped CV, so these are selected-on-CV (optimistic) estimates rather than fully nested estimates.

## 4-Channel Emotion Classifier — Pooled local + external 4-channel emotion classifier (external 300 µV)

Binary anxiety target: FEAR+SAD = anxiety (-1), HAPPY+CALM = non-anxiety (+1). Local epochs use the strict 100 µV rule; external epochs use the stated relaxed threshold. Primary metric is participant-grouped leave-one-out CV over all pooled participants/groups. Driving is a frozen downstream test only and is never used for feature or model selection.

- Local emotion epochs: 708 from 12 sessions; external: 740 from 8 participants; pooled: 1448 from 20 participants/groups.

| Family | Selected variant + model | Pooled/local CV acc (bal) | 95% CI | Local held-out acc (bal) | External held-out acc (bal) | Driving acc (bal) | Majority | 80%? |
|---|---|---:|---|---:|---:|---:|---:|---|
| qeeg4 | `rel_4ch` + `RBF_SVM_C1` | 56.1% (56.3%) | 52.2–61.0% | 61.7% (59.9%) | 50.8% (50.7%) | 49.1% (52.5%) | 58.7% | NO |
| mfcc4 | `v5_f0.25_h0.125_m26_c13_mean` + `LinearSVM_C0.1` | 57.5% (57.6%) | 54.0–61.3% | 58.9% (56.2%) | 56.1% (55.9%) | 51.8% (55.0%) | 58.7% | NO |
| wavelet4 | `cwt_morlet_nc4_power` + `ExtraTrees300` | 56.8% (56.8%) | 52.1–62.2% | 64.0% (61.6%) | 49.9% (49.7%) | 52.7% (56.6%) | 58.7% | NO |
| fusion4 | `fusion_mv5_wcwt` + `ExtraTrees300` | 59.1% (59.0%) | 54.4–64.7% | 64.5% (61.7%) | 53.9% (53.8%) | 51.1% (56.1%) | 58.7% | NO |

Note: per-family variant/model selection used the same participant-grouped CV, so these are selected-on-CV (optimistic) estimates rather than fully nested estimates.

## 4-Channel Emotion Classifier — Pooled sensitivity: external 100 µV

Binary anxiety target: FEAR+SAD = anxiety (-1), HAPPY+CALM = non-anxiety (+1). Local epochs use the strict 100 µV rule; external epochs use the stated relaxed threshold. Primary metric is participant-grouped leave-one-out CV over all pooled participants/groups. Driving is a frozen downstream test only and is never used for feature or model selection.

- Local emotion epochs: 708 from 12 sessions; external: 153 from 3 participants; pooled: 861 from 15 participants/groups.

| Family | Selected variant + model | Pooled/local CV acc (bal) | 95% CI | Local held-out acc (bal) | External held-out acc (bal) | Driving acc (bal) | Majority | 80%? |
|---|---|---:|---|---:|---:|---:|---:|---|
| qeeg4 | `rel_ratios_4ch` + `LinearSVM_C0.1` | 59.5% (58.7%) | 54.7–64.1% | 61.6% (59.4%) | 49.7% (48.4%) | 46.1% (49.0%) | 58.7% | NO |
| mfcc4 | `v7_f0.50_h0.25_m40_c20` + `RBF_SVM_C1` | 58.1% (57.9%) | 54.6–61.3% | 59.3% (58.4%) | 52.3% (51.3%) | 48.1% (48.8%) | 58.7% | NO |
| wavelet4 | `cwt_morlet_nc5.5_std` + `ExtraTrees300` | 60.9% (60.0%) | 56.2–65.3% | 63.1% (60.9%) | 50.3% (49.2%) | 51.2% (55.7%) | 58.7% | NO |

Note: per-family variant/model selection used the same participant-grouped CV, so these are selected-on-CV (optimistic) estimates rather than fully nested estimates.

## 4-Channel Emotion Classifier — Pooled sensitivity: external 400 µV

Binary anxiety target: FEAR+SAD = anxiety (-1), HAPPY+CALM = non-anxiety (+1). Local epochs use the strict 100 µV rule; external epochs use the stated relaxed threshold. Primary metric is participant-grouped leave-one-out CV over all pooled participants/groups. Driving is a frozen downstream test only and is never used for feature or model selection.

- Local emotion epochs: 708 from 12 sessions; external: 1010 from 8 participants; pooled: 1718 from 20 participants/groups.

| Family | Selected variant + model | Pooled/local CV acc (bal) | 95% CI | Local held-out acc (bal) | External held-out acc (bal) | Driving acc (bal) | Majority | 80%? |
|---|---|---:|---|---:|---:|---:|---:|---|
| qeeg4 | `rel_4ch` + `RBF_SVM_C1` | 56.5% (56.6%) | 52.5–61.3% | 61.3% (59.0%) | 53.2% (53.0%) | 49.0% (52.8%) | 58.7% | NO |
| mfcc4 | `v6_f0.25_h0.125_m26_c13_c0` + `LinearSVM_C0.1` | 58.8% (58.8%) | 55.4–62.8% | 58.8% (57.3%) | 58.8% (58.7%) | 51.2% (52.4%) | 58.7% | NO |
| wavelet4 | `cwt_morlet_nc4_power` + `RBF_SVM_C1` | 57.0% (57.3%) | 52.1–61.6% | 62.6% (60.9%) | 53.1% (52.8%) | 54.0% (57.1%) | 58.7% | NO |

Note: per-family variant/model selection used the same participant-grouped CV, so these are selected-on-CV (optimistic) estimates rather than fully nested estimates.

## Key findings

- **qEEG band-power (matched baseline)**: emotion CV 61.2%; driving test 53.5% vs 52.5% majority baseline (above baseline); 80% target not met.
- **MFCC**: emotion CV 58.9%; driving test 53.7% vs 52.5% majority baseline (above baseline); 80% target not met.
- **Wavelet**: emotion CV 60.5%; driving test 52.1% vs 52.5% majority baseline (below baseline); 80% target not met.
- **MFCC (strict 4-channel)**: emotion CV 61.4%; driving test 47.3% vs 58.7% majority baseline (below baseline); 80% target not met.
- Highest emotion CV in this run: **MFCC (strict 4-channel)** (61.4%), but emotion CV selection does not transfer to driving: all driving tests remain near or below the majority baseline.
- **Local-only 4-channel emotion classifier**: best emotion CV **65.1%** (62.4% balanced, `fusion4`); 80% target not met.
- **Pooled local + external 4-channel emotion classifier (external 300 µV)**: best emotion CV **59.1%** (59.0% balanced, `fusion4`); 80% target not met.
- **Pooled sensitivity: external 100 µV**: best emotion CV **60.9%** (60.0% balanced, `wavelet4`); 80% target not met.
- **Pooled sensitivity: external 400 µV**: best emotion CV **58.8%** (58.8% balanced, `mfcc4`); 80% target not met.
- The shared local dataset now contains 15 included sessions (13 complete-questionnaire); the minimum of 12 complete-questionnaire participants is now met. Most recent additions: `salsabila` and `khadijah`.
- Sampled-window rail hits/50 Hz interference appear in **12 of 15** included sessions (Mansur, ailhakim, aiman, aliya, imranbetulmunshi, irdhina, jemansyahmadi, mainmin, nadia, pojey, salsabila, syahmiwajdi_2); `nadia` in particular has 0 valid epochs in the strict 4-channel readiness check. No session was silently excluded; use the per-session signal-quality table when interpreting results.
- The strict 4-channel comparison now has usable emotion epochs but no session passed the strict 4-channel valid-epoch eligibility rule (see `reports/mfcc_study_4ch_report.md` / `reports/study_readiness_report.md`), so it remains a transparency comparison only.
- The pre-registered 4-channel qEEG primary model still cannot be trained under its eligibility rules; the qEEG row here is the matched 2-channel exploratory baseline.

## Output files

- `reports/qeeg_study_report.md`, `reports/mfcc_study_report.md`, `reports/wavelet_study_report.md`, `reports/mfcc_study_4ch_report.md`
- `reports/model_comparison.csv` and `reports/per_session_comparison.csv`
- `reports/session_signal_quality.csv`
- Per-run artifacts under `artifacts/qeeg_study/`, `artifacts/mfcc_study/`, `artifacts/wavelet_study/`, `artifacts/mfcc_study_4ch/`

