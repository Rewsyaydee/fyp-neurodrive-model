# NeuroDrive MFCC Study Report (AF8 + TP9 only)

Generated: 2026-12-29T10:53:45

## 1. Executive summary

- **Target accuracy:** 80.0%. **Verdict: NOT ACHIEVED** on the held-out driving test set.
- Selected pipeline: `v6_f0.25_h0.125_m26_c13_c0` + `ExtraTrees300` (selected using emotion leave-one-session-out CV only; driving test frozen).
- Emotion CV accuracy: **58.9%** (balanced 58.9%); session-bootstrap 95% CI accuracy [54.6%, 63.1%], balanced [54.6%, 63.1%].
- Driving test accuracy: **53.7%** (balanced 54.2%); 95% CI accuracy [48.4%, 60.1%], balanced [49.3%, 60.2%]; majority-class baseline accuracy 52.5%.
- Data: 15 included sessions, 2376 valid emotion epochs (+1=1200, -1=1176), 8740 valid driving epochs (CALM/+1=4148, STRESS/-1=4592).
- Runtime: 337.5 s. No synthetic or fabricated data were used.

## 2. Data audit and frozen split

AF8 and TP9 are the only channels loaded. AF7 and TP10 are removed completely. Inclusion required all four 60 s emotion stages and both CALM and STRESS driving segments (>= 60 s each), with a raw EEG file and marker file present.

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

### Excluded sessions (32)

| Session | Reason |
|---|---|
| 350petang | emotion stage too short: HAPPY,CALM,FEAR,SAD; no usable CALM driving segment; no usable STRESS driving segment |
| 3petang | emotion stage too short: HAPPY,CALM,FEAR,SAD; no usable CALM driving segment; no usable STRESS driving segment |
| SESSION_20261225_031223 | emotion stage too short: HAPPY,CALM,FEAR,SAD; no usable CALM driving segment; no usable STRESS driving segment |
| VideoDemonstration | emotion stage too short: HAPPY,CALM,FEAR,SAD; no usable CALM driving segment; no usable STRESS driving segment |
| VideoDemonstration_2 | emotion stage too short: HAPPY,CALM,FEAR,SAD; no usable CALM driving segment; no usable STRESS driving segment |
| amoi | emotion stage too short: HAPPY,CALM,FEAR,SAD; no usable CALM driving segment; no usable STRESS driving segment |
| chdckbatter | emotion stage too short: HAPPY,CALM,FEAR,SAD; no usable CALM driving segment; no usable STRESS driving segment |
| cureoliviarodrigo | no usable CALM driving segment; no usable STRESS driving segment |
| demo | emotion stage too short: CALM,FEAR,SAD; no usable CALM driving segment |
| donaazriterbangchinese | emotion stage too short: HAPPY,CALM,FEAR,SAD; no usable CALM driving segment; no usable STRESS driving segment |
| fatehbotak | emotion stage too short: HAPPY,CALM,FEAR,SAD; no usable CALM driving segment; no usable STRESS driving segment |
| furqanazman | emotion stage too short: HAPPY,CALM,FEAR,SAD; no usable CALM driving segment; no usable STRESS driving segment |
| huihui | emotion stage too short: CALM,FEAR,SAD; no usable CALM driving segment; no usable STRESS driving segment |
| husni | emotion stage too short: HAPPY,CALM,FEAR,SAD; no usable STRESS driving segment |
| imran | emotion stage too short: HAPPY,CALM,FEAR,SAD; no usable CALM driving segment; no usable STRESS driving segment |
| imranbetul | emotion stage too short: CALM,FEAR,SAD; no usable CALM driving segment; no usable STRESS driving segment |
| imranmunshi | emotion stage too short: HAPPY,CALM,FEAR,SAD; no usable CALM driving segment; no usable STRESS driving segment |
| irdhina2 | emotion stage too short: HAPPY,CALM,FEAR,SAD; no usable CALM driving segment; no usable STRESS driving segment |
| irdhina_2 | emotion stage too short: HAPPY,CALM,FEAR,SAD; no usable CALM driving segment; no usable STRESS driving segment |
| kelassyaryarwani | emotion stage too short: HAPPY,CALM,FEAR,SAD; no usable CALM driving segment; no usable STRESS driving segment |
| kuangsong | emotion stage too short: HAPPY,CALM,FEAR,SAD; no usable CALM driving segment; no usable STRESS driving segment |
| samsul | no raw EEG file; emotion stage too short: HAPPY,CALM,FEAR,SAD; no usable CALM driving segment; no usable STRESS driving segment |
| syahmiwajdi | emotion stage too short: HAPPY,CALM,FEAR,SAD; no usable CALM driving segment; no usable STRESS driving segment |
| syukrina | emotion stage too short: HAPPY,CALM,FEAR,SAD; no usable CALM driving segment; no usable STRESS driving segment |
| teeeesssstingggggg | emotion stage too short: HAPPY,CALM,FEAR,SAD; no usable CALM driving segment; no usable STRESS driving segment |
| test_no_car | no usable CALM driving segment; no usable STRESS driving segment |
| test_remove | emotion stage too short: HAPPY,CALM,FEAR,SAD; no usable CALM driving segment; no usable STRESS driving segment |
| testinggggggghhhh | emotion stage too short: HAPPY,CALM,FEAR,SAD; no usable CALM driving segment; no usable STRESS driving segment |
| testingnaksikirinshotr | emotion stage too short: CALM,FEAR,SAD; no usable CALM driving segment; no usable STRESS driving segment |
| testremoveee | emotion stage too short: HAPPY,CALM,FEAR,SAD; no usable CALM driving segment; no usable STRESS driving segment |
| tttttttt | emotion stage too short: HAPPY,CALM,FEAR,SAD; no usable CALM driving segment; no usable STRESS driving segment |
| vdieodemlo | emotion stage too short: HAPPY,CALM,FEAR,SAD |

`furqanazman` is a dry-run/test session (short stages, no real driving, signal override) and is excluded. `cureoliviarodrigo` has emotion stages but no usable driving segments.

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

Under the existing pre-registered epoch rule (>=70% valid and >=300 valid 1-s-step epochs per condition), sessions passing both driving conditions at trim=5s: **ailhakim, aliya, dhina, fatehbotakrotu, mainmin, nadia, pojey**. The required minimum sample of 12 participants is not met; this is an exploratory analysis.

Raw EEG timestamp gaps (> 2 s) were found in: Mansur 637.4 s, aiman 20.2 s, aliya 20.8 s, irdhina 20.4 s, jemansyahmadi 41.2 s, nadia 20.5 s, pojey 21.6 s, salsabila 21.3 s, syahmiwajdi_2 20.9 s. Gaps reduce available epochs and break signal continuity; the line charts break the line at long gaps.

## 3. Preprocessing and MFCC extraction

- Channels: AF8 and TP9 only (2 channels); sampling rate 256 Hz.
- Filters: 4th-order Butterworth band-pass 1-45 Hz (zero-phase) + 50 Hz notch (Q=30).
- Epochs: 2 s window, 1 s step; primary edge trim 5 s on every emotion stage and driving segment (needed because emotion clips are 60 s); sensitivity evaluated with 0 s and 30 s driving trim.
- Artifact rejection per epoch (both channels must pass): raw rail fraction <= 0.05 at 1450 +/- 1e-06, no NaNs, raw and filtered SD >= 0.5 uV, filtered peak-to-peak <= 100 uV.
- MFCC: implemented in NumPy/SciPy; Hanning-windowed frames inside each epoch; triangular mel filterbank over 1-45 Hz; orthonormal DCT-II; coefficients 1..n_mfcc (unless c0 included); frame mean/std concatenated across AF8 and TP9.

Variants evaluated (selection used emotion CV only):

- `v1_f0.50_h0.25_m26_c13`: frame 0.5 s, hop 0.25 s, n_fft 512, n_mels 26, n_mfcc 13, fmin 1 Hz, fmax 45 Hz, c0=False, stats=meanstd
- `v2_f0.25_h0.125_m26_c13`: frame 0.25 s, hop 0.125 s, n_fft 512, n_mels 26, n_mfcc 13, fmin 1 Hz, fmax 45 Hz, c0=False, stats=meanstd
- `v3_f0.25_h0.125_m20_c13`: frame 0.25 s, hop 0.125 s, n_fft 512, n_mels 20, n_mfcc 13, fmin 1 Hz, fmax 45 Hz, c0=False, stats=meanstd
- `v4_f0.25_h0.125_m40_c13`: frame 0.25 s, hop 0.125 s, n_fft 512, n_mels 40, n_mfcc 13, fmin 1 Hz, fmax 45 Hz, c0=False, stats=meanstd
- `v5_f0.25_h0.125_m26_c13_mean`: frame 0.25 s, hop 0.125 s, n_fft 512, n_mels 26, n_mfcc 13, fmin 1 Hz, fmax 45 Hz, c0=False, stats=mean
- `v6_f0.25_h0.125_m26_c13_c0`: frame 0.25 s, hop 0.125 s, n_fft 512, n_mels 26, n_mfcc 13, fmin 1 Hz, fmax 45 Hz, c0=True, stats=meanstd
- `v7_f0.50_h0.25_m40_c20`: frame 0.5 s, hop 0.25 s, n_fft 512, n_mels 40, n_mfcc 20, fmin 1 Hz, fmax 45 Hz, c0=False, stats=meanstd
- `v8_f1.00_h0.50_m40_c13`: frame 1 s, hop 0.5 s, n_fft 512, n_mels 40, n_mfcc 13, fmin 1 Hz, fmax 45 Hz, c0=False, stats=meanstd

## 4. Label mapping

Emotion training labels: HAPPY = +1, CALM (emotion video) = +1, FEAR = -1, SAD = -1. Driving external test labels: CALM driving = +1 (positive), STRESS driving = -1 (anxiety). Driving segments were never used for training, feature selection, or tuning.

## 5. Emotion training and model selection

- Valid emotion epochs: 2376 across 15 sessions (+1=1200, -1=1176).
- Outer evaluation: leave-one-session-out (GroupKFold by session); no random epoch splits.
- Candidate models: Logistic Regression (C 0.1, 1), Linear SVM (C 0.1), RBF SVM (C 1, 10), ExtraTrees (300 trees); StandardScaler fit inside training folds only.

Top 10 candidates by emotion CV balanced accuracy:

| Feature variant | Model | Dim | CV accuracy | CV balanced acc | CV macro F1 |
|---|---|---:|---:|---:|---:|
| v6_f0.25_h0.125_m26_c13_c0 | ExtraTrees300 | 52 | 58.9% | 58.9% | 0.589 |
| v5_f0.25_h0.125_m26_c13_mean | ExtraTrees300 | 26 | 58.4% | 58.4% | 0.584 |
| v6_f0.25_h0.125_m26_c13_c0 | LinearSVM_C0.1 | 52 | 58.2% | 58.2% | 0.582 |
| v8_f1.00_h0.50_m40_c13 | LR_C1 | 52 | 58.1% | 58.1% | 0.581 |
| v8_f1.00_h0.50_m40_c13 | LR_C0.1 | 52 | 58.0% | 58.0% | 0.579 |
| v6_f0.25_h0.125_m26_c13_c0 | LR_C1 | 52 | 57.7% | 57.7% | 0.577 |
| v6_f0.25_h0.125_m26_c13_c0 | LR_C0.1 | 52 | 57.7% | 57.7% | 0.577 |
| v2_f0.25_h0.125_m26_c13 | ExtraTrees300 | 52 | 57.4% | 57.4% | 0.574 |
| v8_f1.00_h0.50_m40_c13 | LinearSVM_C0.1 | 52 | 57.0% | 57.1% | 0.570 |
| v1_f0.50_h0.25_m26_c13 | ExtraTrees300 | 52 | 56.6% | 56.6% | 0.566 |

Full candidate table: `artifacts/mfcc_study/candidate_cv_results.csv`.

Selected by CV (balanced accuracy primary): **v6_f0.25_h0.125_m26_c13_c0 + ExtraTrees300**.

### Selected pipeline: held-out emotion CV

- Accuracy **58.9%**; balanced accuracy **58.9%**; macro F1 0.589; ROC-AUC 0.624.
- 95% session-bootstrap CI: accuracy [54.6%, 63.1%], balanced accuracy [54.6%, 63.1%].
- Confusion matrix (true rows -1, +1; predicted cols -1, +1): [[682, 494], [482, 718]]
- Majority baseline accuracy on the CV set: 50.5%.

## 6. External driving test results

- **Accuracy: 53.7%** (target 80.0%); balanced accuracy **54.2%**.
- 95% session-cluster bootstrap CI: accuracy [48.4%, 60.1%], balanced accuracy [49.3%, 60.2%].
- Majority-class baseline accuracy: 52.5%.
- Macro F1: 0.535; ROC-AUC: 0.553.
- Confusion matrix (true rows -1 STRESS, +1 CALM; predicted cols -1, +1): [[2025, 2567], [1479, 2669]].
- Anxiety (STRESS, -1) recall: 44.1%; Positive (CALM, +1) recall: 64.3%.

### Per-session driving metrics

| Session | n | accuracy | balanced acc | anxiety recall | positive recall |
|---|---:|---:|---:|---:|---:|
| Mansur | 593 | 53.6% | 53.8% | 29.4% | 78.2% |
| ailhakim | 646 | 78.2% | 77.7% | 85.7% | 69.6% |
| aiman | 684 | 46.6% | 47.9% | 40.2% | 55.6% |
| aliya | 679 | 39.3% | 37.8% | 5.6% | 70.1% |
| dhina | 675 | 68.4% | 68.4% | 68.2% | 68.7% |
| fatehbotakrotu | 644 | 51.6% | 52.0% | 30.5% | 73.4% |
| imranbetulmunshi | 314 | 50.3% | 42.9% | 76.0% | 9.8% |
| irdhina | 393 | 52.9% | 51.5% | 67.8% | 35.2% |
| jemansyahmadi | 572 | 58.9% | 59.0% | 38.3% | 79.6% |
| khadijah | 616 | 62.2% | 63.2% | 94.3% | 32.1% |
| mainmin | 769 | 41.9% | 47.0% | 18.1% | 75.9% |
| nadia | 638 | 44.2% | 43.8% | 24.9% | 62.8% |
| pojey | 675 | 50.5% | 51.1% | 25.5% | 76.7% |
| salsabila | 240 | 61.3% | 58.1% | 85.1% | 31.1% |
| syahmiwajdi_2 | 602 | 52.0% | 53.9% | 27.2% | 80.6% |

## 7. Continuous score line charts

Score definition: `score = P(class +1) - P(class -1) = 2 * P(+1) - 1`, bounded to [-1, +1]. A score above 0 indicates predicted positive emotion; below 0 indicates predicted anxiety; 0 is the neutral boundary. The line charts use the frozen model on driving epochs; a 15-epoch centred rolling median is overlaid on the raw epoch score.

- `artifacts/mfcc_study/line_charts/line_chart_Mansur.png`
- `artifacts/mfcc_study/line_charts/line_chart_ailhakim.png`
- `artifacts/mfcc_study/line_charts/line_chart_aiman.png`
- `artifacts/mfcc_study/line_charts/line_chart_aliya.png`
- `artifacts/mfcc_study/line_charts/line_chart_dhina.png`
- `artifacts/mfcc_study/line_charts/line_chart_fatehbotakrotu.png`
- `artifacts/mfcc_study/line_charts/line_chart_imranbetulmunshi.png`
- `artifacts/mfcc_study/line_charts/line_chart_irdhina.png`
- `artifacts/mfcc_study/line_charts/line_chart_jemansyahmadi.png`
- `artifacts/mfcc_study/line_charts/line_chart_khadijah.png`
- `artifacts/mfcc_study/line_charts/line_chart_mainmin.png`
- `artifacts/mfcc_study/line_charts/line_chart_nadia.png`
- `artifacts/mfcc_study/line_charts/line_chart_pojey.png`
- `artifacts/mfcc_study/line_charts/line_chart_salsabila.png`
- `artifacts/mfcc_study/line_charts/line_chart_syahmiwajdi_2.png`
- `artifacts/mfcc_study/line_charts/line_chart_all_sessions.png`

## 8. Sensitivity analyses

- **complete_questionnaire_sessions_only**: n_train_epochs 2122, n_test_epochs 7657, accuracy 54.7%, balanced_accuracy 55.1%
- **driving_trim_0s**: n_test_epochs 8967, accuracy 54.1%, balanced_accuracy 54.6%
- **driving_trim_30s**: n_test_epochs 7517, accuracy 52.6%, balanced_accuracy 53.3%

## 9. Failure analysis: why 80% was not reached

The frozen pipeline reached **53.7%** accuracy on the driving test vs the 80.0% target and a 52.5% majority baseline. The gap is not a tuning problem; the evidence points to several root causes:

- Random epoch 5-fold CV on the same emotion features gave 72.8%, while grouped leave-one-session-out CV gave 58.9%. Because adjacent 2 s epochs overlap by 1 s and come from the same short stage, random splitting leaks session/epoch-specific information; the grouped estimate is the honest one.
- Simple 2-channel delta/theta/alpha/beta/gamma relative band-power baseline with the same grouped CV reached 55.3% accuracy (55.3% balanced) — near chance. This indicates the low accuracy is not unique to MFCC; the AF8/TP9 emotion signal is weak.
- Even a supervised diagnostic trained directly on driving labels (not the requested emotion-trained model) reached only 51.1% accuracy (50.7% balanced) in leave-one-session-out CV using the same MFCC features; the majority-class baseline is 52.5%. That diagnostic is only marginally above the majority baseline and near chance on balanced accuracy, so MFCCs of these short AF8/TP9 epochs do not carry a reliable calm-vs-stress driving signature.
- Signal quality is modest: only 82.5% of possible emotion epochs and 82.4% of possible driving epochs passed the strict two-channel artifact checks; the included sessions are only 15 (minimum sample 12 not met), and the signal-quality override was used in Mansur, aiman, jemansyahmadi, nadia, pojey, syahmiwajdi_2.
- Label and domain mismatch is severe: training uses 60 s emotion-video stages (happy/calm vs fear/sad), whereas evaluation uses calm vs stressful simulated driving segments. The binary mapping cannot guarantee that video-induced valence transfers to driving stress, and 60 s clips provide only a short, weak induction block.
- MFCCs summarise a smooth log-mel spectral envelope and discard time-domain/spatial structure; on 256 Hz EEG over 1-45 Hz the mel scale is nearly linear, so the coefficients are dominated by low-frequency/delta spectral shape. With only two channels (AF8/TP9), no spatial filtering or artifact-subspace correction is possible.

## 10. Limitations and next steps

- Only 15 sessions (13 with a complete questionnaire schedule + 2 older full-stage sessions) were usable; the pre-registered minimum sample is 12 participants. Epoch-level sample counts overstate independent information because adjacent 2 s epochs overlap and are strongly autocorrelated.
- AF7/TP10 were removed as instructed; only two channels remain, preventing spatial filtering or ICA-based artifact correction. Signal-quality overrides were used in: Mansur, aiman, jemansyahmadi, nadia, pojey, syahmiwajdi_2 (no override marker: ailhakim, aliya, dhina, fatehbotakrotu, imranbetulmunshi, irdhina, khadijah, mainmin, salsabila). AF8/TP9 still show modest alpha and weak inter-channel correlation.
- Training labels come from 60 s emotion-video stages (happy/calm vs fear/sad), while the test labels are calm vs stress driving in City Car Driving 2.0. These are different constructs and domains; a model trained on video-induced valence cannot be assumed to measure driving anxiety.
- MFCCs are designed for audio spectral envelopes; on 256 Hz EEG, the mel scale is nearly linear over 1-45 Hz and DCT summarises a smooth log-spectrum dominated by delta/theta activity. A negative finding for MFCC does not prove EEG contains no anxiety signal.
- To pursue the original objective: collect >=12 eligible participants with clean AF8+TP9 (and ideally AF7/TP10) contact, enforce the signal gate instead of overriding it, use longer/standardised emotion or stress induction with manipulation checks, and compare pre-registered EEG band-power/connectivity features against MFCC with participant-level nested validation.

## 11. Reproducibility and files

- Run: `.venv\Scripts\python.exe analysis\mfcc_study.py`
- Outputs: `artifacts/mfcc_study/` (audit CSV, feature CSVs, candidate CV table, metrics JSON, driving predictions, per-session CSVs, line charts) and this report.
- Script: `analysis/mfcc_study.py`. AF8+TP9 only; no synthetic data; no automatic writes to `data/raw`, `data/labels`, or existing reports.

