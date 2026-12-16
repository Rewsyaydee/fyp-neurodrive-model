# Supervisor Update — FYP2 Rescue Plan

**To:** Asst. Prof. Ts. Dr. Dini Oktarina Dwi Handayani
**From:** Rusyaidi Bin Mohd Husni and Muhamad Imran Husaini Bin Munshi
**Date:** 11 December 2026
**Re:** NeuroDrive FYP2 — revised 4-week plan (MetaDrive)

## 1. Where the project stands

FYP1 produced a working real-time acquisition and dashboard prototype:

- Muse headset → OpenMuse/LSL → Python → Flask/Socket.IO → browser dashboard.
- Muse 2 and Muse S Athena support.
- Simulation mode for demos without hardware.
- Raw EEG and band-power session logs.

The FYP2 audit found three issues that must be corrected before any accuracy claim:

1. The old 100% model metrics are not reproducible and show signs of leakage.
2. The runtime anxiety score is a heuristic that was not calibrated to Muse's relative band powers.
3. The existing data are unlabelled test sessions, so they cannot support an emotion model.

## 2. Revised FYP2 scope

**Title:** NeuroDrive: A MetaDrive-Based, Personalised EEG Anxiety Monitoring System for Drivers

**Study:** 15 participants (minimum 12), within-subject, calm vs stressful driving, ~37 minutes per participant.

**Hardware:** Muse S Athena, Logitech G29 wheel + shifter, Playseat Challenge rig, MetaDrive (approved alternative to CARLA).

**Signals:** 4 EEG channels, 256 Hz; optional PPG/IMU.

**Pipeline:** per-channel filtering, artifact rejection, Welch PSD, absolute/relative band power, TBR, FAA, RASM/DASM, baseline calibration.

**Model:** heuristic baseline vs logistic regression / SVM / random forest; leave-one-subject-out validation; personalisation; balanced accuracy, macro F1, AUROC, confidence intervals.

**Dashboard:** Setup/Calibration → Live → Review/Report; signal quality, confidence, event timeline, auto PDF.

**Report:** IEEE conference paper using the provided template.

## 3. What is being cut

To protect the 4-week timeline:

- fNIRS analysis.
- Deep learning.
- 3D head viewer / decorative animation.
- Closed-loop adaptive driving during data collection.
- Extra conditions and test–retest.
- Any claim based on the old 100% model.

## 4. Four-week timeline

| Week | Focus | Output |
|---|---|---|
| 1 | Build pipeline + dashboard v1 + simulator bridge; pilot 2 | Working end-to-end demo; data-quality report |
| 2 | Collect 15 participants (3/day) | Raw + processed dataset; session metadata |
| 3 | Analyse, train, validate, integrate | LOSO results; dashboard/report; figures |
| 4 | Write and format IEEE paper; rehearse | Final paper; demo; viva |

## 5. Honest evaluation

The paper will report:

- data quality and exclusions;
- manipulation check (STAI-6/SAM calm vs stress);
- 2-class calm vs stress LOSO balanced accuracy with 95% CI;
- 3-class secondary result if supported;
- personalisation vs global model;
- comparison against the heuristic;
- driving-performance correlations;
- limitations (4 dry electrodes, small N, workload confound, simulator validity).

I will not present the old 100% accuracy. A defensible result with confidence intervals and limitations is the correct outcome for FYP2.

## 6. Requests

1. Confirm the MetaDrive installation and the Windows G29 controller patch on the lab PC.
2. Confirm the minimum acceptable sample size if recruitment is slower than expected (12?).
3. Confirm whether the IEEE template is the final report format or whether a longer thesis is also required.
4. Confirm the ethics approval number and any required consent-form wording.

## 7. Immediate next actions

- Start recruitment today.
- Test Muse S Athena with OpenMuse.
- Complete the first pilot by Day 6.
- Run the data-quality audit on existing sessions.
- Draft the IEEE paper in parallel with data collection.

## 8. Simulator status

MetaDrive 0.3.0 is installed in a separate Python 3.12 environment. The GUI,
steering, throttle, and brake were tested with the Logitech G29. The car reached
81 km/h in a 20-second test, and the simulator writes LSL-style markers and
telemetry. The remaining hardware check is the Muse S Athena + recorder during
the first pilot.

## 9. Dashboard status

The live dashboard now:

- asks for a session name before recording;
- starts even when the Muse is off and reconnects automatically;
- records raw EEG, features, markers, and metadata incrementally;
- provides Start Segment / End Segment toggles for calm, stress, baseline, and
  practice blocks;
- keeps the session open if the headband disconnects;
- supports End Session (save and continue) and Stop NeuroDrive (save and stop the dashboard, HUD, bridge, and OpenMuse);
- uses the same feature pipeline as the offline analysis;
- no longer requires separate recorder and marker terminals for normal use.

The dashboard was validated with a synthetic 4-channel LSL stream at 256 Hz,
including a forced stream-loss and reconnect test. The remaining validation is a
real Muse S Athena pilot.
