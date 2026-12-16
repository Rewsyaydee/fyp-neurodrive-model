# NeuroDrive FYP2 — 4-Week Rescue Plan

**Status:** active plan
**Timeline:** 4 weeks from the current week
**Target sample:** 15 participants (minimum 12; over-recruit to 18–20)
**Study:** within-subject, calm vs stressful driving in a simulator
**Hardware:** Muse S Athena (OpenMuse/LSL), Logitech G29 wheel + shifter, Playseat Challenge Actifit rig
**Simulator software:** MetaDrive (approved; Python 3.12 environment; G29 Windows patch required)

---

## 1. Non-negotiable scope

### Keep

- Muse S Athena EEG, 4 channels (`AF7`, `AF8`, `TP9`, `TP10`), 256 Hz.
- Optional PPG/HR and IMU only if signal quality is good.
- Per-channel preprocessing: bandpass, notch, re-reference, artifact rejection.
- Per-channel features: absolute/relative band power, TBR, FAA, RASM/DASM, alpha reactivity, baseline z-scores.
- 2-class primary task: **calm vs stress**.
- 3-class secondary task: baseline / calm / stress, only if data support it.
- Leave-one-subject-out validation; no random row splits.
- Personal calibration vs global model comparison.
- Three dashboard screens: Setup/Calibration, Live, Review/Report.
- LSL event markers and simulator telemetry (or G29 + manual markers fallback).
- IEEE conference paper.
- 12 participants minimum, 15 target.

### Cut

- fNIRS analysis.
- Deep learning.
- 3D head viewer, voice coach, decorative animation.
- Closed-loop adaptive driving during data collection.
- 20+ participants, extra conditions, test–retest.
- The old 100% model or any claim derived from it.
- Full 10-week validation; replace with a focused 4-week study and limitations.

---

## 2. Final study protocol

| Item | Decision |
|---|---|
| Participants | 15 target, 12 minimum, healthy adults, valid driving licence |
| Design | Within-subject; condition order counterbalanced |
| Session length | ~35 min |
| Baseline | 2 min eyes open + 2 min eyes closed |
| Practice | 2 min, not analysed |
| Calm condition | Day, light traffic, free driving, no time pressure, 4 min |
| Stress condition | Rain/night, dense traffic, time pressure, scripted events, 4 min |
| Questionnaires | STAI-6, SAM, NASA-TLX, SSQ, demographics |
| Labels | Condition + self-report; never EEG-derived |
| Sensors | Muse S Athena EEG; PPG/HR and IMU if quality is acceptable |
| Simulator settings | Same car, track, assists, FOV, wheel range, force feedback for all participants |
| Driving data | Speed, lane position, steering, throttle, brake, collisions; G29 axes fallback |
| Sync | LSL markers: `SESSION_START`, `CALIBRATION`, `SCENARIO_START`, `HAZARD`, `SCENARIO_END`, `QUESTIONNAIRE`, `SESSION_END` |

### Participant flow

1. Consent and demographics.
2. Muse setup and signal-quality check.
3. Baseline eyes open/closed.
4. Practice drive.
5. Condition 1 (calm or stress).
6. Questionnaires.
7. Condition 2.
8. Questionnaires.
9. Cleanup and data-quality check.

### Recruitment rules

- Start recruitment on Day 1.
- Use a screening form and a separate private contact tracker.
- Schedule 3 participants/day across 5 testing days.
- Over-recruit to 18–20; expect no-shows.
- Minimum viable sample: 12. If fewer than 10, report a pilot/feasibility study, not a full validation.
- Decision gate Day 7: fewer than 6 booked → reduce target to 12 and push recruitment.
- Decision gate Day 14: fewer than 10 collected → extend collection into Week 3 and cut dashboard extras; do not cut analysis or writing.

---

## 3. Build priorities

### 3.1 Acquisition

- Keep `app.py` as the entry point.
- Add a `neurodrive/` package with:
  - `acquisition/muse.py` — OpenMuse LSL, EEG/PPG/IMU, units, ring buffers.
  - `processing/filters.py` — bandpass 1–45 Hz, notch 50/60 Hz, re-reference.
  - `processing/artifacts.py` — rail/flatline/gradient/kurtosis, bad channels, blink/motion flags.
  - `processing/features.py` — per-channel Welch PSD, absolute/relative/log power, TBR, FAA, RASM/DASM, engagement, entropy, quality.
  - `session/store.py` — SQLite + raw chunks, metadata, events, windows.
  - `models/` — heuristic baseline, training, prediction, model card.
  - `sim/` — LSL markers, G29 logger, telemetry adapter.
  - `web/` — Flask routes/socket, dashboard.

### 3.2 Signal processing

- Per-channel buffers; no channel averaging before FFT.
- 2–4 s windows, 50% overlap.
- Welch PSD; absolute power for TBR; relative/log power for other features.
- Reject windows with more than 20% bad samples.
- Baseline z-score per participant.
- Feature update at ~4 Hz; UI at 10–20 Hz.
- Verify Muse units; never assume µV without checking metadata.

### 3.3 Model

- Primary: calm vs stress, 2-class.
- Models: logistic regression, SVM-RBF, random forest; compare against the heuristic.
- Validation: leave-one-subject-out; fit scaler/feature selection inside each fold.
- Report: balanced accuracy, macro F1, AUROC, confusion matrix, calibration curve, bootstrap 95% CI, permutation test.
- Personalisation: global model vs global + per-subject baseline/calibration.
- Model card: data, labels, exclusions, metrics, limitations.
- Runtime: load model + feature spec; show confidence; fall back to heuristic if missing.

### 3.4 Dashboard

1. **Setup/Calibration:** participant ID, condition order, questionnaires, Muse signal check, eyes open/closed calibration, pass/fail.
2. **Live:** anxiety gauge with confidence and baseline delta, signal-quality head map, band powers with correct units, simulator telemetry/event timeline, session timer, alerts.
3. **Review/Report:** mean/peak anxiety, data-quality %, artifact %, questionnaire scores, driving metrics, timeline with events, top features, export CSV/PDF.

Fix the current bugs: units, missing beta, timestamp growth, export-latest bug, simulation status, signal-health zero handling, CDN dependency.

### 3.5 Simulator and G29

- Log simulator telemetry if available; otherwise log G29 axes at 20 Hz and use manual LSL event markers.
- Use automatic transmission in both conditions; keep assists, FOV, wheel range, force feedback identical.
- Script stress events for reproducibility; mark with LSL.
- Closed-loop adaptive driving only as a post-study demo.

---

## 4. Day-by-day schedule

### Week 1 — Build + pilot + recruit

| Day | Task |
|---|---|
| 1 | Freeze protocol; start recruitment; archive legacy files; create data dictionary + SQLite schema |
| 2 | Per-channel buffering, filters, artifact detection, features; synthetic tests |
| 3 | Session metadata, LSL markers, G29 logger; test with Muse Athena |
| 4 | Dashboard Setup/Calibration + Live; fix units/beta/export/status |
| 5 | Simulator calm/stress scenarios; end-to-end test with Muse + G29 + markers |
| 6 | Pilot 2 participants; fix hardware/protocol; data-quality check |
| 7 | Pilot 3 / buffer; freeze protocol v1; start full collection Day 8 |

### Week 2 — Collect

| Day | Task |
|---|---|
| 8–12 | 3 participants/day; quality check after each; target 15 |
| 13 | Finish/over-recruit; data lock; export raw + metadata |
| 14 | Preprocessing, EDA, manipulation check (STAI/SAM calm vs stress) |

If the manipulation check fails, fix the stress scenario before modelling.

### Week 3 — Analyse + integrate

| Day | Task |
|---|---|
| 15–16 | Feature extraction, data-quality report, descriptive statistics |
| 17–18 | Train models, LOSO, personalisation, ablation, heuristic comparison |
| 19 | Model integration + Review/Report screen + auto PDF |
| 20 | Results figures/tables; draft Results/Discussion |
| 21 | Buffer; demo rehearsal |

### Week 4 — Write + viva

| Day | Task |
|---|---|
| 22–23 | Complete IEEE paper draft (Methods/Results) |
| 24 | Format with the IEEE template; references; figures |
| 25 | Supervisor review; revise |
| 26 | Final demo; record backup video |
| 27 | Viva rehearsal; slides |
| 28 | Submit/freeze |

---

## 5. IEEE paper outline

Use `docs/paper/NeuroDrive_FYP2_IEEE_Paper.md` as the source draft and paste into `docs/paper/_template/IEEE_Conference_Template.docx` (or the archived original at `archive/legacy/2024-IEEE-TemplateNEURODRIVE`).

1. Title, authors, abstract, keywords.
2. Introduction.
3. Related Work.
4. Methodology.
   - System architecture.
   - Participants and ethics.
   - Apparatus.
   - Protocol.
   - Signal processing and features.
   - Model and validation.
   - Dashboard and simulator integration.
5. Results.
   - Data quality and exclusions.
   - Manipulation check.
   - Feature analysis.
   - Model comparison / LOSO / personalisation / ablation.
   - Driving performance.
   - Dashboard/report.
6. Discussion and limitations.
7. Conclusion and future work.
8. References.

**Figures/tables:** system architecture; experimental setup; dashboard; anxiety timeline; confusion matrix/calibration; participant demographics; data quality; model comparison with CIs; ablation/personalisation; correlations with driving/self-report.

---

## 6. Honest reporting rules

- Do not report 100% accuracy.
- Do not use the old model metrics.
- Do not derive labels from EEG features.
- Do not split windows randomly across train/test.
- Do not claim clinical diagnosis.
- Call the output “anxiety-related arousal” until validated.
- Report confidence intervals, effect sizes, exclusions, and limitations.
- If accuracy is modest, report it with a strong discussion. That is a pass; a fake 100% is a fail.

---

## 7. Demo script (10 minutes)

1. Put on Muse; show signal quality and calibration pass.
2. Calm drive; show baseline and anxiety with confidence.
3. Stress drive; show anxiety rise, event markers, simulator telemetry.
4. Stop; show auto-generated PDF report.
5. Show session replay and model card.
6. Show one slide: old 100% (leakage) vs new LOSO result with CI.
7. State limitations and next steps.

---

## 8. Immediate actions

- [ ] Start recruitment today.
- [ ] Test MetaDrive + G29 on the lab PC.
- [ ] Test Muse S Athena with OpenMuse.
- [ ] Convert IEEE template to `.docx`.
- [ ] Fill in paper title/authors/abstract.
- [ ] Run the data-quality audit.
- [ ] Build the per-channel pipeline.
- [ ] Build the three dashboard screens.
- [ ] Run the first pilot by Day 6.
