# NeuroDrive Wavelet Study Report (AF8 + TP9 only)

Generated: 2026-12-29T10:59:27

## 1. Executive summary

- **Target accuracy:** 80.0%. **Verdict: NOT ACHIEVED** on the held-out driving test set.
- Selected pipeline: `dwt_db4_L6_entropy` + `RBF_SVM_C1` (selected using emotion leave-one-session-out CV only; driving test frozen).
- Emotion CV accuracy: **60.5%** (balanced 60.5%); 95% session-bootstrap CI accuracy [55.3%, 65.9%], balanced [55.3%, 66.0%].
- Driving test accuracy: **52.1%** (balanced 52.6%); 95% CI accuracy [46.8%, 57.5%], balanced [47.4%, 57.6%]; majority-class baseline accuracy 52.5%.
- Data: 15 included sessions, 2376 valid emotion epochs (+1=1200, -1=1176), 8740 driving epochs (CALM/+1=4148, STRESS/-1=4592).
- Runtime: 335.2 s. No synthetic or fabricated data were used.
- MFCC comparison (same splits): emotion CV 58.9% (balanced 58.9%); driving accuracy 53.7% (balanced 54.2%).

## 2. Data audit and frozen split

AF8 and TP9 are the only channels loaded. AF7 and TP10 are removed completely. Same inclusion rules and frozen split as the MFCC study; no labels or raw data were changed.

### Included sessions

| Session | HAPPY s | CALM video s | SAD s | FEAR s | CALM drive s | STRESS drive s | Overrides |
|---|---:|---:|---:|---:|---:|---:|---:|
| Mansur | 60.0 | 60.0 | 60.0 | 60.0 | 753.9 | 360.0 | 1 |
| ailhakim | 60.0 | 60.0 | 60.0 | 60.0 | 360.0 | 360.0 | 0 |
| aiman | 60.0 | 60.0 | 60.0 | 60.0 | 360.0 | 474.5 | 1 |
| aliya | 60.0 | 60.0 | 60.0 | 60.0 | 437.7 | 360.0 | 0 |
| dhina | 60.0 | 60.0 | 60.0 | 60.0 | 360.0 | 360.0 | 0 |
| fatehbotakrotu | 60.0 | 60.0 | 60.0 | 60.0 | 360.0 | 360.0 | 0 |
| imranbetulmunshi | 60.0 | 60.0 | 60.0 | 60.0 | 360.0 | 360.0 | 0 |
| irdhina | 60.0 | 60.0 | 60.0 | 60.0 | 388.8 | 360.0 | 0 |
| jemansyahmadi | 60.0 | 60.0 | 60.0 | 60.0 | 360.0 | 360.0 | 1 |
| khadijah | 60.0 | 60.0 | 60.0 | 60.0 | 360.0 | 360.0 | 0 |
| mainmin | 60.0 | 60.0 | 60.0 | 60.0 | 360.0 | 483.2 | 0 |
| nadia | 60.0 | 60.0 | 60.0 | 60.0 | 360.0 | 360.0 | 1 |
| pojey | 60.0 | 60.0 | 60.0 | 60.0 | 360.0 | 360.0 | 1 |
| salsabila | 60.0 | 60.0 | 60.0 | 60.0 | 360.0 | 374.1 | 0 |
| syahmiwajdi_2 | 60.0 | 60.0 | 60.0 | 60.0 | 360.0 | 360.0 | 1 |

### Epoch/quality coverage

| Session | Emotion valid/total (%) | Driving CALM valid/total | Driving STRESS valid/total |
|---|---:|---:|---:|
| Mansur | 161/192 (83.9%) | 294/351 (83.8%) | 299/347 (86.2%) |
| ailhakim | 185/192 (96.4%) | 303/347 (87.3%) | 343/347 (98.8%) |
| aiman | 186/192 (96.9%) | 288/347 (83.0%) | 396/461 (85.9%) |
| aliya | 176/192 (91.7%) | 355/404 (87.9%) | 324/347 (93.4%) |
| dhina | 190/192 (99.0%) | 332/347 (95.7%) | 343/347 (98.8%) |
| fatehbotakrotu | 188/192 (97.9%) | 316/347 (91.1%) | 328/347 (94.5%) |
| imranbetulmunshi | 99/192 (51.6%) | 122/347 (35.2%) | 192/347 (55.3%) |
| irdhina | 192/192 (100.0%) | 179/356 (50.3%) | 214/327 (65.4%) |
| jemansyahmadi | 73/192 (38.0%) | 285/327 (87.2%) | 287/347 (82.7%) |
| khadijah | 166/192 (86.5%) | 318/347 (91.6%) | 298/347 (85.9%) |
| mainmin | 155/192 (80.7%) | 316/347 (91.1%) | 453/470 (96.4%) |
| nadia | 189/192 (98.4%) | 325/347 (93.7%) | 313/327 (95.7%) |
| pojey | 169/192 (88.0%) | 330/347 (95.1%) | 345/347 (99.4%) |
| salsabila | 123/192 (64.1%) | 106/347 (30.5%) | 134/340 (39.4%) |
| syahmiwajdi_2 | 124/192 (64.6%) | 279/306 (91.2%) | 323/347 (93.1%) |

Excluded sessions: 32 (short/missing emotion or driving stages); full list in `artifacts/wavelet_study/audit_sessions.csv`. `furqanazman` is an excluded dry-run/test recording.

Raw EEG timestamp gaps (> 2 s): Mansur 637.4 s, aiman 20.2 s, aliya 20.8 s, irdhina 20.4 s, jemansyahmadi 41.2 s, nadia 20.5 s, pojey 21.6 s, salsabila 21.3 s, syahmiwajdi_2 20.9 s. Line charts break the line at long gaps.

## 3. Wavelet feature extraction

- **DWT (PyWavelets):** per channel, `wavedec` with `mode='symmetric'` at level 6 (the maximum valid level for a 512-sample epoch with db4/sym4; level 7 triggers boundary effects in PyWavelets) plus a level-5 sensitivity variant. At 256 Hz, level-6 sub-bands cover approx 0-2, 2-4, 4-8, 8-16, 16-32, 32-64 and 64-128 Hz. Features: log sub-band energy, relative energy and wavelet entropy (Shannon entropy of relative energies).
- **CWT (MNE Morlet):** three frequencies per band, theta 4-8 Hz, alpha 8-13 Hz, beta 13-30 Hz, gamma 30-45 Hz (2 s epochs are too short for reliable low-delta Morlet CWT; DWT covers 1-4 Hz). Features per channel: band log-mean power, relative band power, log-power temporal standard deviation (for std variants), and wavelet entropy.
- No CWT/DWT parameter was tuned on the driving test set.

Variants evaluated:

- `dwt_db4_L6_log_energy`: method=dwt, wavelet=db4, level=6, feature_set=log_energy
- `dwt_db4_L6_entropy`: method=dwt, wavelet=db4, level=6, feature_set=entropy
- `dwt_db4_L6_full`: method=dwt, wavelet=db4, level=6, feature_set=full
- `dwt_sym4_L6_full`: method=dwt, wavelet=sym4, level=6, feature_set=full
- `dwt_db4_L5_log_energy`: method=dwt, wavelet=db4, level=5, feature_set=log_energy
- `cwt_morlet_nc4_power`: method=cwt, n_cycles=4, include_std=False
- `cwt_morlet_nc4_std`: method=cwt, n_cycles=4, include_std=True
- `cwt_morlet_nc5.5_std`: method=cwt, n_cycles=5.5, include_std=True

## 4. Label mapping

Emotion training: HAPPY = +1, CALM (emotion video) = +1, FEAR = -1, SAD = -1. Driving external test: CALM drive = +1, STRESS drive = -1. Driving segments were never used for training or tuning.

## 5. Emotion training and model selection

- Valid emotion epochs: 2376 across 15 sessions (+1=1200, -1=1176).
- Outer evaluation: leave-one-session-out by participant/session; scalers fit inside training folds only. Candidate models: LR (C 0.1, 1), Linear SVM (C 0.1), RBF SVM (C 1, 10), ExtraTrees (300 trees).

Top 10 candidates by emotion CV balanced accuracy:

| Feature variant | Model | Dim | CV accuracy | CV balanced acc | CV macro F1 |
|---|---|---:|---:|---:|---:|
| dwt_db4_L6_entropy | RBF_SVM_C1 | 16 | 60.5% | 60.5% | 0.605 |
| dwt_db4_L6_log_energy | RBF_SVM_C1 | 14 | 60.4% | 60.3% | 0.603 |
| dwt_db4_L5_log_energy | ExtraTrees300 | 12 | 60.2% | 60.2% | 0.602 |
| dwt_sym4_L6_full | RBF_SVM_C1 | 30 | 60.1% | 60.1% | 0.601 |
| dwt_db4_L5_log_energy | RBF_SVM_C1 | 12 | 60.1% | 60.1% | 0.600 |
| cwt_morlet_nc4_power | RBF_SVM_C1 | 18 | 59.9% | 59.9% | 0.597 |
| dwt_sym4_L6_full | ExtraTrees300 | 30 | 59.7% | 59.6% | 0.596 |
| dwt_db4_L6_full | RBF_SVM_C1 | 30 | 59.5% | 59.5% | 0.594 |
| dwt_db4_L6_entropy | RBF_SVM_C10 | 16 | 59.5% | 59.5% | 0.594 |
| dwt_db4_L6_full | ExtraTrees300 | 30 | 59.3% | 59.2% | 0.592 |

Full table: `artifacts/wavelet_study/candidate_cv_results.csv`.

Selected by CV (balanced accuracy primary): **dwt_db4_L6_entropy + RBF_SVM_C1**.

- Emotion CV: accuracy **60.5%**, balanced **60.5%**, macro F1 0.605, ROC-AUC 0.644.
- 95% session-bootstrap CI: accuracy [55.3%, 65.9%], balanced [55.3%, 66.0%].
- Confusion matrix (true rows -1, +1; predicted cols -1, +1): [[693, 483], [455, 745]].

## 6. External driving test results

- **Accuracy: 52.1%** (target 80.0%); balanced accuracy **52.6%**.
- 95% session-cluster bootstrap CI: accuracy [46.8%, 57.5%], balanced [47.4%, 57.6%].
- Majority baseline accuracy: 52.5%; macro F1: 0.519; ROC-AUC: 0.535.
- Confusion matrix (true rows -1 STRESS, +1 CALM; predicted cols -1, +1): [[1995, 2597], [1590, 2558]].
- Anxiety (STRESS, -1) recall: 43.4%; Positive (CALM, +1) recall: 61.7%.

### Per-session driving metrics

| Session | n | accuracy | balanced acc | anxiety recall | positive recall |
|---|---:|---:|---:|---:|---:|
| Mansur | 593 | 47.7% | 47.9% | 28.1% | 67.7% |
| ailhakim | 646 | 69.5% | 69.1% | 75.2% | 63.0% |
| aiman | 684 | 33.9% | 35.4% | 26.3% | 44.4% |
| aliya | 679 | 36.8% | 35.7% | 10.2% | 61.1% |
| dhina | 675 | 66.2% | 66.3% | 58.9% | 73.8% |
| fatehbotakrotu | 644 | 51.1% | 51.5% | 28.4% | 74.7% |
| imranbetulmunshi | 314 | 55.1% | 46.4% | 85.4% | 7.4% |
| irdhina | 393 | 51.7% | 48.9% | 79.4% | 18.4% |
| jemansyahmadi | 572 | 52.6% | 52.7% | 23.7% | 81.8% |
| khadijah | 616 | 58.1% | 59.3% | 95.3% | 23.3% |
| mainmin | 769 | 49.0% | 52.5% | 33.1% | 71.8% |
| nadia | 638 | 49.8% | 49.5% | 31.9% | 67.1% |
| pojey | 675 | 51.9% | 52.7% | 13.3% | 92.1% |
| salsabila | 240 | 60.4% | 57.6% | 82.1% | 33.0% |
| syahmiwajdi_2 | 602 | 56.1% | 57.4% | 39.9% | 74.9% |

## 7. Continuous score line charts

Score = `P(+1) - P(-1) = 2*P(+1) - 1` in [-1, +1]; > 0 positive emotion, < 0 anxiety, 0 neutral. A 15-epoch centred rolling median is overlaid on raw epoch scores.

- `artifacts/wavelet_study/line_charts/line_chart_Mansur.png`
- `artifacts/wavelet_study/line_charts/line_chart_ailhakim.png`
- `artifacts/wavelet_study/line_charts/line_chart_aiman.png`
- `artifacts/wavelet_study/line_charts/line_chart_aliya.png`
- `artifacts/wavelet_study/line_charts/line_chart_dhina.png`
- `artifacts/wavelet_study/line_charts/line_chart_fatehbotakrotu.png`
- `artifacts/wavelet_study/line_charts/line_chart_imranbetulmunshi.png`
- `artifacts/wavelet_study/line_charts/line_chart_irdhina.png`
- `artifacts/wavelet_study/line_charts/line_chart_jemansyahmadi.png`
- `artifacts/wavelet_study/line_charts/line_chart_khadijah.png`
- `artifacts/wavelet_study/line_charts/line_chart_mainmin.png`
- `artifacts/wavelet_study/line_charts/line_chart_nadia.png`
- `artifacts/wavelet_study/line_charts/line_chart_pojey.png`
- `artifacts/wavelet_study/line_charts/line_chart_salsabila.png`
- `artifacts/wavelet_study/line_charts/line_chart_syahmiwajdi_2.png`
- `artifacts/wavelet_study/line_charts/line_chart_all_sessions.png`

## 8. Sensitivity analyses

- **complete_questionnaire_sessions_only**: n_train_epochs 2122, n_test_epochs 7657, accuracy 51.8%, balanced_accuracy 52.1%
- **driving_trim_0s**: n_test_epochs 8967, accuracy 51.9%, balanced_accuracy 52.4%
- **driving_trim_30s**: n_test_epochs 7517, accuracy 51.4%, balanced_accuracy 51.9%

## 9. Comparison with MFCC (same data/splits)

| Method | Emotion CV accuracy | Emotion CV balanced | Driving accuracy | Driving balanced |
|---|---:|---:|---:|---:|
| MFCC (v6_f0.25_h0.125_m26_c13_c0 + ExtraTrees300) | 58.9% | 58.9% | 53.7% | 54.2% |
| Wavelet (dwt_db4_L6_entropy + RBF_SVM_C1) | 60.5% | 60.5% | 52.1% | 52.6% |

## 10. Failure analysis: why 80% was not reached

The frozen pipeline reached **52.1%** accuracy on the driving test vs the 80.0% target and a 52.5% majority baseline. The evidence points to these root causes:

- Random epoch 5-fold CV on the selected wavelet features gave 70.5%, while grouped leave-one-session-out CV gave 60.5%. Overlapping 2 s epochs leak session-specific information under random splits; the grouped result is the honest estimate.
- Simple AF8/TP9 band-power baseline with identical grouped CV reached 55.3% accuracy (55.3% balanced), near chance.
- Even a supervised diagnostic trained directly on driving labels (not the requested emotion-trained model) reached only 52.8% accuracy (52.9% balanced) in leave-one-session-out CV with the selected wavelet features, vs 52.5% majority baseline.
- Signal quality is modest: 82.5% of possible emotion epochs and 82.4% of possible driving epochs passed the two-channel artifact checks; only 15 sessions (minimum sample 12 not met); signal-quality overrides were used in: Mansur, aiman, jemansyahmadi, nadia, pojey, syahmiwajdi_2.
- Label/domain mismatch: training uses 60 s emotion-video stages (happy/calm vs fear/sad), testing uses calm vs stressful simulated driving. Wavelet features cannot bridge a construct/domain mismatch on their own.
- Wavelet limitations on this dataset: only 2 channels, short 2 s epochs (less than one low-delta Morlet cycle with high n_cycles), low alpha power, noisy contacts and raw gaps; CWT edge effects and DWT boundary handling add variance on short epochs.

## 11. Limitations and next steps

- Only 15 sessions (13 complete-questionnaire + older full-stage) were usable; minimum sample 12 is not met. Adjacent 2 s epochs overlap by 1 s.
- AF7/TP10 were removed as instructed; two channels prevent spatial filtering/ICA. Signal overrides were used in: Mansur, aiman, jemansyahmadi, nadia, pojey, syahmiwajdi_2.
- Emotion video labels (happy/calm vs fear/sad) are a different construct/domain from calm vs stress driving; wavelets cannot fix label mismatch.
- Low delta/alpha power, 256 Hz sampling and noisy contacts limit the signal available to DWT/CWT; 2 s epochs are short for low-frequency wavelets and CWT boundary effects.
- Next: collect >=12-15 clean participants without overrides, fix recording gaps, use task-matched labels, and validate with participant-level nested CV before comparing wavelet, band-power and MFCC features.

## 12. Reproducibility

- Run: `.venv\Scripts\python.exe analysis\wavelet_study.py`
- Shared preprocessing/evaluation helpers: `analysis/mfcc_study.py`; this script: `analysis/wavelet_study.py`.
- Outputs: `artifacts/wavelet_study/` and this report. AF8+TP9 only; no synthetic data.

