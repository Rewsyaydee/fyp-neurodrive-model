# NeuroDrive 4-Channel MFCC Comparison Report (AF7+AF8+TP9+TP10)

Generated: 2026-12-29T11:16:53

## 1. Executive summary

- **Target accuracy:** 80.0%. **Verdict: NOT ACHIEVED** on the held-out driving test set.
- Selected pipeline: `v7_f0.50_h0.25_m40_c20` + `RBF_SVM_C10` (selected using emotion leave-one-session-out CV only; driving test frozen).
- Emotion CV accuracy: **61.4%** (balanced 60.0%); 95% CI accuracy [58.3%, 65.6%], balanced [57.3%, 63.7%].
- Driving test accuracy: **47.3%** (balanced 48.6%); 95% CI accuracy [42.3%, 51.2%], balanced [44.8%, 53.7%]; majority baseline 58.7%.
- 4-channel strict epochs (all four channels clean): 708 emotion (+1=395, -1=313); 2095 driving (CALM=866, STRESS=1229).
- 2-channel reference (same audited labels): emotion CV 58.9%; driving accuracy 53.7% (balanced 54.2%).
- Runtime: 135.4 s. No synthetic data; all-4-channel strict rule (same artifact thresholds as the 2-channel study).

## 2. Data audit and strict 4-channel coverage

Only sessions passing the same inclusion audit were considered. Every epoch had to have **all four channels (AF7, AF8, TP9, TP10) clean**; an epoch was rejected if any channel failed rail/NaN/flat/amplitude checks.

| Session | 4ch emotion valid/total (%) | 4ch CALM valid/total | 4ch STRESS valid/total |
|---|---:|---:|---:|
| Mansur | 113/192 (58.9%) | 170/351 (48.4%) | 206/347 (59.4%) |
| ailhakim | 94/192 (49.0%) | 121/347 (34.9%) | 250/347 (72.0%) |
| aiman | 0/192 (0.0%) | 0/347 (0.0%) | 0/461 (0.0%) |
| aliya | 87/192 (45.3%) | 56/404 (13.9%) | 98/347 (28.2%) |
| dhina | 26/192 (13.5%) | 56/347 (16.1%) | 55/347 (15.9%) |
| fatehbotakrotu | 67/192 (34.9%) | 203/347 (58.5%) | 231/347 (66.6%) |
| imranbetulmunshi | 0/192 (0.0%) | 0/347 (0.0%) | 0/347 (0.0%) |
| irdhina | 134/192 (69.8%) | 21/356 (5.9%) | 22/327 (6.7%) |
| jemansyahmadi | 0/192 (0.0%) | 0/327 (0.0%) | 0/347 (0.0%) |
| khadijah | 63/192 (32.8%) | 106/347 (30.5%) | 75/347 (21.6%) |
| mainmin | 2/192 (1.0%) | 5/347 (1.4%) | 56/470 (11.9%) |
| nadia | 2/192 (1.0%) | 0/347 (0.0%) | 0/327 (0.0%) |
| pojey | 10/192 (5.2%) | 2/347 (0.6%) | 17/347 (4.9%) |
| salsabila | 90/192 (46.9%) | 34/347 (9.8%) | 86/340 (25.3%) |
| syahmiwajdi_2 | 20/192 (10.4%) | 92/306 (30.1%) | 133/347 (38.3%) |

Sessions passing strict 4-channel >=70% valid and >=300 valid epochs in both driving conditions: **none**. The minimum sample of 12 participants is not met.

## 3. Pipeline and label mapping

- Channels: AF7, AF8, TP9, TP10 (4 channels); 256 Hz; 1-45 Hz band-pass + 50 Hz notch; 2 s epochs / 1 s step; trim 5 s; artifact thresholds identical to the 2-channel study; all four channels required clean per epoch.
- MFCC variants and candidate models are identical to `analysis/mfcc_study.py`.
- Emotion training labels: HAPPY=+1, CALM video=+1, FEAR=-1, SAD=-1. Driving test: CALM=+1, STRESS=-1. Driving data never used for training/tuning.

## 4. Emotion CV and driving test

- Unique sessions with >=1 valid emotion epoch: 12; emotion epochs: 708.

Top 10 candidates by emotion CV balanced accuracy:

| Feature variant | Model | Dim | CV accuracy | CV balanced acc | CV macro F1 |
|---|---|---:|---:|---:|---:|
| v7_f0.50_h0.25_m40_c20 | RBF_SVM_C10 | 160 | 61.4% | 60.0% | 0.599 |
| v7_f0.50_h0.25_m40_c20 | RBF_SVM_C1 | 160 | 59.5% | 58.9% | 0.589 |
| v7_f0.50_h0.25_m40_c20 | LR_C0.1 | 160 | 58.3% | 57.7% | 0.577 |
| v7_f0.50_h0.25_m40_c20 | LR_C1 | 160 | 57.8% | 57.0% | 0.570 |
| v7_f0.50_h0.25_m40_c20 | LinearSVM_C0.1 | 160 | 57.3% | 56.6% | 0.566 |
| v1_f0.50_h0.25_m26_c13 | RBF_SVM_C10 | 104 | 57.5% | 56.0% | 0.558 |
| v8_f1.00_h0.50_m40_c13 | LR_C0.1 | 104 | 56.1% | 55.5% | 0.555 |
| v5_f0.25_h0.125_m26_c13_mean | ExtraTrees300 | 52 | 58.2% | 55.2% | 0.534 |
| v8_f1.00_h0.50_m40_c13 | LR_C1 | 104 | 55.6% | 54.9% | 0.550 |
| v6_f0.25_h0.125_m26_c13_c0 | LinearSVM_C0.1 | 104 | 55.8% | 54.9% | 0.549 |

Selected by CV: **v7_f0.50_h0.25_m40_c20 + RBF_SVM_C10**.
- Emotion CV: accuracy **61.4%**, balanced **60.0%**, macro F1 0.599, ROC-AUC 0.619.
- Confusion matrix (true rows -1,+1; predicted cols -1,+1): [[149, 164], [109, 286]].
- Driving test: **47.3%** accuracy; balanced 48.6%; majority baseline 58.7%; macro F1 0.473; ROC-AUC 0.489.
- Driving confusion matrix (true rows -1 STRESS,+1 CALM; predicted cols -1,+1): [[500, 729], [376, 490]].

### Per-session driving metrics

| Session | n | accuracy | balanced acc | anxiety recall | positive recall |
|---|---:|---:|---:|---:|---:|
| Mansur | 376 | 45.5% | 45.9% | 41.3% | 50.6% |
| ailhakim | 371 | 56.3% | 61.6% | 46.4% | 76.9% |
| aliya | 154 | 36.4% | 44.6% | 14.3% | 75.0% |
| dhina | 111 | 48.6% | 48.7% | 50.9% | 46.4% |
| fatehbotakrotu | 434 | 47.9% | 48.1% | 45.9% | 50.2% |
| irdhina | 43 | 46.5% | 46.9% | 31.8% | 61.9% |
| khadijah | 181 | 48.1% | 45.3% | 29.3% | 61.3% |
| mainmin | 61 | 21.3% | 29.8% | 19.6% | 40.0% |
| pojey | 19 | 63.2% | 35.3% | 70.6% | 0.0% |
| salsabila | 120 | 36.7% | 50.5% | 18.6% | 82.4% |
| syahmiwajdi_2 | 225 | 51.6% | 49.1% | 62.4% | 35.9% |

## 5. Continuous score line charts

- `artifacts/mfcc_study_4ch/line_charts/line_chart_Mansur.png`
- `artifacts/mfcc_study_4ch/line_charts/line_chart_ailhakim.png`
- `artifacts/mfcc_study_4ch/line_charts/line_chart_aliya.png`
- `artifacts/mfcc_study_4ch/line_charts/line_chart_dhina.png`
- `artifacts/mfcc_study_4ch/line_charts/line_chart_fatehbotakrotu.png`
- `artifacts/mfcc_study_4ch/line_charts/line_chart_irdhina.png`
- `artifacts/mfcc_study_4ch/line_charts/line_chart_khadijah.png`
- `artifacts/mfcc_study_4ch/line_charts/line_chart_mainmin.png`
- `artifacts/mfcc_study_4ch/line_charts/line_chart_pojey.png`
- `artifacts/mfcc_study_4ch/line_charts/line_chart_salsabila.png`
- `artifacts/mfcc_study_4ch/line_charts/line_chart_syahmiwajdi_2.png`
- `artifacts/mfcc_study_4ch/line_charts/line_chart_all_sessions.png`

## 6. Comparison with 2-channel MFCC

| Setting | Emotion CV accuracy | Emotion CV balanced | Driving accuracy | Driving balanced |
|---|---:|---:|---:|---:|
| 2-channel AF8+TP9 | 58.9% | 58.9% | 53.7% | 54.2% |
| 4-channel strict (AF7+AF8+TP9+TP10) | 61.4% | 60.0% | 47.3% | 48.6% |

## 7. Failure analysis

The 4-channel strict pipeline reached **47.3%** accuracy on the driving test vs the 80.0% target and a 58.7% majority baseline.

- Random epoch 5-fold CV gave 80.4% vs grouped leave-one-session-out 61.4%. Overlapping 2 s epochs leak session-specific information under random splits.
- Strict all-4-channel cleanliness left only 708/2880 (24.6%) emotion epochs and 2095/10609 (19.7%) driving epochs. Only 12 sessions contributed emotion epochs (Mansur, ailhakim, aliya, dhina, fatehbotakrotu, irdhina, khadijah, mainmin, nadia, pojey, salsabila, syahmiwajdi_2) vs 15 audited sessions; zero sessions passed the strict 4-channel >=70% / >=300 s driving rule.
- Direct driving-label diagnostic with the same 4-channel MFCC features reached 54.8% accuracy (48.2% balanced) in LOSO vs 58.7% majority baseline.
- Dropping AF7/TP10 was advised because they are unreliable. Strict all-4-clean epochs are sparse and uneven across sessions/conditions (e.g. calm driving cleanliness is low); adding noisy channels reduces usable data rather than adding independent signal.
- The 4-channel strict result is therefore a transparency check, not a replacement for the pre-specified AF8+TP9 analysis; the minimum sample of 12 participants is still not met.

## 8. Reproducibility

- Run: `.venv\Scripts\python.exe analysis\mfcc_study_4ch.py`
- Outputs: `artifacts/mfcc_study_4ch/` and this report. Primary 2-channel results are unchanged in `reports/mfcc_study_report.md`.

