# NeuroDrive qEEG Band-Power Study Report

Generated: 2026-12-29T10:48:01

Matched **AF8 + TP9** qEEG band-power comparison to the MFCC and wavelet experiments. This is an exploratory 2-channel baseline using the identical sessions, epochs, labels, splits and candidate models. It is **not** the pre-registered 4-channel primary model.

## 1. Objective and protocol

- Target accuracy: **80%** on the frozen driving test (reported honestly; no tuning on driving data).
- Emotion training labels: HAPPY=+1, CALM video=+1, FEAR=-1, SAD=-1.
- Frozen driving test: CALM=+1, STRESS=-1; never used for feature selection or tuning.
- Channels: AF8, TP9 only; 1-45 Hz band-pass + 50 Hz notch; 2 s epochs / 1 s step; trim 5 s; identical artifact thresholds.
- Feature families: relative band power (delta/theta/alpha/beta/gamma), log absolute band power, and theta/beta + alpha/theta ratios per channel.
- Validation: leave-one-session-out CV on emotion epochs; selected model refit on all emotion epochs and evaluated once on driving segments.
- Questionnaires are not used as features or labels.

## 2. Data audit and inclusion

- Included sessions: **15** (Mansur, ailhakim, aiman, aliya, dhina, fatehbotakrotu, imranbetulmunshi, irdhina, jemansyahmadi, khadijah, mainmin, nadia, pojey, salsabila, syahmiwajdi_2).
- Complete-questionnaire sessions in included set: **13**.
- Valid emotion epochs: **2376** (+1=1200, -1=1176).
- Valid driving epochs: **8740** (+1=4148, -1=4592).

| Session | Included | Exclusion reason | Overrides |
|---|---|---|---:|
| Mansur | yes |  | 1 |
| ailhakim | yes |  | 0 |
| aiman | yes |  | 1 |
| aliya | yes |  | 0 |
| dhina | yes |  | 0 |
| fatehbotakrotu | yes |  | 0 |
| imranbetulmunshi | yes |  | 0 |
| irdhina | yes |  | 0 |
| jemansyahmadi | yes |  | 1 |
| khadijah | yes |  | 0 |
| mainmin | yes |  | 0 |
| nadia | yes |  | 1 |
| pojey | yes |  | 1 |
| salsabila | yes |  | 0 |
| syahmiwajdi_2 | yes |  | 1 |
| 350petang | no | emotion stage too short: HAPPY,CALM,FEAR,SAD; no usable CALM driving segment; no usable STRESS driving segment | 0 |
| 3petang | no | emotion stage too short: HAPPY,CALM,FEAR,SAD; no usable CALM driving segment; no usable STRESS driving segment | 0 |
| SESSION_20261225_031223 | no | emotion stage too short: HAPPY,CALM,FEAR,SAD; no usable CALM driving segment; no usable STRESS driving segment | 0 |
| VideoDemonstration | no | emotion stage too short: HAPPY,CALM,FEAR,SAD; no usable CALM driving segment; no usable STRESS driving segment | 0 |
| VideoDemonstration_2 | no | emotion stage too short: HAPPY,CALM,FEAR,SAD; no usable CALM driving segment; no usable STRESS driving segment | 0 |
| amoi | no | emotion stage too short: HAPPY,CALM,FEAR,SAD; no usable CALM driving segment; no usable STRESS driving segment | 0 |
| chdckbatter | no | emotion stage too short: HAPPY,CALM,FEAR,SAD; no usable CALM driving segment; no usable STRESS driving segment | 0 |
| cureoliviarodrigo | no | no usable CALM driving segment; no usable STRESS driving segment | 1 |
| demo | no | emotion stage too short: CALM,FEAR,SAD; no usable CALM driving segment | 1 |
| donaazriterbangchinese | no | emotion stage too short: HAPPY,CALM,FEAR,SAD; no usable CALM driving segment; no usable STRESS driving segment | 0 |
| fatehbotak | no | emotion stage too short: HAPPY,CALM,FEAR,SAD; no usable CALM driving segment; no usable STRESS driving segment | 0 |
| furqanazman | no | emotion stage too short: HAPPY,CALM,FEAR,SAD; no usable CALM driving segment; no usable STRESS driving segment | 1 |
| huihui | no | emotion stage too short: CALM,FEAR,SAD; no usable CALM driving segment; no usable STRESS driving segment | 2 |
| husni | no | emotion stage too short: HAPPY,CALM,FEAR,SAD; no usable STRESS driving segment | 0 |
| imran | no | emotion stage too short: HAPPY,CALM,FEAR,SAD; no usable CALM driving segment; no usable STRESS driving segment | 0 |
| imranbetul | no | emotion stage too short: CALM,FEAR,SAD; no usable CALM driving segment; no usable STRESS driving segment | 0 |
| imranmunshi | no | emotion stage too short: HAPPY,CALM,FEAR,SAD; no usable CALM driving segment; no usable STRESS driving segment | 0 |
| irdhina2 | no | emotion stage too short: HAPPY,CALM,FEAR,SAD; no usable CALM driving segment; no usable STRESS driving segment | 0 |
| irdhina_2 | no | emotion stage too short: HAPPY,CALM,FEAR,SAD; no usable CALM driving segment; no usable STRESS driving segment | 0 |
| kelassyaryarwani | no | emotion stage too short: HAPPY,CALM,FEAR,SAD; no usable CALM driving segment; no usable STRESS driving segment | 0 |
| kuangsong | no | emotion stage too short: HAPPY,CALM,FEAR,SAD; no usable CALM driving segment; no usable STRESS driving segment | 0 |
| samsul | no | no raw EEG file; emotion stage too short: HAPPY,CALM,FEAR,SAD; no usable CALM driving segment; no usable STRESS driving segment | 0 |
| syahmiwajdi | no | emotion stage too short: HAPPY,CALM,FEAR,SAD; no usable CALM driving segment; no usable STRESS driving segment | 0 |
| syukrina | no | emotion stage too short: HAPPY,CALM,FEAR,SAD; no usable CALM driving segment; no usable STRESS driving segment | 0 |
| teeeesssstingggggg | no | emotion stage too short: HAPPY,CALM,FEAR,SAD; no usable CALM driving segment; no usable STRESS driving segment | 0 |
| test_no_car | no | no usable CALM driving segment; no usable STRESS driving segment | 0 |
| test_remove | no | emotion stage too short: HAPPY,CALM,FEAR,SAD; no usable CALM driving segment; no usable STRESS driving segment | 0 |
| testinggggggghhhh | no | emotion stage too short: HAPPY,CALM,FEAR,SAD; no usable CALM driving segment; no usable STRESS driving segment | 0 |
| testingnaksikirinshotr | no | emotion stage too short: CALM,FEAR,SAD; no usable CALM driving segment; no usable STRESS driving segment | 0 |
| testremoveee | no | emotion stage too short: HAPPY,CALM,FEAR,SAD; no usable CALM driving segment; no usable STRESS driving segment | 0 |
| tttttttt | no | emotion stage too short: HAPPY,CALM,FEAR,SAD; no usable CALM driving segment; no usable STRESS driving segment | 0 |
| vdieodemlo | no | emotion stage too short: HAPPY,CALM,FEAR,SAD | 0 |

## 3. Per-session valid epochs

| Session | Emotion valid/total | Driving valid/total |
|---|---:|---:|
| Mansur | 161/192 | 593/698 |
| ailhakim | 185/192 | 646/694 |
| aiman | 186/192 | 684/808 |
| aliya | 176/192 | 679/751 |
| dhina | 190/192 | 675/694 |
| fatehbotakrotu | 188/192 | 644/694 |
| imranbetulmunshi | 99/192 | 314/694 |
| irdhina | 192/192 | 393/683 |
| jemansyahmadi | 73/192 | 572/674 |
| khadijah | 166/192 | 616/694 |
| mainmin | 155/192 | 769/817 |
| nadia | 189/192 | 638/674 |
| pojey | 169/192 | 675/694 |
| salsabila | 123/192 | 240/687 |
| syahmiwajdi_2 | 124/192 | 602/653 |

## 4. Emotion training and model selection

Top 10 candidates by emotion leave-one-session-out balanced accuracy:

| Feature variant | Model | Dim | CV accuracy | CV balanced acc | CV macro F1 |
|---|---|---:|---:|---:|---:|
| bp_log | RBF_SVM_C1 | 10 | 61.2% | 61.1% | 0.610 |
| bp_full | RBF_SVM_C1 | 24 | 61.1% | 61.0% | 0.609 |
| bp_log_ratios | ExtraTrees300 | 14 | 60.8% | 60.7% | 0.606 |
| bp_log_ratios | RBF_SVM_C1 | 14 | 60.6% | 60.5% | 0.604 |
| bp_log | ExtraTrees300 | 10 | 60.4% | 60.4% | 0.603 |
| bp_full | ExtraTrees300 | 24 | 60.1% | 60.0% | 0.599 |
| bp_full | RBF_SVM_C10 | 24 | 58.9% | 58.8% | 0.588 |
| bp_log_ratios | RBF_SVM_C10 | 14 | 58.8% | 58.8% | 0.587 |
| bp_log | RBF_SVM_C10 | 10 | 58.7% | 58.6% | 0.586 |
| bp_log_ratios | LR_C0.1 | 14 | 56.3% | 56.3% | 0.563 |

Selected by emotion CV only: **bp_log + RBF_SVM_C1**.

- Emotion CV accuracy: **61.2%**; balanced accuracy **61.1%**; macro F1 0.610; ROC-AUC 0.639.
- 95% session-bootstrap CI: accuracy [56.5%, 66.2%], balanced accuracy [56.4%, 66.2%].
- Majority baseline accuracy: 50.5%.

## 5. Frozen driving test

- **Accuracy: 53.5%** (target 80.0%); balanced accuracy **54.0%**.
- 95% session-cluster bootstrap CI: accuracy [49.9%, 58.0%], balanced accuracy [50.5%, 58.1%].
- Majority-class baseline accuracy: 52.5%; macro F1: 0.533; ROC-AUC: 0.554.
- Confusion matrix (true rows -1 STRESS, +1 CALM; predicted cols -1, +1): [[2076, 2516], [1547, 2601]].

| Session | n | accuracy | balanced acc | anxiety recall | positive recall |
|---|---:|---:|---:|---:|---:|
| Mansur | 593 | 51.9% | 52.1% | 33.8% | 70.4% |
| ailhakim | 646 | 73.2% | 72.7% | 81.3% | 64.0% |
| aiman | 684 | 42.4% | 44.9% | 29.3% | 60.4% |
| aliya | 679 | 45.5% | 44.7% | 26.2% | 63.1% |
| dhina | 675 | 61.2% | 61.4% | 51.0% | 71.7% |
| fatehbotakrotu | 644 | 48.6% | 49.0% | 26.2% | 71.8% |
| imranbetulmunshi | 314 | 54.8% | 47.3% | 80.7% | 13.9% |
| irdhina | 393 | 51.1% | 48.8% | 74.8% | 22.9% |
| jemansyahmadi | 572 | 51.9% | 52.0% | 31.7% | 72.3% |
| khadijah | 616 | 58.8% | 59.8% | 90.9% | 28.6% |
| mainmin | 769 | 49.9% | 52.1% | 39.7% | 64.6% |
| nadia | 638 | 51.9% | 51.6% | 35.1% | 68.0% |
| pojey | 675 | 52.1% | 52.9% | 20.0% | 85.8% |
| salsabila | 240 | 62.1% | 60.5% | 73.9% | 47.2% |
| syahmiwajdi_2 | 602 | 53.7% | 55.5% | 30.7% | 80.3% |

## 6. Sensitivity analyses

- **complete_questionnaire_sessions_only**: n_train_epochs 2122, n_test_epochs 7657, accuracy 53.6%, balanced_accuracy 54.0%
- **driving_trim_0s**: n_test_epochs 8967, accuracy 53.5%, balanced_accuracy 53.9%
- **driving_trim_30s**: n_test_epochs 7517, accuracy 53.5%, balanced_accuracy 54.1%

## 7. Diagnostics and failure analysis

- Random epoch 5-fold CV gave 69.2%, while grouped leave-one-session-out CV gave 61.2%. Overlapping 2 s epochs leak session information under random splits; grouped validation is honest.
- Even a supervised diagnostic trained directly on driving labels (not the requested emotion-trained model) reached only 51.9% accuracy (51.7% balanced) in leave-one-session-out CV with these qEEG features, vs 52.5% majority baseline.
- Signal quality: 82.5% of possible emotion epochs and 82.4% of possible driving epochs passed the two-channel artifact checks; only 15 sessions are included (minimum complete-questionnaire sample 12 not met); overrides: Mansur, aiman, jemansyahmadi, nadia, pojey, syahmiwajdi_2.
- Emotion-video labels (happy/calm vs fear/sad) and driving labels (calm vs stress) are different constructs/domains; qEEG band power cannot fix that mismatch.
- AF8+TP9 only; no spatial filtering/ICA. Strong 50 Hz line noise and clipped segments remove usable epochs even after band-pass/notch filtering.

## 8. Continuous score line charts

- `artifacts/qeeg_study/line_charts/line_chart_Mansur.png`
- `artifacts/qeeg_study/line_charts/line_chart_ailhakim.png`
- `artifacts/qeeg_study/line_charts/line_chart_aiman.png`
- `artifacts/qeeg_study/line_charts/line_chart_aliya.png`
- `artifacts/qeeg_study/line_charts/line_chart_dhina.png`
- `artifacts/qeeg_study/line_charts/line_chart_fatehbotakrotu.png`
- `artifacts/qeeg_study/line_charts/line_chart_imranbetulmunshi.png`
- `artifacts/qeeg_study/line_charts/line_chart_irdhina.png`
- `artifacts/qeeg_study/line_charts/line_chart_jemansyahmadi.png`
- `artifacts/qeeg_study/line_charts/line_chart_khadijah.png`
- `artifacts/qeeg_study/line_charts/line_chart_mainmin.png`
- `artifacts/qeeg_study/line_charts/line_chart_nadia.png`
- `artifacts/qeeg_study/line_charts/line_chart_pojey.png`
- `artifacts/qeeg_study/line_charts/line_chart_salsabila.png`
- `artifacts/qeeg_study/line_charts/line_chart_syahmiwajdi_2.png`
- `artifacts/qeeg_study/line_charts/line_chart_all_sessions.png`

## 9. Limitations

- This is a matched 2-channel exploratory qEEG baseline, not the pre-registered 4-channel primary model. Strict 4-channel eligibility is reported separately.
- AF8/TP9 only; no spatial filtering or ICA. The minimum complete-questionnaire sample (12) is not yet met. Adjacent 2 s epochs overlap by 1 s; grouped session validation is used.
- Emotion-video valence and driving stress are different constructs/domains; low accuracy may reflect that mismatch as well as signal quality.

## 10. Reproducibility

- Run: `.venv\Scripts\python.exe analysis\qeeg_study.py`
- Shared preprocessing/evaluation: `analysis/mfcc_study.py`; this script: `analysis/qeeg_study.py`.
- Runtime: 244.1 s. Outputs: `artifacts/qeeg_study/` and this report.

