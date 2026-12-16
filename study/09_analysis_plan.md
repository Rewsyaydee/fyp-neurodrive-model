# Pre-registered Analysis Plan

**Study:** NeuroDrive — EEG-based driver anxiety monitoring in a driving simulator
**Ethics approval:** `[ETHICS APPROVAL NO.]`
**Plan version:** `[VERSION]`  **Frozen on:** `[DATE]`
**Pre-registration:** `[PRE-REGISTRATION LINK]` (to be time-stamped before data collection)
**Analysis code:** `[REPOSITORY / COMMIT]`

> **Status:** This plan is written before data collection. No results are
> reported here. Once frozen, changes are allowed only as documented deviations
> with a reason and date. The plan uses simulated driving and consumer EEG; it
> does not test a clinical diagnostic.

## 1. Design and sample

- **Design:** within-subject, counterbalanced, two conditions — calm driving and
  more demanding ("stress") driving — in a fixed simulator rig.
- **Sample:** 15 participants targeted; **12 complete participants minimum** for
  the primary analysis. Participants are adults aged 18–60 with a valid full
  driving licence (≥ 1 year).
- **Counterbalancing:** condition order alternates across schedule slots
  (`Calm→Stress` / `Stress→Calm`). The main schedule has 8 `Calm→Stress` and 7
  `Stress→Calm` slots; order is recorded and examined as a covariate/sensitivity
  analysis.
- **Session:** about 37 minutes of participation within a 45-minute slot:
  consent and setup, 2-minute eyes-open + 2-minute eyes-closed baseline, 2-minute
  practice, 6-minute calm drive, 6-minute stress drive (1-minute warm-up + 5-minute
  high demand), questionnaires, and debrief.
- **Recruitment stopping:** recruit until 15 complete sessions or the end of the
  testing period, whichever comes first. Do not stop early because of observed
  model performance; safety stops and withdrawals are documented separately.
- **No formal power analysis is claimed.** The sample size is feasibility-driven
  for an FYP. Results will emphasise effect sizes and 95% confidence intervals.

## 2. Research questions and hypotheses

| ID | Question | Hypothesis / decision rule |
|---|---|---|
| H1 | Did the stress condition induce higher self-reported anxiety and arousal than the calm condition? | Stress > calm for STAI-6 and SAM arousal; stress < calm for SAM valence. Manipulation check must support the interpretation. |
| H2 | Can EEG features classify calm vs stress driving? | LOSO balanced accuracy > 0.50, with 95% CI excluding 0.50; supported by AUROC and macro F1. |
| H3 | Can EEG features distinguish three demand levels (calm, moderate stress, high stress)? | LOSO macro F1 > 1/3 and balanced accuracy > 1/3; reported as a secondary, demand-level analysis. |
| H4 | Does participant-specific calibration improve classification? | Personalised balanced accuracy > LOSO balanced accuracy on the same held-out epochs; report the difference with a 95% CI. |
| H5 | Is anxiety associated with driving-performance changes? | Higher anxiety change (stress − calm) is associated with worse performance change (e.g. greater lane variability); exploratory. |

H2 is the primary hypothesis. H3–H5 are secondary/exploratory and are not used to
rescue a failed primary result.

## 3. Measures and endpoints

| Domain | Measure | Role |
|---|---|---|
| State anxiety | STAI-6 (6 items, 1–4; reverse items 1, 4, 5; raw 6–24; optional 20–80) | Manipulation check; covariate |
| Affect | SAM valence and arousal (1–9 each) | Manipulation check |
| Workload | NASA-TLX six subscales (0–100), raw TLX mean | Supporting manipulation/condition check |
| Simulator sickness | SSQ-style 10-item checklist (0–3 each; total 0–30) | Safety and quality covariate |
| Stress rating | Post-condition 0–10 | Supporting manipulation check |
| EEG | 4 channels (AF7, AF8, TP9, TP10), 2-s epochs | Primary model input |
| Driving | Simulator telemetry, or G29 inputs if telemetry unavailable | Secondary correlation |

**Primary endpoint:** balanced accuracy of the 2-class calm-vs-stress classifier
under leave-one-subject-out (LOSO) cross-validation.
**Secondary endpoints:** macro F1, AUROC, sensitivity, specificity, and the
manipulation-check effects. Three-class and personalisation results are
secondary.

## 4. EEG preprocessing and feature extraction

All parameters are stored in a versioned configuration file; the same pipeline
is applied to every participant. No test participant is used to fit filters,
scalers, feature selection, or thresholds.

1. **Load and verify:** four EEG channels, actual sampling rate, channel order,
   and units (µV). Confirm `SYNC` and condition markers.
2. **Filter:** zero-phase band-pass **1–45 Hz**; notch at **50 Hz** and
   harmonics (Malaysia mains). If the actual hardware band limit is lower,
   record it and adjust the upper band before data collection.
3. **Segment:** remove the first and last 30 s of each drive. Split the remaining
   signal into **2-s epochs with 1-s step (50% overlap)**.
4. **Artifact rejection:** reject an epoch if any channel:
   - exceeds **±100 µV** peak-to-peak, or
   - has a standard deviation **< 0.5 µV** (flatline), or
   - is flat for more than 50% of samples.
   Record `artifact_flag` and `bad_channels`. Optional ASR is a sensitivity
   analysis only, not the primary pipeline.
5. **Power spectra:** Welch PSD per epoch and channel (Hann window; 50% overlap;
   frequency resolution recorded). Extract absolute and relative power in:
   - delta 1–4 Hz
   - theta 4–8 Hz
   - alpha 8–13 Hz
   - beta 13–30 Hz
   - gamma 30–45 Hz
6. **Primary feature set (pre-specified, 29 features):**
   - relative band power for 5 bands × 4 channels = 20 features;
   - theta/beta and alpha/theta ratios × 4 channels = 8 features;
   - frontal alpha asymmetry = `ln(alpha_AF8) − ln(alpha_AF7)` = 1 feature.
   Absolute powers are retained for descriptive tables but are **not** primary
   model inputs. Log-transform ratios/asymmetry if skewed; fit transformations
   on training folds only.
7. **Labels:** `label_2class` = `CALM` / `STRESS` from the condition. For H3,
   `label_3class` = `CALM`, `STRESS_MODERATE` (first minute of stress), or
   `STRESS_HIGH` (remaining 5 minutes). The 3-class label is a **demand-level**
   label, not a clinical severity rating.
8. **Standardisation:** fit median imputation and scaling on the training
   participants only; apply to the held-out participant.

## 5. Data quality and exclusions

### 5.1 Pre-specified exclusion rules

A **condition** is excluded from the primary analysis if any of the following:

- fewer than **70%** of its 2-s epochs pass artifact checks;
- the condition is shorter than **5 minutes** of analysable data;
- start/end markers are missing or duplicated in a way that prevents alignment;
- estimated clock offset between EEG, markers, and telemetry is **> 1 second**
  and cannot be corrected;
- the required post-condition STAI-6 or SAM is missing/incomplete; or
- a documented protocol deviation makes the condition invalid (e.g. wrong
  scenario, simulator crash during most of the drive, G29 disconnect).

A **session/participant** is excluded from the primary analysis if:

- both conditions are invalid;
- the participant withdraws or asks for their data to be removed before the
  withdrawal deadline;
- consent is incomplete; or
- a safety stop rule was triggered and the participant does not complete both
  conditions. Safety-stopped sessions are reported separately and are never
  treated as classifier failures.

Participants with one valid condition may contribute to descriptive/manipulation
analyses but not to the paired primary analysis. If fewer than 12 participants
have two valid conditions, the primary analysis is reported as descriptive and
exploratory, with confidence intervals; no claim of confirmatory support is made.

### 5.2 Quality flags

Use the flags in `08_data_dictionary.md` (`EEG_FLATLINE`, `EEG_DROPOUT`,
`MARKER_MISSING`, `CLOCK_DRIFT`, `SIM_CRASH`, `G29_DISCONNECT`, `STOP_RULE`,
etc.). Two reviewers independently review flagged sessions; disagreements are
resolved with `Asst. Prof. Ts. Dr. Dini Oktarina Dwi Handayani` before the data freeze. Exclusion decisions are
recorded in `exclusions.csv` before modelling.

## 6. Manipulation check

For each participant, compute post-condition STAI-6, SAM valence, SAM arousal,
NASA-TLX raw mean, and stress rating for calm and stress.

- **Primary tests:** paired t-test for stress vs calm if the paired differences
  are plausibly normal (Shapiro–Wilk p > 0.05 and no extreme outliers);
  otherwise Wilcoxon signed-rank test. Two-sided alpha = 0.05.
- **Effect sizes:** Cohen's dz for the t-test, rank-biserial correlation for the
  Wilcoxon test; report means/SD or medians/IQR.
- **Direction:** support requires stress > calm for STAI-6 and arousal, and
  stress < calm for valence. Report all three; do not select only the largest.
- **Order check:** repeat as a linear mixed model with condition, order, and
  condition × order as fixed effects and participant as a random intercept. If
  the model does not converge, report paired tests stratified by order. This is
  a sensitivity analysis.
- **Interpretation guardrail:** if the manipulation check does not show higher
  anxiety/arousal in the stress condition (for example, p > 0.05 or a small
  effect), classifier results are interpreted as **task/demand discrimination**,
  not as evidence of anxiety detection. This limitation is reported prominently.

## 7. Primary model: 2-class calm vs stress

- **Classifier:** L2-regularised logistic regression with balanced class weights.
- **Features:** the 29 pre-specified features in Section 4.
- **Validation:** **leave-one-subject-out (LOSO)**. For each fold, all epochs from
  one participant are held out; the model is trained on the other participants.
- **Tuning:** inner 5-fold `GroupKFold` by participant within the training set
  selects the regularisation strength `C` from a pre-specified grid. No tuning
  uses the held-out participant.
- **Threshold:** predicted probability of stress ≥ 0.50 = `STRESS`; otherwise
  `CALM`. Report AUROC threshold-free. Threshold tuning on test data is not
  allowed.
- **Pooling:** pool out-of-fold predictions across participants for overall
  metrics; also report per-participant metrics.
- **Primary metric:** balanced accuracy = (sensitivity + specificity) / 2.
  Chance = 0.50 on the pooled test set.
- **Secondary metrics:** macro F1 (unweighted mean of calm and stress F1),
  AUROC, sensitivity, specificity, Brier score (calibration), and confusion
  matrix.
- **Baseline comparison:** report a majority-class and a logistic regression on
  a small pre-specified feature set (theta/beta and alpha/theta only) as
  descriptive baselines; these do not replace the primary model.

## 8. Secondary analyses

### 8.1 Three-class demand classification

- Labels: `CALM`, `STRESS_MODERATE` (first minute of stress), `STRESS_HIGH`
  (remaining 5 minutes).
- Model: multinomial logistic regression with the same features and pipeline.
- Validation: LOSO, same inner tuning and leakage controls.
- Metrics: **macro F1 (primary secondary metric)**, balanced accuracy,
  per-class recall/precision, and confusion matrix. Chance macro F1 = 1/3;
  balanced accuracy = 1/3. Macro one-vs-rest AUROC may be reported descriptively.
- Interpret as demand-level sensitivity, not as a validated three-level anxiety
  severity classifier. If the first minute is too short after artifact rejection,
  report the actual epoch counts and treat the result as exploratory.

### 8.2 Personalisation

- For each participant, use the **first 30% of epochs** (chronological) from each
  condition as calibration data; test on the remaining 70%.
- Fit a participant-specific median imputer/scaler and logistic regression on the
  calibration epochs. Compare its balanced accuracy on the held-out 70% with the
  LOSO model's predictions on the same epochs.
- Report the paired difference (personalised − LOSO) with a participant-level
  bootstrap 95% CI. This is a within-subject calibration analysis; it is not
  independent validation and must not be presented as such.
- If a participant has too few calibration epochs (< 30 per condition), exclude
  them from this secondary analysis and report the count.

### 8.3 Alternative classifier (sensitivity)

- Repeat the primary LOSO pipeline with a random forest (500 trees; tuned maximum
  depth; balanced class weights) as a sensitivity analysis.
- Report the same metrics. The logistic regression remains the primary model; the
  random forest is not used to select the best result after seeing the test data.

## 9. Driving-performance correlations

Use simulator telemetry if available; otherwise use G29-derived input metrics and
label them clearly as input-based.

**Pre-specified performance metrics (as available):**

- mean and standard deviation of speed;
- standard deviation of lane offset and lane-departure rate;
- steering reversal rate (number of steering-direction changes per minute);
- throttle and brake variability (SD of input);
- collision count (descriptive; likely sparse).

For each participant, compute the change score **stress − calm** for anxiety
(STAI-6 and SAM arousal) and for each performance metric. Use Spearman
correlation across participants (N ≈ 12–15), report rho with a bootstrap 95% CI,
and apply Benjamini–Hochberg FDR across the performance metrics. These analyses
are exploratory and underpowered; report them as hypothesis-generating.

## 10. Statistical inference

### 10.1 Confidence intervals

- **Participant-level cluster bootstrap:** resample participants with replacement
  (1,000 replicates), pool their out-of-fold predictions, recompute the metric,
  and take the 2.5th/97.5th percentiles. This preserves within-participant
  correlation and is the primary CI method for classifier metrics.
- For paired effects (manipulation check, personalisation), use a paired
  bootstrap over participants.
- Report the number of bootstrap replicates and any failed replicates.

### 10.2 Permutation test

- Test the primary balanced accuracy against chance with **1,000 permutations**.
- Permute condition labels at the **condition-block level within each
  participant** (swap the calm and stress blocks), preserving the number of
  epochs per condition and within-condition temporal structure.
- Rerun the complete LOSO pipeline for each permutation, **including inner
  tuning**, so the permutation null reflects the full modelling procedure.
  Compute the permutation p-value as
  `(1 + number of permutations ≥ observed) / (1 + 1,000)`.
- Report the observed metric, null distribution summary, and p-value. Do not
  report a permutation p-value as a substitute for the effect size.

### 10.3 Multiplicity

- The primary 2-class balanced accuracy is a single confirmatory endpoint; no
  alpha adjustment.
- Manipulation-check tests (STAI-6, arousal, valence) use Benjamini–Hochberg FDR
  within that family; report unadjusted and adjusted p-values.
- Three-class, personalisation, alternative classifier, and driving correlations
  are secondary/exploratory. Use FDR within each family where multiple tests are
  reported, and label all secondary findings clearly.
- Report exact p-values, effect sizes, and CIs; avoid a binary
  "significant/not significant" narrative.

## 11. Missing data and sensitivity analyses

- **Labels:** never impute. Missing or invalid conditions are excluded, not
  filled.
- **Features:** median imputation within training folds only. Report the
  proportion of imputed values per feature.
- **Questionnaires:** if a required STAI-6 item is missing, do not compute the
  total; exclude that timepoint from the manipulation check. For NASA-TLX/SSCL,
  follow the scoring rules and report missingness.
- **Pre-specified sensitivity analyses:**
  1. artifact threshold ± 20%;
  2. exclude the first and last 60 s of each drive (instead of 30 s);
  3. per-participant feature standardisation before pooling;
  4. exclude participants with `sscl_total` ≥ 10 or any SSCL item ≥ 2;
  5. order-stratified metrics (`Calm→Stress` vs `Stress→Calm`);
  6. random-forest sensitivity model.
- Report whether conclusions change; do not present only the most favourable
  sensitivity result.

## 12. Reproducibility

- Record Python version and package versions (numpy, pandas, scikit-learn, MNE,
  pylsl, matplotlib) in the repository environment file.
- Fix random seeds for splitting, bootstrapping, permutation, and model fitting;
  record them in the config.
- Store the preprocessing/feature config, model config, and git commit hash with
  every result.
- Freeze `data_freeze_v1` and its SHA-256 manifest before modelling (see
  `08_data_dictionary.md`).
- Provide a script that regenerates the main tables/figures from the frozen,
  de-identified dataset (not from raw identifiable data).
- Keep a deviation log: date, change, reason, approval, and whether it was made
  before or after seeing outcome data.

## 13. Limitations

- **Small sample:** 12–15 participants limits power, stability of LOSO estimates,
  and subgroup analyses; CIs will be wide.
- **Consumer EEG:** four dry electrodes, no EOG/EMG, limited spatial coverage,
  and susceptibility to motion, muscle, and eye artifacts. The signal is not
  clinical-grade.
- **Simulator validity:** simulated driving differs from real driving; results
  may not generalise to road conditions or other simulators.
- **Stress induction:** the stress condition is a modest, ethical challenge, not
  a clinical stressor; self-report and physiological responses may vary. The
  manipulation check may fail for some participants.
- **Labels:** calm/stress labels come from the task, not from a clinical
  diagnosis. The 3-class labels are demand levels, not anxiety severity.
- **Order and time effects:** counterbalancing reduces but does not eliminate
  order, practice, fatigue, and time-of-day effects; the sample is unbalanced
  (8 vs 7 main slots).
- **Single site and sample:** IIUM volunteers may not represent the wider
  driving population; age, gender, and driving experience may be unbalanced.
- **Overfitting and leakage risk:** many epochs per participant can inflate
  apparent performance if participant grouping is not respected. LOSO, training-
  only scaling, and blocked permutation are used to reduce this risk, but they do
  not eliminate it.
- **No external validation:** there is no independent cohort or real-world
  validation; no clinical or deployment claim is made.
- **Researcher not blinded:** the researcher knows the condition order and runs
  the session. Preprocessing and modelling are scripted, labels are joined only
  in the analysis dataset, and condition-specific decisions are avoided, but
  demand characteristics cannot be fully excluded.
- **Questionnaire permissions:** copyright/permission status must be confirmed;
  the SSQ-style form is a short adaptation, not the validated SSQ.
- **Missing telemetry:** if only G29 input logs are available, vehicle-state
  conclusions (speed, lane position) cannot be drawn.

## 14. Deviations and amendments

Any change after the plan is frozen must be recorded here before or immediately
after it is made, with the reason and whether outcome data had been inspected.

| Date | Change | Reason | Approved by | Before/after outcome inspection |
|---|---|---|---|---|
| | | | | |
| | | | | |
| | | | | |

**Frozen by:** `Rusyaidi Bin Mohd Husni`  **Signature:** ______________  **Date:** __________
**Supervisor:** `Asst. Prof. Ts. Dr. Dini Oktarina Dwi Handayani`  **Signature:** ______________  **Date:** __________
