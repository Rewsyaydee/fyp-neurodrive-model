# NeuroDrive FYP2 ? Speaker Notes (10 slides, 9:30 content + 0:30 margin)

Presenter split: Rusyaidi ? Slides 1?6 (5:00); Imran ? Slides 7?10 (4:30).

## Slide 1

SLIDE 1 | TITLE | 20 s | Presenter: Rusyaidi

Good morning. We are Rusyaidi and Imran, presenting NeuroDrive, Project ID 17068D, supervised by Asst. Prof. Ts. Dr. Dini Oktarina Dwi Handayani. I will cover the overview, objectives and methodology. Imran will present the results, conclusion and working prototype.

## Slide 2

SLIDE 2 | OVERVIEW / INTRODUCTION | 40 s | Presenter: Rusyaidi

Driver anxiety can reduce attention and decision-making and compromise road safety. Yet continuous anxiety assessment is usually tied to expensive clinical equipment, so it is difficult to study in realistic driving conditions. This affects drivers and researchers who need affordable, objective monitoring. NeuroDrive addresses this gap with a low-cost consumer-EEG platform. It records brain signals from a Muse headset, guides a structured driving-simulator session, collects timed self-reports, and provides review and analysis tools.

## Slide 3

SLIDE 3 | OBJECTIVES | 60 s | Presenter: Rusyaidi

This project has exactly three objectives. First, to design a consumer-EEG driving-anxiety collection protocol. The protocol covers eye baselines, emotion tasks, calm and stress driving in the simulator, and questionnaires at fixed times. Second, to develop a real-time monitoring and questionnaire platform. This includes the live dashboard, the in-game HUD, timed questionnaire gates, and the Review application with export and analysis tools. Third, to evaluate signal quality and classification feasibility. Using pre-registered quality rules, we assess whether the collected EEG can support a valid calm-versus-stress classifier. Each objective returns as the title of one of our three results slides.

## Slide 4

SLIDE 4 | METHODOLOGY: SYSTEM DEVELOPMENT FLOW | 60 s | Presenter: Rusyaidi

The system methodology followed four phases. Requirements defined the hardware and research needs: four-channel Muse S Athena EEG at 256 hertz, City Car Driving 2.0 with a Logitech G29 wheel, and timed self-report questionnaires. Design specified the twenty-three-stage protocol, the signal-quality gates, and the questionnaire gates. Build delivered the signal-processing pipeline, live dashboard, HUD overlay, Review application, and study analysis pipeline. Test verified the platform with one hundred and twenty-seven automated tests covering protocol timing, questionnaire scoring, audio cues, signal checks, artifact rejection, exports, and the study model; all tests pass. We also ran hardware and diagnostic checks during setup.

## Slide 5

SLIDE 5 | METHODOLOGY: STUDY AND EVALUATION FLOW | 60 s | Presenter: Rusyaidi

The study methodology follows the participant and data flow shown here. In Setup, the participant is briefed, consented, and the headset is checked. The 23-Stage Protocol then runs eye baselines, emotion videos, and calm and stress driving scenarios in City Car Driving 2.0, with spoken buffers between stages. EEG Epoching converts raw recordings into two-second epochs with one-second steps and rejects artifacts. Timed Questionnaires prompt Form A before setup, STAI-6 and SAM at baseline, immediately after each drive, and at session end. Finally, Export and the LOSO Plan freeze eligible sessions into a participant-level dataset for leave-one-participant-out validation, requiring at least twelve participants.

## Slide 6

SLIDE 6 | RESULTS: OBJECTIVE 1 | 60 s | Presenter: Rusyaidi

For Objective 1, the collection protocol was implemented and used across twenty-one recorded sessions, including pilot and test runs. The Review Library on the right shows the current audit: zero sessions are Ready. Four sessions completed all five timed questionnaire gates: pre-session, baseline, post-stress, post-calm, and post-session. Their segment labels were recovered from the actual protocol markers, not re-entered by hand. However, zero sessions reached Ready status because none passed the pre-registered data-quality rules. The meaning is clear: the protocol is delivered and the collection workflow operates, but usable labelled data is still limited by signal quality. The next slides show the questionnaire trend and the quality measurements behind this result.

## Slide 7

SLIDE 7 | RESULTS: OBJECTIVE 2 | 60 s | Presenter: Imran

For Objective 2, the platform was delivered with a live dashboard, HUD, Review wizard, and timed questionnaire gates. Timing metadata confirms when each form was completed live, and the Review view marks timing as verified. One hundred and twenty-seven automated tests pass, covering protocol timing, scoring, audio, signal checks, and exports. The chart shows mean STAI-6 scores for the four complete sessions: baseline fourteen point five, calm eleven point five, and stress seventeen point two five. Post-stress anxiety was higher than post-calm in all four sessions. This is descriptive only at N equals four; we make no significance claim. The meaning: the platform works, and the questionnaire trend is encouraging but preliminary.

## Slide 8

SLIDE 8 | RESULTS: OBJECTIVE 3 | 60 s | Presenter: Imran

For Objective 3, we evaluated signal quality against the pre-registered rule: at least seventy percent valid epochs and at least three hundred seconds of valid data in each condition. The chart shows valid-epoch percentages for the four complete sessions. Two sessions had zero valid epochs. The best session reached sixty point two percent in stress and forty-six point seven percent in calm. AF7 and TP10 were noisy, and all four new sessions were started using the signal-quality override. Zero of four sessions were eligible, and the minimum sample is twelve participants. The meaning: a valid primary classifier cannot be trained on this dataset, so no accuracy is reported.

## Slide 9

SLIDE 9 | CONCLUSION | 60 s | Presenter: Imran

In conclusion, the project achieved a complete end-to-end EEG collection and monitoring platform: the protocol, dashboard, HUD, timed questionnaires, review, export, and analysis pipeline. The contribution is a quality-controlled research platform and a transparent feasibility audit that shows exactly where the data-quality barrier occurs. Next, electrode contact must be improved, and the signal gate should be enforced without overrides. Then twelve to fifteen eligible participants can be collected before training and validating the pre-registered leave-one-participant-out classifier. The original primary objective remains open, but it is now properly instrumented and honestly evaluated, and the system is ready to collect a valid dataset.

## Slide 10

SLIDE 10 | WORKING PROTOTYPE | 90 s | Presenter: Imran

This is the working prototype: the NeuroDrive Review interface for a real recorded session. The timeline on the left shows the anxiety estimate, band-power features, G29 steering and brake traces, and protocol markers, including questionnaire gates and the signal-quality override. The right panel shows the two labelled driving segments, stress and calm, recovered from the protocol markers. [Live demo: switch to the live dashboard and show the session controls, protocol view, channel-quality panel, and a questionnaire gate; then return to Review and show the readiness view.] In a live session, the dashboard waits at the signal-quality gate and at each timed questionnaire, and saves every response with a timestamp. The Review app then verifies timing and supports export. This demonstrates a complete working workflow, even though the primary classifier is blocked by current signal quality. If the live demo is unavailable, this full-screen capture is the fallback. Thank you.
