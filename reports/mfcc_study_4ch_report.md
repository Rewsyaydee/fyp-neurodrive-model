# NeuroDrive 4-Channel MFCC Comparison Report (AF7+AF8+TP9+TP10)

Generated: 2026-12-24T21:42:07

## 1. Executive summary

- **Target accuracy:** 80.0%. **Verdict: NOT ACHIEVED** on the held-out driving test set.
- Selected pipeline: `v3_f0.25_h0.125_m20_c13` + `ExtraTrees300` (selected using emotion leave-one-session-out CV only; driving test frozen).
- Emotion CV accuracy: **54.6%** (balanced 55.5%); 95% CI accuracy [48.7%, 66.1%], balanced [49.0%, 66.7%].
- Driving test accuracy: **59.0%** (balanced 56.3%); 95% CI accuracy [53.1%, 68.1%], balanced [50.5%, 61.9%]; majority baseline 60.1%.
- 4-channel strict epochs (all four channels clean): 306 emotion (+1=144, -1=162); 1486 driving (CALM=593, STRESS=893).
- 2-channel reference (same audited labels): emotion CV 59.9%; driving accuracy 55.1% (balanced 56.7%).
- Runtime: 67.7 s. No synthetic data; all-4-channel strict rule (same artifact thresholds as the 2-channel study).

## 2. Data audit and strict 4-channel coverage

Only sessions passing the same inclusion audit were considered. Every epoch had to have **all four channels (AF7, AF8, TP9, TP10) clean**; an epoch was rejected if any channel failed rail/NaN/flat/amplitude checks.

| Session | 4ch emotion valid/total (%) | 4ch CALM valid/total | 4ch STRESS valid/total |
|---|---:|---:|---:|
| Mansur | 113/192 (58.9%) | 170/351 (48.4%) | 206/347 (59.4%) |
| ailhakim | 94/192 (49.0%) | 121/347 (34.9%) | 250/347 (72.0%) |
| aiman | 0/192 (0.0%) | 0/347 (0.0%) | 0/461 (0.0%) |
| fatehbotakrotu | 67/192 (34.9%) | 203/347 (58.5%) | 231/347 (66.6%) |
| imranbetulmunshi | 0/192 (0.0%) | 0/347 (0.0%) | 0/347 (0.0%) |
| jemansyahmadi | 0/192 (0.0%) | 0/327 (0.0%) | 0/347 (0.0%) |
| mainmin | 2/192 (1.0%) | 5/347 (1.4%) | 56/470 (11.9%) |
| pojey | 10/192 (5.2%) | 2/347 (0.6%) | 17/347 (4.9%) |
| syahmiwajdi_2 | 20/192 (10.4%) | 92/306 (30.1%) | 133/347 (38.3%) |

Sessions passing strict 4-channel >=70% valid and >=300 valid epochs in both driving conditions: **none**. The minimum sample of 12 participants is not met.

## 3. Pipeline and label mapping

- Channels: AF7, AF8, TP9, TP10 (4 channels); 256 Hz; 1-45 Hz band-pass + 50 Hz notch; 2 s epochs / 1 s step; trim 5 s; artifact thresholds identical to the 2-channel study; all four channels required clean per epoch.
- MFCC variants and candidate models are identical to `analysis/mfcc_study.py`.
- Emotion training labels: HAPPY=+1, CALM video=+1, FEAR=-1, SAD=-1. Driving test: CALM=+1, STRESS=-1. Driving data never used for training/tuning.

## 4. Emotion CV and driving test

- Unique sessions with >=1 valid emotion epoch: 6; emotion epochs: 306.

Top 10 candidates by emotion CV balanced accuracy:

| Feature variant | Model | Dim | CV accuracy | CV balanced acc | CV macro F1 |
|---|---|---:|---:|---:|---:|
| v3_f0.25_h0.125_m20_c13 | ExtraTrees300 | 104 | 54.6% | 55.5% | 0.539 |
| v1_f0.50_h0.25_m26_c13 | RBF_SVM_C1 | 104 | 53.3% | 54.4% | 0.520 |
| v5_f0.25_h0.125_m26_c13_mean | ExtraTrees300 | 52 | 52.9% | 54.1% | 0.517 |
| v5_f0.25_h0.125_m26_c13_mean | RBF_SVM_C10 | 52 | 52.6% | 53.5% | 0.518 |
| v7_f0.50_h0.25_m40_c20 | ExtraTrees300 | 160 | 52.0% | 52.6% | 0.516 |
| v3_f0.25_h0.125_m20_c13 | RBF_SVM_C10 | 104 | 51.6% | 52.4% | 0.512 |
| v3_f0.25_h0.125_m20_c13 | LR_C0.1 | 104 | 51.3% | 52.4% | 0.502 |
| v1_f0.50_h0.25_m26_c13 | RBF_SVM_C10 | 104 | 51.3% | 52.3% | 0.503 |
| v4_f0.25_h0.125_m40_c13 | LinearSVM_C0.1 | 104 | 51.3% | 52.3% | 0.504 |
| v3_f0.25_h0.125_m20_c13 | RBF_SVM_C1 | 104 | 51.0% | 52.2% | 0.494 |

Selected by CV: **v3_f0.25_h0.125_m20_c13 + ExtraTrees300**.
- Emotion CV: accuracy **54.6%**, balanced **55.5%**, macro F1 0.539, ROC-AUC 0.546.
- Confusion matrix (true rows -1,+1; predicted cols -1,+1): [[65, 97], [42, 102]].
- Driving test: **59.0%** accuracy; balanced 56.3%; majority baseline 60.1%; macro F1 0.563; ROC-AUC 0.604.
- Driving confusion matrix (true rows -1 STRESS,+1 CALM; predicted cols -1,+1): [[620, 273], [337, 256]].

### Per-session driving metrics

| Session | n | accuracy | balanced acc | anxiety recall | positive recall |
|---|---:|---:|---:|---:|---:|
| Mansur | 376 | 54.0% | 53.2% | 61.2% | 45.3% |
| ailhakim | 371 | 72.2% | 64.9% | 86.0% | 43.8% |
| fatehbotakrotu | 434 | 55.8% | 55.1% | 64.9% | 45.3% |
| mainmin | 61 | 55.7% | 57.7% | 55.4% | 60.0% |
| pojey | 19 | 78.9% | 44.1% | 88.2% | 0.0% |
| syahmiwajdi_2 | 225 | 50.7% | 48.1% | 62.4% | 33.7% |

## 5. Continuous score line charts

- `artifacts/mfcc_study_4ch/line_charts/line_chart_Mansur.png`
- `artifacts/mfcc_study_4ch/line_charts/line_chart_ailhakim.png`
- `artifacts/mfcc_study_4ch/line_charts/line_chart_fatehbotakrotu.png`
- `artifacts/mfcc_study_4ch/line_charts/line_chart_mainmin.png`
- `artifacts/mfcc_study_4ch/line_charts/line_chart_pojey.png`
- `artifacts/mfcc_study_4ch/line_charts/line_chart_syahmiwajdi_2.png`
- `artifacts/mfcc_study_4ch/line_charts/line_chart_all_sessions.png`

## 6. Comparison with 2-channel MFCC

| Setting | Emotion CV accuracy | Emotion CV balanced | Driving accuracy | Driving balanced |
|---|---:|---:|---:|---:|
| 2-channel AF8+TP9 | 59.9% | 60.0% | 55.1% | 56.7% |
| 4-channel strict (AF7+AF8+TP9+TP10) | 54.6% | 55.5% | 59.0% | 56.3% |

## 7. Failure analysis

The 4-channel strict pipeline reached **59.0%** accuracy on the driving test vs the 80.0% target and a 60.1% majority baseline.

- Random epoch 5-fold CV gave 76.5% vs grouped leave-one-session-out 54.6%. Overlapping 2 s epochs leak session-specific information under random splits.
- Strict all-4-channel cleanliness left only 306/1728 (17.7%) emotion epochs and 1486/6426 (23.1%) driving epochs. Only 6 sessions contributed emotion epochs (Mansur, ailhakim, fatehbotakrotu, mainmin, pojey, syahmiwajdi_2) vs 9 audited sessions; zero sessions passed the strict 4-channel >=70% / >=300 s driving rule.
- Direct driving-label diagnostic with the same 4-channel MFCC features reached 60.8% accuracy (54.0% balanced) in LOSO vs 60.1% majority baseline.
- Dropping AF7/TP10 was advised because they are unreliable. Strict all-4-clean epochs are sparse and uneven across sessions/conditions (e.g. calm driving cleanliness is low); adding noisy channels reduces usable data rather than adding independent signal.
- The 4-channel strict result is therefore a transparency check, not a replacement for the pre-specified AF8+TP9 analysis; the minimum sample of 12 participants is still not met.

## 8. Reproducibility

- Run: `.venv\Scripts\python.exe analysis\mfcc_study_4ch.py`
- Outputs: `artifacts/mfcc_study_4ch/` and this report. Primary 2-channel results are unchanged in `reports/mfcc_study_report.md`.

