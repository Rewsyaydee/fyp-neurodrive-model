# NeuroDrive Wavelet Study Report (AF8 + TP9 only)

Generated: 2026-12-24T18:00:22

## 1. Executive summary

- **Target accuracy:** 80.0%. **Verdict: NOT ACHIEVED** on the held-out driving test set.
- Selected pipeline: `dwt_db4_L6_log_energy` + `LR_C0.1` (selected using emotion leave-one-session-out CV only; driving test frozen).
- Emotion CV accuracy: **57.3%** (balanced 57.3%); 95% session-bootstrap CI accuracy [51.6%, 66.9%], balanced [52.6%, 67.0%].
- Driving test accuracy: **45.5%** (balanced 48.7%); 95% CI accuracy [41.7%, 49.5%], balanced [46.2%, 51.4%]; majority-class baseline accuracy 55.2%.
- Data: 6 included sessions, 798 valid emotion epochs (+1=385, -1=413), 3534 driving epochs (CALM/+1=1584, STRESS/-1=1950).
- Runtime: 79.8 s. No synthetic or fabricated data were used.
- MFCC comparison (same splits): emotion CV 56.4% (balanced 56.7%); driving accuracy 46.7% (balanced 47.9%).

## 2. Data audit and frozen split

AF8 and TP9 are the only channels loaded. AF7 and TP10 are removed completely. Same inclusion rules and frozen split as the MFCC study; no labels or raw data were changed.

### Included sessions

| Session | HAPPY s | CALM video s | SAD s | FEAR s | CALM drive s | STRESS drive s | Overrides |
|---|---:|---:|---:|---:|---:|---:|---:|
| Mansur | 60.0 | 60.0 | 60.0 | 60.0 | 753.9 | 360.0 | 1 |
| aiman | 60.0 | 60.0 | 60.0 | 60.0 | 360.0 | 474.5 | 1 |
| imranbetulmunshi | 60.0 | 60.0 | 60.0 | 60.0 | 360.0 | 360.0 | 0 |
| jemansyahmadi | 60.0 | 60.0 | 60.0 | 60.0 | 360.0 | 360.0 | 1 |
| mainmin | 60.0 | 60.0 | 60.0 | 60.0 | 360.0 | 483.2 | 0 |
| syahmiwajdi_2 | 60.0 | 60.0 | 60.0 | 60.0 | 360.0 | 360.0 | 1 |

### Epoch/quality coverage

| Session | Emotion valid/total (%) | Driving CALM valid/total | Driving STRESS valid/total |
|---|---:|---:|---:|
| Mansur | 161/192 (83.9%) | 294/351 (83.8%) | 299/347 (86.2%) |
| aiman | 186/192 (96.9%) | 288/347 (83.0%) | 396/461 (85.9%) |
| imranbetulmunshi | 99/192 (51.6%) | 122/347 (35.2%) | 192/347 (55.3%) |
| jemansyahmadi | 73/192 (38.0%) | 285/327 (87.2%) | 287/347 (82.7%) |
| mainmin | 155/192 (80.7%) | 316/347 (91.1%) | 453/470 (96.4%) |
| syahmiwajdi_2 | 124/192 (64.6%) | 279/306 (91.2%) | 323/347 (93.1%) |

Excluded sessions: 17 (short/missing emotion or driving stages); full list in `artifacts/wavelet_study/audit_sessions.csv`. `furqanazman` is an excluded dry-run/test recording.

Raw EEG timestamp gaps (> 2 s): Mansur 637.4 s, aiman 20.2 s, jemansyahmadi 41.2 s, syahmiwajdi_2 20.9 s. Line charts break the line at long gaps.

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

- Valid emotion epochs: 798 across 6 sessions (+1=385, -1=413).
- Outer evaluation: leave-one-session-out by participant/session; scalers fit inside training folds only. Candidate models: LR (C 0.1, 1), Linear SVM (C 0.1), RBF SVM (C 1, 10), ExtraTrees (300 trees).

Top 10 candidates by emotion CV balanced accuracy:

| Feature variant | Model | Dim | CV accuracy | CV balanced acc | CV macro F1 |
|---|---|---:|---:|---:|---:|
| dwt_db4_L6_log_energy | LR_C0.1 | 14 | 57.3% | 57.3% | 0.573 |
| dwt_db4_L5_log_energy | LinearSVM_C0.1 | 12 | 57.3% | 57.3% | 0.573 |
| dwt_db4_L6_log_energy | LR_C1 | 14 | 57.1% | 57.2% | 0.571 |
| dwt_db4_L6_log_energy | LinearSVM_C0.1 | 14 | 57.1% | 57.2% | 0.571 |
| dwt_db4_L5_log_energy | LR_C0.1 | 12 | 56.1% | 56.2% | 0.561 |
| dwt_db4_L6_entropy | LR_C0.1 | 16 | 56.1% | 56.2% | 0.561 |
| dwt_db4_L6_entropy | LinearSVM_C0.1 | 16 | 56.1% | 56.2% | 0.561 |
| dwt_db4_L6_full | LinearSVM_C0.1 | 30 | 56.1% | 56.2% | 0.561 |
| dwt_db4_L6_entropy | LR_C1 | 16 | 56.0% | 56.1% | 0.560 |
| dwt_db4_L5_log_energy | LR_C1 | 12 | 56.0% | 56.1% | 0.560 |

Full table: `artifacts/wavelet_study/candidate_cv_results.csv`.

Selected by CV (balanced accuracy primary): **dwt_db4_L6_log_energy + LR_C0.1**.

- Emotion CV: accuracy **57.3%**, balanced **57.3%**, macro F1 0.573, ROC-AUC 0.576.
- 95% session-bootstrap CI: accuracy [51.6%, 66.9%], balanced [52.6%, 67.0%].
- Confusion matrix (true rows -1, +1; predicted cols -1, +1): [[229, 184], [157, 228]].

## 6. External driving test results

- **Accuracy: 45.5%** (target 80.0%); balanced accuracy **48.7%**.
- 95% session-cluster bootstrap CI: accuracy [41.7%, 49.5%], balanced [46.2%, 51.4%].
- Majority baseline accuracy: 55.2%; macro F1: 0.417; ROC-AUC: 0.474.
- Confusion matrix (true rows -1 STRESS, +1 CALM; predicted cols -1, +1): [[354, 1596], [329, 1255]].
- Anxiety (STRESS, -1) recall: 18.2%; Positive (CALM, +1) recall: 79.2%.

### Per-session driving metrics

| Session | n | accuracy | balanced acc | anxiety recall | positive recall |
|---|---:|---:|---:|---:|---:|
| Mansur | 593 | 46.0% | 46.3% | 19.4% | 73.1% |
| aiman | 684 | 45.0% | 49.8% | 19.4% | 80.2% |
| imranbetulmunshi | 314 | 40.8% | 45.3% | 25.0% | 65.6% |
| jemansyahmadi | 572 | 53.8% | 54.0% | 13.6% | 94.4% |
| mainmin | 769 | 39.0% | 45.0% | 11.5% | 78.5% |
| syahmiwajdi_2 | 602 | 48.5% | 50.4% | 24.8% | 76.0% |

## 7. Continuous score line charts

Score = `P(+1) - P(-1) = 2*P(+1) - 1` in [-1, +1]; > 0 positive emotion, < 0 anxiety, 0 neutral. A 15-epoch centred rolling median is overlaid on raw epoch scores.

- `artifacts/wavelet_study/line_charts/line_chart_Mansur.png`
- `artifacts/wavelet_study/line_charts/line_chart_aiman.png`
- `artifacts/wavelet_study/line_charts/line_chart_imranbetulmunshi.png`
- `artifacts/wavelet_study/line_charts/line_chart_jemansyahmadi.png`
- `artifacts/wavelet_study/line_charts/line_chart_mainmin.png`
- `artifacts/wavelet_study/line_charts/line_chart_syahmiwajdi_2.png`
- `artifacts/wavelet_study/line_charts/line_chart_all_sessions.png`

## 8. Sensitivity analyses

- **4_complete_questionnaire_sessions_only**: n_train_epochs 544, n_test_epochs 2451, accuracy 47.7%, balanced_accuracy 49.4%
- **driving_trim_0s**: n_test_epochs 3629, accuracy 45.7%, balanced_accuracy 48.8%
- **driving_trim_30s**: n_test_epochs 3059, accuracy 45.0%, balanced_accuracy 48.9%

## 9. Comparison with MFCC (same data/splits)

| Method | Emotion CV accuracy | Emotion CV balanced | Driving accuracy | Driving balanced |
|---|---:|---:|---:|---:|
| MFCC (v5_f0.25_h0.125_m26_c13_mean + RBF_SVM_C1) | 56.4% | 56.7% | 46.7% | 47.9% |
| Wavelet (dwt_db4_L6_log_energy + LR_C0.1) | 57.3% | 57.3% | 45.5% | 48.7% |

## 10. Failure analysis: why 80% was not reached

The frozen pipeline reached **45.5%** accuracy on the driving test vs the 80.0% target and a 55.2% majority baseline. The evidence points to these root causes:

- Random epoch 5-fold CV on the selected wavelet features gave 60.3%, while grouped leave-one-session-out CV gave 57.3%. Overlapping 2 s epochs leak session-specific information under random splits; the grouped result is the honest estimate.
- Simple AF8/TP9 band-power baseline with identical grouped CV reached 48.1% accuracy (48.2% balanced), near chance.
- Even a supervised diagnostic trained directly on driving labels (not the requested emotion-trained model) reached only 54.5% accuracy (55.0% balanced) in leave-one-session-out CV with the selected wavelet features, vs 55.2% majority baseline.
- Signal quality is modest: 69.3% of possible emotion epochs and 81.4% of possible driving epochs passed the two-channel artifact checks; only 6 sessions (minimum sample 12 not met); signal-quality overrides were used in: Mansur, aiman, jemansyahmadi, syahmiwajdi_2.
- Label/domain mismatch: training uses 60 s emotion-video stages (happy/calm vs fear/sad), testing uses calm vs stressful simulated driving. Wavelet features cannot bridge a construct/domain mismatch on their own.
- Wavelet limitations on this dataset: only 2 channels, short 2 s epochs (less than one low-delta Morlet cycle with high n_cycles), low alpha power, noisy contacts and raw gaps; CWT edge effects and DWT boundary handling add variance on short epochs.

## 11. Limitations and next steps

- Only 6 sessions (4 complete-questionnaire + older full-stage) were usable; minimum sample 12 is not met. Adjacent 2 s epochs overlap by 1 s.
- AF7/TP10 were removed as instructed; two channels prevent spatial filtering/ICA. Signal overrides were used in: Mansur, aiman, jemansyahmadi, syahmiwajdi_2.
- Emotion video labels (happy/calm vs fear/sad) are a different construct/domain from calm vs stress driving; wavelets cannot fix label mismatch.
- Low delta/alpha power, 256 Hz sampling and noisy contacts limit the signal available to DWT/CWT; 2 s epochs are short for low-frequency wavelets and CWT boundary effects.
- Next: collect >=12-15 clean participants without overrides, fix recording gaps, use task-matched labels, and validate with participant-level nested CV before comparing wavelet, band-power and MFCC features.

## 12. Reproducibility

- Run: `.venv\Scripts\python.exe analysis\wavelet_study.py`
- Shared preprocessing/evaluation helpers: `analysis/mfcc_study.py`; this script: `analysis/wavelet_study.py`.
- Outputs: `artifacts/wavelet_study/` and this report. AF8+TP9 only; no synthetic data.

