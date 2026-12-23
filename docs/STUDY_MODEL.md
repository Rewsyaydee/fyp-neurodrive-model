# NeuroDrive Study Model

Pre-registered analysis for the FYP2 study: classify **calm vs stress driving**
from 4-channel EEG, with self-report as the manipulation check. The plan lives
in `study/09_analysis_plan.md`; this document explains the implementation.

> The model predicts the experimental **condition** (calm vs stress), not a
> clinical diagnosis. The live `anxiety` score is a qEEG heuristic and is
> never used as a target or a feature.

## What "great" means here

- The validation unit is the **participant** (leave-one-subject-out), not the
  epoch. Random epoch splits leak participant-specific information.
- The primary model is the pre-registered L2 logistic regression on 29 EEG
  features. With 15-20 participants this is the defensible choice; deep
  learning is not part of the pre-registered pipeline.
- A balanced accuracy above chance with a 95% CI excluding 0.50 and a
  significant block-swap permutation test is a good result. Very high accuracy
  (e.g. > 0.95) from a small sample should prompt a leakage check.
- If the manipulation check fails (stress does not raise self-reported anxiety
  or arousal), results are interpreted as **task/demand discrimination**, not
  anxiety detection.

## 1. Prerequisites

- Sessions labelled **Ready** in the review dashboard:
  - CALM and STRESS segments each >= 5 minutes
  - >= 70% valid 2-s epochs and >= 5 minutes analysable per condition
  - required post-calm and post-stress STAI-6 + SAM completed
  - no unclosed session/segment markers
- Target sample: 15 participants (minimum 12 with both conditions valid) per
  `study/09_analysis_plan.md`. Fewer than 12 -> results are descriptive only
  and flagged `below_minimum_sample`.

## 2. Export the frozen dataset

From the review dashboard: **Study pipeline -> Export training dataset**.
Or headless:

```powershell
.venv\Scripts\python.exe analysis\export_study_dataset.py
```

Outputs in `data/processed/study_v1/`:

| File | Contents |
| --- | --- |
| `dataset.csv` | One row per 2-s epoch (1-s step): `participant_alias`, `condition_order`, `segment_id`, `condition`, `label_2class`, `label_3class`, epoch and segment times, quality/artifact fields, and the 29 pre-specified features |
| `questionnaires.csv` | Flattened scored questionnaires per participant and timepoint, including pre-session Form A fields, timing metadata (`status`, `source`, `administered_at_iso`, `skip_reason`), and optional open-text fields; the `ssq_total`/`ssq_any_flag` columns are the short simulator-discomfort checklist, not the full SSQ |
| `driving_metrics.csv` | G29-based metrics per participant and condition (steering reversal rate, throttle/brake SD, event counts, coverage) |
| `manifest.json` | SHA-256 of each file, row counts, label counts, per-condition valid epochs, exclusions, settings |
| `per_session/<alias>_features.csv` | Raw per-session epoch output |

Epoch extraction (`analysis/build_features.py`):
- labels come from `data/labels/<session>.json` segments (fallback: markers)
- 1-45 Hz band-pass, 50 Hz notch; trim 30 s at each segment end
- 2-s epochs, 1-s step
- artifact checks: peak-to-peak > 100 µV on the **filtered** epoch; rail
  fraction > 5%, SD < 0.5 µV, and NaNs on the **raw** epoch (raw rail such as
  1450 µV is not hidden by filtering)
- 29 primary features: 20 relative band powers + 8 theta/beta & alpha/theta
  ratios + frontal alpha asymmetry (`faa`)
- `label_2class` = CALM/STRESS; `label_3class` = CALM / STRESS_MODERATE (first
  60 s of stress) / STRESS_HIGH (rest of stress)
- `artifact_scale` option (`--artifact-scale 0.8` / `1.2`) supports the
  pre-registered artifact-threshold sensitivity analysis (re-export separately)

The export uses aliases only; raw participant names never appear in the files.

## 3. Run the analysis

From the review dashboard: **Study pipeline -> Run study analysis**.
Or headless:

```powershell
.venv\Scripts\python.exe analysis\manipulation_check.py
.venv\Scripts\python.exe analysis\train_study_model.py
```

Useful flags:
- `--permutations N` (default 1000) and `--no-permutation`
- `--bootstrap N` (default 1000)
- `--no-rf` (skip the random forest sensitivity model)
- `--n-jobs N` (parallel permutations; default from `config/study_model.json`)
- `--dataset`, `--questionnaires`, `--driving`, `--out`, `--config`, `--seed`

Runtime warning: the 1,000-permutation test reruns the complete LOSO pipeline
(including inner tuning) for every permutation. Use a smaller count for a draft
run, and the full 1,000 for the final result reported in the paper.

Outputs in `artifacts/models/study_v1/`:

```text
metrics.json                  all results (primary, secondary, sensitivity, exclusions)
manipulation_check.json/.md   H1 results
run_manifest.json             git commit, package versions, dataset hash, seeds, runtime
config_snapshot.json          exact config used
oof_predictions.csv           participant, true label, stress probability
per_participant.csv           per-participant LOSO metrics
fold_metrics.csv              held-out participant, counts, chosen C
model_primary.pkl             final primary pipeline (interpretation/deployment aid)
fig_manipulation_check.png
fig_confusion_matrix.png
fig_roc_curve.png
fig_per_participant.png
fig_coefficients.png
```

## 4. Analysis pipeline

Configuration: `config/study_model.json`.

### Exclusions (pre-registered)
Per participant and condition: valid epochs / total epochs >= 70% and
valid epochs x 1 s >= 300 s. The primary analysis requires both CALM and STRESS
valid. `metrics.json -> dataset.exclusions` lists every participant and reason.

### Manipulation check (H1)
Paired post-stress vs post-calm tests for STAI-6 raw, SAM arousal and SAM
valence (primary family, BH-FDR), plus NASA-TLX, stress rating and demand
rating for support. Paired t-test when Shapiro-Wilk p > 0.05, otherwise
Wilcoxon; Cohen's dz and rank-biserial effect sizes; order-stratified
descriptive check. `manipulation_supported` requires the expected direction for
all three primary measures and FDR p < 0.05 for STAI-6 and arousal.

### Primary model (H2)
- L2 logistic regression, `class_weight="balanced"`, 29 features.
- Median imputation + standardisation fit inside each training fold only.
- Outer loop: leave-one-subject-out.
- Inner loop: 5-fold GroupKFold by participant tunes `C` from
  `[0.001, 0.01, 0.1, 1.0, 10.0, 100.0]` by balanced accuracy.
- Threshold fixed at 0.50.
- Primary metric: pooled out-of-fold **balanced accuracy**.
- Secondary: macro F1, AUROC, sensitivity, specificity, Brier, confusion matrix,
  per-participant metrics.
- **95% CI**: participant-level cluster bootstrap (1,000 resamples, seed 42).
- **Permutation test**: 1,000 permutations; within each participant the CALM and
  STRESS blocks are swapped at random; the full LOSO + inner tuning pipeline is
  rerun; p = (1 + #>=observed) / (1 + 1,000).
- **Baselines**: majority class; logistic regression on theta/beta +
  alpha/theta only (8 ratios).

### Secondary analyses
- **3-class demand model (H3)**: multinomial logistic regression on
  CALM / STRESS_MODERATE / STRESS_HIGH, same LOSO and inner tuning; macro F1 is
  the primary secondary metric; chance = 1/3.
- **Personalisation (H4)**: for each participant, the first 30% of each
  condition (chronological, minimum 30 calibration epochs per condition) is
  used to fit an individual pipeline; tested on the remaining 70% and compared
  with the LOSO predictions on the same epochs. This is a within-subject
  calibration analysis, not independent validation.
- **Random forest sensitivity**: 500 trees, balanced class weights, tuned max
  depth (None/5/10), same LOSO. Logistic regression remains primary.
- **Sensitivity analyses**: approximate 60-s trim, per-participant feature
  standardisation, exclude high SSQ (total >= 10 or any flagged item),
  order-stratified metrics. Artifact ±20% requires separate exports with
  `--artifact-scale 0.8` and `1.2`; the result file records this as not
  computed by default.
- **H5 driving correlations (exploratory)**: stress − calm changes for STAI-6
  and SAM arousal vs G29-based metrics (steering reversal rate, throttle/brake
  SD, hard-brake / steering / throttle-drop counts); Spearman rho, bootstrap
  95% CI, BH-FDR within each anxiety family. Speed, lane position and
  collisions are not available from CCD 2.0; these are input-based metrics.

## 5. Reading the results

- `primary.metrics.balanced_accuracy` + `primary.bootstrap_ci` +
  `primary.permutation.p_value` are the headline numbers.
- Check `dataset.below_minimum_sample` and `dataset.exclusions` before making
  claims.
- `manipulation_check.interpretation.note` must support anxiety interpretation;
  otherwise describe the classifier as task/demand discrimination.
- Report per-participant results and the confusion matrix; do not report only
  the best metric.
- Report the sensitivity analyses honestly, including any that change the
  conclusion.
- The exported dataset, config snapshot, git commit and manifest hashes allow
  the analysis to be reproduced from the frozen, de-identified data.

## 6. What must not be done

- Do not train on the live `data/raw/*_features.csv` `anxiety` column, and do
  not use it as a feature or label (target leakage; flagged in
  `reports/data_quality_report.md`).
- Do not use random epoch splits; always group by participant (LOSO / GroupKFold).
- Do not tune, impute, scale or select features using the held-out participant.
- Do not use the legacy `archive/legacy/train_anxiety_model.py`, legacy
  `models/anxiety_rf.pkl`, or `data/sessions.db` / old CSVs for study results.
- Do not use deep learning as the headline model with 15-20 participants; if
  tried later, report it as exploratory under LOSO.
- Do not treat the 3-class labels as clinical anxiety severity; they are demand
  levels.
