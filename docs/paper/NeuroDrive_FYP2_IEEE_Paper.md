# NeuroDrive: A MetaDrive-Based, Personalised EEG Anxiety Monitoring System for Drivers

**Rusyaidi Bin Mohd Husni**, **Muhamad Imran Husaini Bin Munshi**, **Asst. Prof. Ts. Dr. Dini Oktarina Dwi Handayani**

Department of Computer Science, Kulliyyah of Information and Communication Technology

International Islamic University Malaysia, Kuala Lumpur, Malaysia

**Emails:** rusyaidi@gmail.com; muhdimranhusaini@gmail.com; [supervisor email]

**Student IDs:** 2310491 (Rusyaidi Bin Mohd Husni); 2314889 (Muhamad Imran Husaini Bin Munshi)

> **Draft status.** This is an IEEE conference-style manuscript draft for the FYP2 assessment. The study results are not yet available. Every value marked `[RESULT]`, `[N]`, or written as an uppercase square-bracket placeholder (for example, `[ETHICS APPROVAL NUMBER]`) must be replaced with verified data before submission. No empirical result, ethics approval number, or clinical claim has been invented in this draft. The companion file `IEEE_Formatting_Guide.md` explains how to transfer this content into the provided Word template.

## Abstract

Driving anxiety and elevated cognitive load can degrade attention, decision-making, and vehicle control, yet continuous, individualised assessment remains impractical outside specialised laboratories. This paper presents NeuroDrive, an end-to-end system that acquires four-channel consumer electroencephalography (EEG) from a Muse S Athena headset through OpenMuse and the Lab Streaming Layer (LSL), synchronises cortical activity with a Logitech G29 driving simulator and event markers, and converts the signals into interpretable anxiety-related features. The pipeline performs per-channel filtering, epoch-level artifact rejection, Welch power spectral density estimation, absolute and relative band power, theta/beta ratio, frontal alpha asymmetry, rational and differential asymmetry, alpha reactivity, and baseline normalisation. A transparent heuristic baseline is compared with logistic regression, support vector machines, and random forests under leave-one-subject-out nested cross-validation with probability calibration, bootstrap confidence intervals, and permutation testing. A three-level personalisation comparison tests population, baseline-normalised, and subject-calibrated models. Fifteen adults are targeted, with twelve as the minimum analysable sample, in a within-subject calm-versus-stressful driving protocol using the State-Trait Anxiety Inventory short form (STAI-6), Self-Assessment Manikin (SAM), NASA Task Load Index (NASA-TLX), and Simulator Sickness Questionnaire (SSQ). A three-mode dashboard supports setup, live monitoring, and automatic reporting. Results are pending: [RESULT: primary discrimination performance and manipulation-check outcome]. NeuroDrive is intended as a research instrument, not a diagnostic tool.

**Keywords—** consumer EEG; driver anxiety; driving simulator; frontal alpha asymmetry; Lab Streaming Layer; personalised classification; theta/beta ratio

## I. Introduction

Anxiety and stress are common companions of everyday driving. They narrow attention, increase perceived effort, and can impair the timely execution of vehicle-control actions. Physiological sensing studies have shown that stress-related autonomic changes are measurable during real-world driving [1], and biosignal-based affect recognition has been demonstrated in demanding motorsport contexts [2]. Such findings motivate continuous in-vehicle monitoring, but most validated systems rely on research-grade equipment, controlled laboratory procedures, or obtrusive sensors that are poorly suited to repeated use by ordinary drivers.

Electroencephalography (EEG) offers a direct, millisecond-resolution window onto cortical activity and is therefore attractive for studying the attentional and affective processes that accompany driving. Consumer headsets have dramatically reduced the cost and setup burden of EEG acquisition. The Muse device, for example, has been validated for event-related potential research in low-cost settings [3], and the Muse S Athena extends this form factor with four dry EEG electrodes, optional optical and inertial sensors, and a 256 Hz sampling rate. Open-source tools such as the Lab Streaming Layer (LSL) [4] and OpenMuse [5] now make it practical to synchronise such headsets with external equipment and experimental event streams. Quantitative EEG (qEEG) features such as the theta/beta ratio (TBR) [6] and frontal alpha asymmetry (FAA) [7] provide interpretable summaries of cortical arousal, attentional control, and approach-withdrawal motivation.

Despite this progress, three gaps remain. First, many EEG anxiety studies report offline classification from a single sensor or a small feature set, without an end-to-end path from acquisition to reviewable session reports. Second, consumer EEG is rarely integrated with the event timeline of a driving simulator, which limits the interpretation of moment-to-moment changes and the removal of event-related artifacts. Third, validation practice is often weak: small samples, within-subject cross-validation, and preprocessing or feature selection performed outside the training fold can leak information and inflate performance [8]. Simulator-based studies add a further validity question, because fidelity, scenario design, and simulator sickness can all shape the observed behaviour [9].

This paper addresses these gaps with NeuroDrive, a MetaDrive-based and personalised EEG anxiety monitoring system for drivers. The contributions are:

1. An end-to-end architecture that combines a Muse S Athena headset, OpenMuse/LSL acquisition, a Logitech G29 wheel and shifter, a Playseat Challenge Actifit rig, a driving simulator, and a web dashboard with setup, live-session, and review/report modes.
2. A transparent qEEG pipeline that performs per-channel filtering, artifact rejection, Welch power spectral density (PSD) estimation, absolute and relative band power extraction, TBR, FAA, rational and differential asymmetry (RASM/DASM), alpha reactivity, and baseline z-score normalisation.
3. A within-subject experimental protocol that contrasts calm and stressful driving in approximately 37-minute sessions, with eyes-open and eyes-closed baselines, a short practice drive, six-minute condition blocks (a one-minute warm-up plus five minutes of analysis), and STAI-6, SAM, NASA-TLX, and SSQ measurements.
4. A leakage-controlled model comparison between a heuristic baseline and logistic regression, support vector machines, and random forests, using leave-one-subject-out (LOSO) nested cross-validation, probability calibration, personalisation, bootstrap confidence intervals, and permutation testing.
5. A simulator-integration and reporting layer that aligns LSL markers and telemetry with EEG, falls back to G29 input logging and manual markers when simulator telemetry is unavailable, and produces an automatic PDF session report.

The study is designed to determine whether the proposed features and models discriminate calm from stressful driving above chance, whether personalisation improves performance, and whether the integrated dashboard is usable within a realistic session workflow. The results are pending; this draft specifies the protocol, analysis, and reporting template rather than claiming empirical success. In this paper, the term MetaDrive-based denotes evaluation within the controlled simulator protocol described in Section III; it does not imply clinical, on-road, or regulatory validation. NeuroDrive is a research instrument and does not provide a clinical diagnosis.

## II. Related Work

### A. Consumer EEG and Synchronised Acquisition

Consumer EEG devices have become viable platforms for affective and cognitive research when their limitations are respected. Krigolson *et al.* validated the Muse headset for event-related potential research and reported that it can support well-controlled experiments at a fraction of the cost of laboratory systems [3]. The advantage of such devices is not that they match research-grade amplifiers in signal quality or spatial coverage, but that they enable repeated, ecologically embedded measurements that would otherwise be impractical. The Muse S Athena provides four dry electrodes at AF7, AF8, TP9, and TP10, sampled at 256 Hz. This montage is sufficient for frontal and temporal spectral features, but it cannot support source localisation or a full scalp topographic analysis.

Reliable synchronisation is essential when EEG is combined with driving events. LSL provides a transport and timestamping layer for multi-modal streams and has become a de facto standard in physiological computing [4]. OpenMuse exposes Muse S Athena signals to Python and LSL, including EEG and optional optical or inertial channels [5]. Together, these tools allow the EEG stream, simulator events, and questionnaire timestamps to be placed on a common clock. The present work builds on this ecosystem but adds a driving-specific event model, a signal-quality-aware dashboard, and a leakage-controlled analysis pipeline.

### B. Anxiety and Stress in Driving

Healey and Picard demonstrated that physiological signals collected during real-world driving can distinguish periods of low, medium, and high stress [1]. Their work established that stress is not merely a subjective report but has measurable autonomic correlates that vary with traffic demand and driver state. Katsis *et al.* extended biosignal-based affect analysis to car-racing drivers, using multiple physiological channels to recognise emotional states under high-demand conditions [2]. These studies motivate driver-state monitoring, but they also illustrate a persistent confound: arousing or demanding driving increases workload, effort, and fatigue alongside anxiety. A signal that predicts "stress" in a simulator may therefore reflect task demand rather than anxiety as an affective construct.

EEG-based driver monitoring has largely focused on fatigue and drowsiness, with fewer studies targeting anxiety in a simulator. The present study treats calm versus stressful driving as an experimental manipulation and uses self-report measures to verify that the manipulation changed anxiety rather than only workload. NASA-TLX is retained as a covariate and sensitivity analysis, not as a substitute for anxiety measurement. This design does not eliminate the workload confound, but it makes the confound explicit and analysable.

### C. qEEG Biomarkers

The theta/beta ratio is one of the most widely studied qEEG markers of attentional control. Angelidis *et al.* reported that resting frontal TBR is associated with attentional control and has high test-retest reliability, supporting its use as a stable individual-difference measure [6]. TBR is not a specific anxiety biomarker, and its effect sizes vary across populations and tasks. It is therefore best interpreted as a summary of cortical arousal and attentional regulation rather than as a direct readout of anxiety.

Frontal alpha asymmetry is grounded in the observation that alpha power is inversely related to cortical activation. Coan and Allen reviewed evidence that relative left-frontal activity is associated with approach motivation and positive affect, whereas relative right-frontal activity is associated with withdrawal and negative affect [7]. The standard FAA index compares alpha power at homologous frontal sites; in the present montage, AF7 and AF8 are used as the nearest available pair. This substitution limits direct comparability with studies using F3 and F4, and it is treated as a limitation rather than a hidden assumption.

RASM and DASM extend asymmetry analysis beyond the alpha band. RASM is the natural logarithm of the ratio of power between homologous left and right channels, which compresses extreme values and stabilises variance. DASM is the difference in relative power between the same pair. Computing both indices across delta, theta, alpha, beta, and gamma bands yields a compact description of inter-hemispheric balance that can be entered into a classifier. Alpha reactivity provides a complementary measure: alpha power typically increases when the eyes are closed and decreases during visual or cognitive engagement. The contrast between eyes-closed, eyes-open, and task epochs therefore provides a subject-specific index of arousal and attentional deployment.

### D. Simulator Studies

Driving simulators offer control, reproducibility, and safety that are difficult to achieve on public roads. Their validity, however, is not automatic. Wynne *et al.* reviewed simulator validation studies and found that relative validity is common but absolute validity is less consistently established, with variation across behaviours and simulator configurations [9]. Fixed-base consumer rigs such as the Playseat Challenge Actifit with a Logitech G29 wheel are attractive for small-scale research because they are affordable and reproducible, but they lack the vestibular and motion cues of high-fidelity platforms. Simulator sickness is a further threat, particularly for visually demanding scenarios, and must be monitored with a validated questionnaire.

The present study therefore treats the simulator as a controlled elicitation environment rather than as a substitute for real driving. The primary question is whether anxiety-related EEG features and models can be measured and validated within a synchronised simulator session. Behavioural telemetry is used as a secondary check on the manipulation and as an ecological anchor for the EEG index, not as a claim about on-road safety.

### E. Validation, Personalisation, and Leakage

EEG classification studies are vulnerable to optimistic bias when the evaluation pipeline does not respect subject and temporal boundaries. Varoquaux showed that cross-validation estimates from small samples have wide error bars and that subtle leakage can produce misleadingly high performance [8]. Common sources of leakage include normalising the full dataset before splitting, selecting features using all subjects, tuning hyperparameters on the test fold, and calibrating a classifier on the same epochs used for evaluation. LOSO cross-validation addresses subject-level leakage but does not by itself protect against leakage within a subject's epochs or across preprocessing steps.

Personalisation is a partial response to inter-individual variability. Resting EEG spectra, electrode placement, and task strategies differ across participants, so a population model may underperform relative to a model that uses a short subject-specific baseline or calibration block. Personalisation also introduces a deployment cost and a new leakage risk: if the calibration block overlaps with the evaluation epochs, the resulting performance is not a valid estimate of deployment performance. The present study compares population, baseline-normalised, and subject-calibrated models under a protocol that holds calibration data separate from test data.

In summary, prior work establishes the relevance of consumer EEG, driving stress, and qEEG biomarkers, but rarely combines them in a single, event-synchronised, leakage-controlled system with a reviewable dashboard. NeuroDrive is designed to fill that integration gap and to report its limitations explicitly.

## III. Methodology

### A. System Architecture

NeuroDrive is organised as five cooperating layers, illustrated in Fig. 1. The acquisition layer reads EEG from the Muse S Athena through OpenMuse and exposes it as an LSL stream [4], [5]. The event layer receives simulator markers and telemetry through an LSL adapter, or through a G29 input logger and manual marker interface when simulator telemetry is unavailable. The processing layer filters the EEG, rejects artifacts, segments the signal into epochs, estimates the PSD, and extracts qEEG features. The inference layer computes the heuristic anxiety score, applies the trained classifier, calibrates its output, and attaches a signal-quality-aware confidence indicator. The presentation layer streams the results to the dashboard, stores the session record, and generates the PDF report.

> **Fig. 1.** NeuroDrive system architecture. EEG from the Muse S Athena is streamed through OpenMuse and LSL; simulator events and telemetry are aligned on the same clock; the processing and inference layers produce features, anxiety estimates, and confidence; the dashboard and report layer support setup, live monitoring, and review.
>
> *Drafting note (remove before submission): place Fig. 1 at the top of the right column on page 2, or span both columns if the labels remain legible. Supply a vector or 300 dpi image; do not submit a low-resolution screenshot.*

The architecture is deliberately modular. The acquisition and event layers can be tested independently of the model, and the model can be re-evaluated offline from stored session records without repeating the experiment. This separation is important for a student project with limited equipment access: it allows simulator-only sessions, EEG-only sessions, and full sessions to be diagnosed separately. The session store is local and pseudonymised; participant identifiers are replaced by study codes before analysis.

The current prototype implements acquisition, the composite heuristic, session logging, and live visualisation. The full offline model comparison and the automatic report generator are specified in the following subsections and are the subject of the planned evaluation. The manuscript therefore distinguishes between the system design, which is fixed, and the empirical results, which remain placeholders.

### B. Participants and Ethics

The study targets 15 participants, with a minimum analysable sample of 12. The design is within-subject: each participant completes both the calm and the stressful driving condition, so that inter-individual differences in EEG amplitude, electrode placement, and driving style are controlled by pairing. The target of 15 provides a margin for attrition, unusable recordings, and simulator sickness; 12 is the smallest sample at which the LOSO folds still provide a meaningful distribution of participant-level performance. No formal power calculation is claimed. The study is exploratory and is intended to estimate effect sizes and variability for a larger follow-up.

Eligible participants are adults aged 18–60 who hold a valid driving licence, have normal or corrected-to-normal vision, and report no history of epilepsy, neurological disorder, or psychoactive medication that would affect EEG. Participants with a history of severe motion sickness or simulator sickness are excluded after screening. Recruitment is from the International Islamic University Malaysia (IIUM) community through [RECRUITMENT CHANNEL]. Written informed consent will be obtained before any data are collected. Participants may withdraw at any time without penalty, and the session will be stopped if they report dizziness, nausea, or discomfort.

The protocol has been approved by the IIUM Research Ethics Committee (approval [ETHICS APPROVAL NUMBER]). All records are pseudonymised, stored on a password-protected laboratory computer, and accessible only to the research team. EEG and driving data are not used for clinical diagnosis, and participants are told explicitly that the system produces a research estimate rather than a medical assessment.

State anxiety is measured with the six-item short form of the State-Trait Anxiety Inventory (STAI-6) [10]. Affective valence and arousal are measured with the Self-Assessment Manikin (SAM) [11]. Perceived workload is measured with the NASA Task Load Index (NASA-TLX) [12], using the raw subscale scores rather than the weighted procedure to keep the post-condition assessment short. Simulator sickness is measured with the Simulator Sickness Questionnaire (SSQ) [13]. The STAI-6 and SAM are completed immediately before and after each condition; NASA-TLX is completed after each condition; the SSQ is completed before the session and again at debrief.

### C. Apparatus

EEG is recorded with a Muse S Athena headset (InteraXon, Toronto, Canada) with four dry electrodes at AF7, AF8, TP9, and TP10 and a native sampling rate of 256 Hz. OpenMuse streams the EEG and optional photoplethysmography (PPG) and inertial measurement unit (IMU) channels to LSL [4], [5]. The optional PPG and IMU channels are logged when available and used for quality control or secondary analysis; they are not required for the primary EEG pipeline. The headset is fitted according to the manufacturer's guidance, and the session does not begin until the live signal-quality display meets the pre-specified acceptance criterion 60/100.

The driving platform comprises a Logitech G29 wheel and pedals, the compatible Logitech Driving Force shifter, and a Playseat Challenge Actifit rig. Driving simulation uses MetaDrive [21], an open-source lightweight driving simulator that provides procedural road networks, traffic, and a Python API. The simulator renders the driving scenario and exposes event and telemetry data through the MetaDrive Python API and an LSL marker/telemetry adapter. Because MetaDrive's upstream steering-wheel controller supports Linux and macOS only, a Windows-compatible pygame controller was implemented for this study; force feedback was disabled so that the two conditions used identical hardware settings. When the telemetry interface is unavailable, the adapter falls back to G29 input logging at 50 Hz and manual markers entered by the experimenter. The fallback is treated as a lower-fidelity event source and is recorded in the session metadata.

Stimulus presentation, EEG acquisition, and event logging run on the same laboratory workstation: a Windows 10 workstation with an Intel Xeon E5-2678 v3 CPU, 34 GB RAM, and an AMD Radeon RX 580 4 GB GPU. The workstation clock is synchronised with the LSL clock at session start. The simulator adapter estimates the offset between the simulator clock and the LSL clock using a handshake marker at the beginning and end of each block; the offset is stored with the session so that event times can be corrected offline.

### D. Experimental Protocol

Each session lasts approximately 37 minutes and follows the timeline in Fig. 2. After consent, screening, and instrumentation, participants complete a two-minute eyes-open baseline and a two-minute eyes-closed baseline. The baselines provide subject-specific reference spectra and support the alpha-reactivity features. Participants then complete a short practice drive to become familiar with the wheel, pedals, shifter, and simulator dynamics. The practice data are not included in the primary analysis.

The two experimental conditions are six minutes of calm driving and six minutes of stressful driving. The stress block begins with a one-minute warm-up; the first minute is labelled separately and the remaining five minutes form the high-demand analysis window. The order is counterbalanced across participants: half complete calm first, half complete stress first. The calm condition uses a low-demand route with steady traffic and no unexpected events. The stressful condition uses a denser scenario with time pressure, lane changes, braking events, and auditory alerts, parameterised as the same procedural map and seed, traffic density 0.05 (calm) versus 0.45 (stress), and a visible five-minute timer. The route geometry and driving instructions are matched as closely as the simulator allows, so that differences between conditions are attributable to demand rather than to a different task. The experimenter remains outside the participant's field of view and does not prompt during the blocks except for safety interventions.

A short washout period separates the conditions. Questionnaires are completed after each condition, and the SSQ is repeated at debrief. The session ends with a structured debrief, removal of the headset, and a check for lingering simulator sickness. The exact timing of each block is recorded in the session log so that epoch-level analyses can use the observed rather than the nominal boundaries.

> **Fig. 2.** Experimental protocol. The session comprises consent and instrumentation, eyes-open and eyes-closed baselines, practice, counterbalanced calm and stressful driving blocks, questionnaires, washout, and debrief. Durations are approximate and are recorded in the session log.
>
> *Drafting note (remove before submission): place Fig. 2 at the top of the left column on page 3. A horizontal timeline with condition blocks and questionnaire icons is preferable to a table.*

Several controls are applied to reduce nuisance variability. Participants are asked to avoid caffeine, alcohol, and vigorous exercise for 24 hours for alcohol and recreational drugs, usual caffeine, normal sleep, a light meal, and no vigorous exercise for 2 hours before the session, and sessions are scheduled at similar times of day where possible. The experimenter follows a written script for headset fitting, instructions, and questionnaire administration. Room lighting and temperature are kept constant. These controls cannot eliminate time-of-day or order effects, but they are recorded so that sensitivity analyses can test their influence.

### E. Signal Processing

Raw EEG is processed separately for each channel to avoid spatial smearing across the four electrodes. Each channel is band-pass filtered between 1 and 45 Hz with a zero-phase Butterworth filter and notch-filtered at 50 Hz to suppress mains interference. The 45 Hz low-pass cutoff preserves the beta band and the lower gamma band while removing high-frequency muscle and equipment noise. No offline re-referencing is applied; asymmetry features are computed from homologous pairs in the native device configuration, and this choice is reported as a limitation.

Artifact rejection combines statistical thresholding with visual review. For each channel and epoch, the pipeline computes peak-to-peak amplitude, signal variance, kurtosis, and the ratio of power at the line frequency to neighbouring bins. Epochs exceeding pre-specified thresholds +/-100 uV peak-to-peak, robust z = 4, or line-noise ratio = 0.2 are flagged. The thresholds follow the logic of FASTER [14], adapted to a four-channel montage. Independent component analysis is not used: four channels provide insufficient spatial information for a stable decomposition, and rejecting contaminated epochs is more defensible than attempting to unmix sources that cannot be reliably separated. Flagged epochs are reviewed by the experimenter, and the rejection log is stored with the session. A participant is excluded from the primary analysis if fewer than 210 clean epochs remain in either condition, or if any channel fails the signal-quality criterion for the majority of the session.

Clean data are segmented into two-second epochs with a one-second hop (50% overlap). A two-second window provides adequate frequency resolution for the delta-to-gamma bands while retaining enough temporal resolution to track changes within a six-minute condition. Each epoch is detrended and windowed with a Hann taper. The PSD is estimated with Welch's method [15] using 50% overlapping segments, a 512-sample segment length at 256 Hz, and a frequency resolution of 0.5 Hz. Absolute band power is obtained by integrating the PSD over the band limits: delta 1–4 Hz, theta 4–8 Hz, alpha 8–13 Hz, beta 13–30 Hz, and gamma 30–45 Hz. Relative band power is the band power divided by the total power from 1 to 45 Hz. Both absolute and relative powers are log-transformed to reduce skew and stabilise variance before descriptive analysis; relative powers and derived ratios are the primary model inputs.

A composite signal-quality index (SQI) is computed for each channel and epoch from four components: the proportion of flat or clipped samples, the line-noise ratio, the ratio of high-frequency power to total power, and the deviation of the channel variance from its session median. The SQI is expressed on a 0–100 scale, with higher values indicating better quality. The dashboard displays the SQI per channel and a session-level summary. The pre-specified acceptance threshold is 60/100. When optional PPG or IMU data are available, they are used to flag motion-contaminated epochs and to provide secondary physiological context; they are not required for the primary model, so a missing optical channel does not invalidate the EEG analysis.

### F. Feature Extraction

The feature set combines spectral power, hemispheric ratios, and subject-specific normalisation. For each channel c and band b, the pipeline stores the log absolute power ln P(c,b) and the relative power RP(c,b) = P(c,b) / sum_b P(c,b). These features capture regional spectral shape without assuming that absolute power is comparable across participants.

The frontal theta/beta ratio is computed from the two anterior channels:

TBR = ((P_AF7,theta + P_AF8,theta) / 2) / ((P_AF7,beta + P_AF8,beta) / 2).  (1)

FAA is computed as the log difference in alpha power between the right and left anterior channels:

FAA = ln P_AF8,alpha − ln P_AF7,alpha.  (2)

With this convention, a positive FAA value indicates greater right-frontal alpha power and, under the alpha-inhibition interpretation, relatively greater left-frontal cortical activity [7]. The sign convention is stated explicitly because the literature is not uniform, and an unstated convention can reverse the interpretation of a result.

RASM and DASM are computed for the homologous pairs (AF7, AF8) and (TP9, TP10) across all five bands:

RASM(p,b) = ln(P_left(p),b / P_right(p),b).  (3)

DASM(p,b) = P_left(p),b / P_total,b − P_right(p),b / P_total,b.  (4)

where P_total,b = sum_c P(c,b) is the total power in band b across the four channels. RASM compresses extreme ratios through the logarithm, whereas DASM retains a linear, relative-power interpretation. The two indices are therefore complementary rather than redundant.

Alpha reactivity is quantified with two log contrasts. Resting reactivity compares eyes-closed and eyes-open baseline alpha:

AR_rest = ln mean_alpha_EC − ln mean_alpha_EO.  (5)

Task reactivity compares the eyes-open baseline with the driving condition:

AR_task = ln mean_alpha_EO − ln mean_alpha_task.  (6)

Here, EC and EO denote eyes closed and eyes open, respectively, and task denotes the driving condition. Positive values of AR_rest indicate higher alpha with eyes closed, which is the expected healthy pattern. Positive values of AR_task indicate alpha suppression during driving relative to the eyes-open baseline. Both contrasts are computed per participant, so they absorb some of the between-participant variability in absolute alpha power.

Baseline normalisation is applied to each feature using the eyes-open and eyes-closed baseline epochs:

z(i,f) = (x(i,f) − mean_base(i,f)) / (SD_base(i,f) + epsilon).  (7)

where i indexes the participant, f indexes the feature, and epsilon is a small constant that prevents division by zero. The mean and standard deviation are computed from the participant's baseline epochs only. This is an unsupervised, subject-specific transformation: it uses the test participant's baseline distribution but not the test labels. It is therefore reported separately from the supervised subject-calibration strategy in Section III-G.

The prototype's heuristic baseline combines four interpretable sub-scores with fixed weights:

S = 0.35 s(TBR) + 0.35 s(1 − alpha_sum) + 0.20 s(HF) + 0.10 s(slow).  (8)

where alpha_sum is the alpha-to-total power ratio, HF is the beta-to-alpha-plus-beta ratio, slow is the delta-plus-theta-to-total ratio, and s(.) is a fixed piecewise-linear mapping to [0,1] defined in the analysis configuration. The weights and anchors are not tuned on the study data. The score is converted to a binary decision with the threshold 50, selected within the training folds when the heuristic is compared with trained models. The heuristic is intentionally transparent: it provides an auditable reference against which the added value of supervised learning can be judged.

The resulting feature vector is deliberately modest in dimension relative to the number of available epochs. The primary model uses channel-wise relative band power, TBR, FAA, RASM and DASM for both pairs, the two alpha-reactivity contrasts, and the baseline z-scores. Absolute band power is stored for descriptive tables and sensitivity analyses but is not a primary model input, because it is more sensitive to electrode contact and amplifier gain. Feature selection, scaling, and any dimensionality reduction are fitted inside the training folds of the nested cross-validation. No feature is selected using the full dataset.

### G. Model and Validation

The primary classification target is the experimentally imposed condition: calm driving (class 0) and stressful driving (class 1). This label is independent of the EEG and is therefore not contaminated by the feature pipeline. A secondary, exploratory analysis relates the continuous anxiety index to the STAI-6 and SAM scores. The study does not use a data-derived anxiety threshold as the primary label, because doing so would make the classification target dependent on the same questionnaire data used to validate it.

Four model families are compared. The heuristic baseline is the fixed composite score in (8). Logistic regression uses L2 regularisation and balanced class weights. The random forest uses an ensemble of decision trees with balanced class weights [16]. The support vector machine (SVM) uses a radial basis function (RBF) kernel with probability estimates enabled [17]. The three trained models share the same feature matrix and the same outer splits, so differences in performance are attributable to the model rather than to different preprocessing. Hyperparameter grids, random seeds, and software versions are recorded in the analysis configuration logistic C in {0.01, 0.1, 1, 10}; SVM C in {0.1, 1, 10} with RBF gamma='scale'; random forest 500 trees with max depth in {4, 8, None}.

Model selection and evaluation use nested cross-validation with LOSO as the outer loop [8]. In each outer fold, one participant is held out entirely. The remaining participants form the training set, within which a group-aware inner cross-validation selects hyperparameters and, where applicable, the calibration method. For P0, all transformations that learn parameters from data—scaling, feature selection, and probability calibration—are fitted inside the training folds. P1 adds only the unlabelled baseline z-score in (7), which uses the test participant's baseline epochs but no labels. P2's subject-specific calibration map is fitted only on the held-out calibration block described below. The held-out participant is transformed with the fitted pipeline and predicted once. This procedure is repeated until every participant has served as the test subject exactly once. The pooled out-of-fold predictions are used for the primary metrics, and the distribution of fold-level metrics is reported as a measure of between-participant variability. This strict LOSO procedure applies to P0 and P1; P2 uses the deployment-style split described below.

Probability calibration is treated as part of the model, not as a post hoc cosmetic step. Logistic regression is often reasonably calibrated by construction, but SVM and random forest outputs can be overconfident. Platt scaling or isotonic regression is selected within the inner loop [18], and calibration is evaluated with the Brier score, calibration slope, calibration intercept, and a reliability diagram. The dashboard uses the calibrated probability as the model output and combines it with the SQI to produce a confidence indicator. The indicator is a research aid, not a diagnostic certainty.

Personalisation is evaluated at three levels. P0 is the population model: a single model trained on all training participants and applied to the held-out participant without subject-specific adjustment. P1 adds the baseline z-score transformation in (7), which adapts the features to the participant's resting state without using labelled test data. P2 adds a supervised subject-specific calibration step. The test participant's session is split into a calibration block 90 s per condition and an evaluation block. A calibration map is fitted to the calibration block and applied to the evaluation epochs. The calibration block is never used to fit the classifier or to select features, and the evaluation epochs are disjoint from it. P2 is therefore a deployment-style analysis rather than a strict LOSO fold. For this comparison, P0 and P1 are re-scored on the same evaluation block, and the result is reported separately. This design mimics a realistic deployment in which the system is calibrated once per driver and then used on subsequent epochs.

Feature-family ablation tests whether the qEEG constructs contribute to performance. Starting from the full feature set, the pipeline removes TBR, FAA, RASM/DASM, or the alpha-reactivity features one family at a time, and repeats the full P0 LOSO nested cross-validation. A band-power-only model and a ratio-only model provide additional reference points. Ablation is interpreted cautiously: correlated features can mask the importance of a removed family, and a small sample limits the precision of differences between ablations.

Performance is reported with balanced accuracy, macro F1, and the area under the receiver operating characteristic curve (AUROC). Balanced accuracy and macro F1 are included because they are less sensitive to class imbalance than raw accuracy; AUROC is included because it summarises discrimination across thresholds and is threshold-independent. Sensitivity, specificity, and the Brier score are reported as secondary metrics. Confidence intervals (CIs) are obtained with a participant-level cluster bootstrap [19], which resamples participants rather than epochs and therefore respects the hierarchical structure of the data. The number of bootstrap resamples is 1,000. A permutation test with 1,000 label permutations, performed within participant to preserve the pairing, assesses whether performance exceeds chance [20]. Model differences are evaluated with a paired bootstrap over participants; overlapping intervals are reported as inconclusive rather than as evidence of equivalence.

The analysis plan fixes the primary metric and the model comparison before the main analysis. No result is reported as a single best value without its uncertainty interval. A near-perfect result is treated as a leakage signal and triggers a manual audit of the split, the preprocessing order, and the calibration procedure before any claim is made. This policy is stated explicitly because perfect or near-perfect classification is common in small EEG studies and is rarely credible without an audit [8].

### H. Dashboard and Simulator Integration

The dashboard is organised around three modes. The setup and calibration mode guides the experimenter through participant registration, headset fitting, signal-quality inspection, baseline recording, questionnaire entry, and simulator checks. The live-session mode displays the filtered EEG traces, the PSD, the band powers, the anxiety index, the calibrated confidence, the per-channel SQI, the condition label, the elapsed time, and the event timeline. The review and report mode presents the session summary, questionnaire scores, feature plots, model outputs, event counts, and a generated PDF report.

The event timeline is a central design element rather than an optional chart. It aligns condition boundaries, simulator events, manual markers, questionnaire timestamps, and artifact flags on a common axis. This allows the reviewer to distinguish a genuine change in the anxiety index from a change caused by a lane-change event, a braking event, or a movement artifact. The timeline is also used to verify that the calm and stress blocks were delivered as intended and that no marker was lost.

Simulator integration is implemented through two paths. The preferred path uses an LSL adapter that receives event markers and telemetry from MetaDrive (version 0.3.0) and publishes them as LSL streams. The adapter maps simulator event codes to a documented vocabulary (condition start and end, event onset, lane departure, collision, questionnaire start and end, and manual annotation) and estimates the clock offset between the simulator and LSL. The fallback path logs the G29 wheel, throttle, brake, and shifter inputs at 50 Hz and relies on manual markers entered by the experimenter. The fallback is less precise, but it keeps the session usable when the simulator's telemetry interface is unavailable or unstable. The active path is recorded in the session metadata so that analyses can account for timing uncertainty.

The automatic PDF report is generated at the end of each session. It contains the participant code, date and time, software and firmware versions, headset and simulator configuration, session duration, per-channel SQI, questionnaire scores, the event timeline, a summary of the anxiety index and model output, and a research-use disclaimer. The report is intended for supervision, quality review, and participant debrief; it is not a clinical document. Data are stored locally, and the report contains only the pseudonymous study code.

System performance is evaluated with four practical measures: end-to-end latency from EEG sample to dashboard update, effective update rate, the proportion of dropped or duplicated samples, and the time required to generate the PDF. These measures are reported in Section IV-G. Formal usability testing with a validated instrument is left to future work; the present evaluation focuses on whether the dashboard supports the experimental workflow without introducing timing or data-loss problems.

### I. Statistical Analysis

The statistical analysis has four parts. First, the manipulation check compares calm and stress with a paired t-test when the difference scores are approximately normal and a Wilcoxon signed-rank test otherwise. Standardised effect sizes (Cohen's d_z or the rank-biserial correlation) are reported with exact p-values, and the normality check is pre-specified rather than chosen after inspecting the result.

Second, the feature analysis uses linear mixed-effects models with condition as a fixed effect and participant as a random intercept. This specification respects the repeated-measures structure and allows the between-participant variability to be estimated separately from the condition effect. Standardised coefficients and 95% CIs are reported, and the false discovery rate is controlled within each pre-specified feature family. The models are also refitted with NASA-TLX as a covariate in a sensitivity analysis, because workload and anxiety are expected to co-vary.

Third, the model comparison uses the pooled out-of-fold predictions described in Section III-G. Participant-level bootstrap CIs quantify the uncertainty of balanced accuracy, macro F1, and AUROC. A permutation test with 1,000 label permutations, performed within participant, tests whether each model exceeds chance. Differences between models are evaluated with a paired bootstrap over participants, and the analysis reports the proportion of bootstrap replicates in which one model exceeds another rather than relying only on overlapping CIs.

Fourth, the driving-performance analysis uses paired tests for the condition comparison and mixed-effects models for the association between the anxiety index and telemetry. Reaction-time distributions are inspected for skew before choosing a summary statistic, and collision counts are analysed as rates per minute. All tests use a two-sided alpha of 0.05, exact p-values are reported where possible, and effect sizes accompany every substantive claim.

Missing data are handled by complete-case analysis for the primary endpoint, with the number and reasons for missingness reported. A sensitivity analysis will examine whether the conclusions change when participants with incomplete data are excluded under alternative quality thresholds. Outcome labels are never imputed. The analysis will be implemented in Python with NumPy, SciPy, scikit-learn, and statsmodels; random seeds and software versions will be stored with the analysis configuration so that the results can be reproduced.

## IV. Results

The study results are not yet available. This section defines the reporting template that will be populated after data collection and analysis. No numerical value in this section is an empirical finding. Every `[RESULT]` entry must be replaced with a value computed from the final, locked analysis dataset, and every table must be regenerated from the same pipeline that produced the reported metrics. If a planned analysis cannot be completed, the table entry should read "not analysed" with a reason rather than being estimated.

### A. Data Quality and Analysable Sample

Table I summarises recruitment, retention, usable epochs, and per-channel signal quality. The analysis will report the number of participants recruited, the number who completed both conditions, and the number included in the primary analysis, with reasons for exclusion. Epoch rejection is reported separately for the calm and stress conditions because movement and task demands may differ between them. The per-channel SQI is summarised as a median with interquartile range (IQR), and the proportion of sessions with complete optional PPG or IMU data is reported for transparency.

**TABLE I. Data Quality and Analysable Sample**

| Metric | Calm | Stress | Overall |
|---|---|---|---|
| Participants recruited | — | — | [N] |
| Completed both conditions | — | — | [N] |
| Included in primary analysis | — | — | [N] |
| Usable epochs | [N] | [N] | [N] |
| Rejected epochs | [RESULT]% | [RESULT]% | [RESULT]% |
| AF7 SQI (0–100) | [RESULT] | [RESULT] | [RESULT] |
| AF8 SQI (0–100) | [RESULT] | [RESULT] | [RESULT] |
| TP9 SQI (0–100) | [RESULT] | [RESULT] | [RESULT] |
| TP10 SQI (0–100) | [RESULT] | [RESULT] | [RESULT] |
| Sessions with complete PPG/IMU | — | — | [N] |

*Values are placeholders. SQI is a composite signal-quality index; higher is better. Epoch rejection is the percentage of two-second epochs flagged by the artifact pipeline and not recovered on review. Percentages may not sum to 100 because of rounding.*

The text will report the observed rejection rate and identify any channel with systematically poorer quality. If a channel fails in a substantial proportion of sessions, the analysis will report a sensitivity analysis using the remaining channels rather than silently interpolating. With only four electrodes, channel loss is a material limitation, and the results must show how it was handled.

### B. Manipulation Check

Table II reports the self-report manipulation check. The calm and stress conditions are compared with paired tests, and standardised effect sizes are reported alongside p-values. The manipulation is considered successful if the stress condition produces higher STAI-6 state anxiety and higher SAM arousal with at least a moderate standardised effect, and if NASA-TLX workload is also higher. The latter is expected but is not treated as proof of anxiety, because workload and anxiety are correlated by design.

**TABLE II. Manipulation Check**

| Measure | Calm, M (SD) | Stress, M (SD) | Difference [95% CI] | p | Effect size |
|---|---|---|---|---|---|
| STAI-6 state anxiety | [RESULT] | [RESULT] | [RESULT] | [RESULT] | [RESULT] |
| SAM valence (1–9) | [RESULT] | [RESULT] | [RESULT] | [RESULT] | [RESULT] |
| SAM arousal (1–9) | [RESULT] | [RESULT] | [RESULT] | [RESULT] | [RESULT] |
| NASA-TLX workload | [RESULT] | [RESULT] | [RESULT] | [RESULT] | [RESULT] |

*Values are placeholders. M = mean; SD = standard deviation; CI = confidence interval. Higher STAI-6, SAM arousal, and NASA-TLX scores indicate greater anxiety, arousal, and workload, respectively. SAM valence is interpreted in the opposite direction. Effect sizes are standardised mean differences; the exact estimator will be stated in the analysis report. SSQ is reported descriptively as a safety/quality measure, not as a condition comparison.*

If the manipulation check fails, the model results will be interpreted as a test of task demand rather than anxiety, and the failure will be reported explicitly. A null or inconsistent manipulation check is informative: it would indicate that the stress scenario did not elicit the intended affective state, or that the questionnaires were not sensitive enough in this sample. The study will not relabel a workload effect as an anxiety effect.

### C. Feature Analysis

Table III reports condition effects for the pre-specified feature families. Linear mixed-effects models with condition as a fixed effect and participant as a random intercept are used for the primary feature analysis. Standardised effect sizes and false discovery rate (FDR)-adjusted p-values are reported. Because the sample is small, the discussion emphasises the direction and uncertainty of the effects rather than statistical significance alone.

**TABLE III. Condition Effects on qEEG Features**

| Feature | Calm, M (SD) | Stress, M (SD) | Standardised effect | FDR-adjusted p |
|---|---|---|---|---|
| TBR (AF7/AF8) | [RESULT] | [RESULT] | [RESULT] | [RESULT] |
| FAA (AF8-AF7 alpha) | [RESULT] | [RESULT] | [RESULT] | [RESULT] |
| RASM alpha (AF7/AF8) | [RESULT] | [RESULT] | [RESULT] | [RESULT] |
| DASM alpha (AF7/AF8) | [RESULT] | [RESULT] | [RESULT] | [RESULT] |
| RASM beta (TP9/TP10) | [RESULT] | [RESULT] | [RESULT] | [RESULT] |
| Alpha reactivity, rest | [RESULT] | [RESULT] | [RESULT] | [RESULT] |
| Alpha reactivity, task | [RESULT] | [RESULT] | [RESULT] | [RESULT] |

*Values are placeholders. M = mean; SD = standard deviation; FDR = false discovery rate. Positive standardised effects indicate higher feature values in the stress condition. FDR adjustment is applied within the pre-specified feature family. The table is a reporting template, not an empirical result.*

> **Fig. 3.** Participant-level distributions of selected qEEG features during calm and stressful driving. Each pair of points represents one participant; boxplots summarise the group. The figure is intended to show both the central tendency and the between-participant variability that motivates personalisation.
>
> *Drafting note (remove before submission): place Fig. 3 at the top of the right column on page 4. Use paired lines between calm and stress points, and keep the number of panels to four or fewer so that the figure remains legible in a single column.*

The feature analysis will also report the correlation between the EEG features and the questionnaire outcomes. These correlations are exploratory and are not used to select the primary features, because selecting features on the basis of their correlation with the outcome in the full dataset would leak information into the model evaluation.

### D. Model Performance

Table IV reports the primary model comparison. The heuristic baseline and the three trained models are evaluated on the same pooled out-of-fold predictions. Balanced accuracy, macro F1, and AUROC are reported with participant-level bootstrap confidence intervals. The Brier score is reported as a measure of probabilistic accuracy. Chance-level balanced accuracy and AUROC are 0.50.

**TABLE IV. Classification Performance Under LOSO Nested Cross-Validation**

| Model | Balanced accuracy [95% CI] | Macro F1 [95% CI] | AUROC [95% CI] | Brier score |
|---|---|---|---|---|
| Heuristic baseline | [RESULT] | [RESULT] | [RESULT] | [RESULT] |
| Logistic regression | [RESULT] | [RESULT] | [RESULT] | [RESULT] |
| SVM (RBF) | [RESULT] | [RESULT] | [RESULT] | [RESULT] |
| Random forest | [RESULT] | [RESULT] | [RESULT] | [RESULT] |

*Values are placeholders. CI = confidence interval. Metrics are computed from pooled out-of-fold predictions across LOSO folds; confidence intervals are obtained by participant-level cluster bootstrap. The heuristic threshold is selected within the training folds. A near-perfect result would trigger the leakage audit described in Section III-G before being reported.*

The text will state whether any model exceeded chance after permutation testing, whether the trained models outperformed the heuristic, and whether the differences between models were larger than the between-participant variability. If the confidence intervals overlap substantially, the appropriate conclusion is that the models are indistinguishable in this sample, not that one is superior. The per-fold spread will be reported alongside the pooled metrics.

> **Fig. 4.** Discrimination and calibration of the heuristic baseline and trained models under LOSO nested cross-validation. Panel (a) shows ROC curves with chance diagonal; panel (b) shows reliability diagrams with the diagonal representing perfect calibration. Curves are placeholders until the final analysis.
>
> *Drafting note (remove before submission): place Fig. 4 at the top of page 5 and span both columns if the two panels remain readable. Use the same colour and line style for each model across panels.*

### E. Personalisation and Ablation

Table V reports the personalisation comparison and the feature-family ablation. P0 is the population model, P1 adds baseline normalisation, and P2 adds supervised subject calibration using a held-out calibration block. The ablation rows remove one feature family at a time from the full model. The final column reports the change in AUROC relative to the full model, with a paired bootstrap confidence interval.

**TABLE V. Personalisation and Feature-Family Ablation**

| Configuration | Balanced accuracy | Macro F1 | AUROC | Change in AUROC vs full [95% CI] |
|---|---|---|---|---|
| P0: population (full feature set) | [RESULT] | [RESULT] | [RESULT] | — |
| P1: baseline-normalised | [RESULT] | [RESULT] | [RESULT] | [RESULT] |
| P2: subject-calibrated | [RESULT] | [RESULT] | [RESULT] | [RESULT] |
| Without TBR | [RESULT] | [RESULT] | [RESULT] | [RESULT] |
| Without FAA | [RESULT] | [RESULT] | [RESULT] | [RESULT] |
| Without RASM/DASM | [RESULT] | [RESULT] | [RESULT] | [RESULT] |
| Without alpha reactivity | [RESULT] | [RESULT] | [RESULT] | [RESULT] |

*Values are placeholders. CI = confidence interval. P0 and P1 use the strict LOSO evaluation. P1 uses only unlabelled baseline epochs. P2 is a deployment-style analysis: a labelled calibration block is held out from the evaluation epochs, never used to fit the classifier or select features, and P0/P1 are re-scored on the same evaluation block for this comparison. Ablation removes one feature family at a time and repeats the full P0 LOSO nested cross-validation.*

The personalisation analysis is expected to show a trade-off. Baseline normalisation may reduce between-participant variance at little cost, whereas supervised calibration may improve fit for some participants but requires a calibration session and can overfit when the calibration block is short. The study will report both the average effect and the participant-level variability; an average improvement that is driven by a small number of participants is not evidence of a general benefit.

### F. Driving Performance

Table VI reports the secondary driving-performance analysis. The metrics are derived from simulator telemetry: mean speed, speed variability, lane-position variability, steering reversal rate, time off-road, collision rate, and reaction time to scripted events. The calm and stress conditions are compared with paired tests, and the association between the anxiety index and each metric is examined with mixed-effects models. Driving performance is not the primary endpoint, but it provides a behavioural check on the manipulation and an ecological anchor for the EEG results.

**TABLE VI. Driving Performance by Condition**

| Metric | Calm | Stress | Difference [95% CI] | p | Effect size |
|---|---|---|---|---|---|
| Mean speed (km/h) | [RESULT] | [RESULT] | [RESULT] | [RESULT] | [RESULT] |
| Speed SD (km/h) | [RESULT] | [RESULT] | [RESULT] | [RESULT] | [RESULT] |
| Lane-position SD (m) | [RESULT] | [RESULT] | [RESULT] | [RESULT] | [RESULT] |
| Steering reversal rate (per minute) | [RESULT] | [RESULT] | [RESULT] | [RESULT] | [RESULT] |
| Time off-road (%) | [RESULT] | [RESULT] | [RESULT] | [RESULT] | [RESULT] |
| Collision rate (per minute) | [RESULT] | [RESULT] | [RESULT] | [RESULT] | [RESULT] |
| Reaction time to events (s) | [RESULT] | [RESULT] | [RESULT] | [RESULT] | [RESULT] |

*Values are placeholders. CI = confidence interval; SD = standard deviation. Metric definitions must match the telemetry exported by MetaDrive (version 0.3.0). Collision rate is expressed per minute to account for differences in exposure. Reaction time is defined as the interval between the event marker and the first appropriate control response, using the event-aligned timeline.*

A null behavioural effect would not invalidate the EEG analysis, but it would limit the interpretation. If the stress condition increases self-reported anxiety without changing driving performance, the result may indicate that participants prioritised vehicle control and absorbed the additional demand. If driving performance degrades without a corresponding change in anxiety, the result may indicate a workload or fatigue effect. The discussion will distinguish these possibilities rather than assuming that all changes are anxiety-related.

### G. Dashboard and System Performance

The dashboard evaluation reports end-to-end latency, effective update rate, dropped or duplicated samples, and PDF generation time. The values are summarised as medians with interquartile ranges across sessions. The number of sessions requiring manual marker correction is also reported, because it indicates how often the simulator adapter or fallback path failed to provide a complete event timeline.

In the placeholder reporting template, the median end-to-end latency was [RESULT] ms (IQR [RESULT]–[RESULT]), the effective update rate was [RESULT] Hz, [RESULT]% of samples were dropped or duplicated, and the PDF report was generated in [RESULT] s. Manual marker correction was required in [RESULT]% of sessions. These values must be computed from the final system logs; they are not estimates.

> **Fig. 5.** NeuroDrive live-session dashboard. The interface shows per-channel signal quality, filtered EEG traces, band powers, the anxiety index, calibrated confidence, the condition label, and the simulator event timeline.
>
> *Drafting note (remove before submission): place Fig. 5 at the top of the left column on page 5 or 6. Use a screenshot with readable labels and remove any participant-identifying information. A two-panel figure showing the live view and the review/report view is acceptable if the labels remain legible.*

The dashboard evaluation is deliberately narrow. It asks whether the interface supports the session workflow and whether the data path is reliable enough for the planned analysis. It does not claim that the interface improves driver safety or clinical outcomes. A formal usability study with a validated questionnaire and a larger participant pool is future work.

## V. Discussion

### A. Principal Findings and Interpretation

The study is designed to answer three questions: whether the calm and stressful driving conditions produce the intended change in self-reported anxiety, whether the qEEG features and trained models discriminate the conditions above chance, and whether personalisation and the integrated dashboard add practical value beyond a single-session prototype. Because the results are pending, the discussion states the conditions under which each outcome would be interpretable rather than asserting an outcome.

If the manipulation check succeeds, the feature analysis will show whether TBR, FAA, RASM/DASM, and alpha reactivity move in the directions reported in the literature. An increase in TBR and a decrease in alpha reactivity under stress would be consistent with greater cortical arousal and reduced attentional relaxation, but neither pattern would be specific to anxiety. A shift in FAA would be consistent with the approach-withdrawal account [7], although FAA effects are often small, context-dependent, and sensitive to montage and reference choices. Null FAA findings would therefore not invalidate the system; they would indicate that the four-electrode anterior montage is not sufficient to recover the effect in this sample.

The model comparison is designed to test whether supervised learning adds value beyond the transparent heuristic. If the trained models do not outperform the heuristic, the appropriate conclusion is that the added complexity is not justified in this sample, not that the heuristic is clinically valid. If the trained models outperform the heuristic but the confidence intervals are wide, the result is a promising signal for a larger study rather than a definitive finding. The same logic applies to personalisation: an average improvement that is driven by a few participants is not evidence of a general benefit, and a personalised model that requires a long calibration session may be less practical than a population model.

The dashboard and event-timeline components are evaluated as workflow and data-quality tools. Their value is not that they increase classification accuracy, but that they make the session reviewable, expose signal-quality problems, and preserve the relationship between EEG changes and driving events. If the dashboard reduces the time needed to identify bad channels or missing markers, that is a practical contribution even if the model results are modest.

### B. Implications

The main contribution of NeuroDrive is integration. Consumer EEG, driving simulation, qEEG feature extraction, personalisation, and reporting are each well established in isolation; the system combines them in a pipeline that a small laboratory can operate and audit. This is relevant for small-scale research and for teaching, where the cost and complexity of research-grade equipment can be prohibitive. The system also provides a template for event-aligned analysis: by storing condition boundaries, simulator events, and artifact flags on a common timeline, it makes it possible to ask whether an apparent anxiety change is associated with a specific driving event or with a movement artifact.

The personalisation analysis has a practical implication beyond classification accuracy. A driver-specific baseline or calibration block may be necessary because resting EEG spectra and electrode placement vary across individuals. At the same time, calibration adds a deployment burden and a leakage risk. The three-level comparison in this study is intended to make that trade-off explicit, so that future work can choose a calibration strategy on the basis of evidence rather than convenience.

The system is not a clinical diagnostic tool. An anxiety index derived from four dry electrodes cannot replace a structured clinical interview, and a false positive or false negative could have consequences if the output were used to make decisions about a driver's fitness. The dashboard therefore presents the output as a research estimate with a confidence indicator and a clear disclaimer. Any future deployment in a safety-critical context would require clinical validation, regulatory review, and a careful analysis of false-positive and false-negative costs.

### C. Limitations

The first limitation is the sensor montage. Four dry electrodes at AF7, AF8, TP9, and TP10 provide limited spatial coverage. They cannot support source localisation, a full scalp topographic analysis, or a reliable independent component decomposition. FAA is computed from AF7 and AF8 rather than the more common F3 and F4, which limits direct comparison with the FAA literature. TP9 and TP10 are temporal/parietal sites, not a substitute for a full posterior montage. The dry electrodes are also susceptible to motion, sweat, and contact changes during driving, and the headset provides limited contact-quality information compared with research-grade systems. These constraints are inherent to the device choice and are reported rather than hidden.

The second limitation is the sample size. Fifteen targeted participants and a minimum of twelve are adequate for an exploratory study but not for precise estimation of small effects. LOSO performance estimates from twelve participants have wide confidence intervals, and the between-participant variability may be as large as the effect of interest [8]. The study does not claim statistical power for small effects, and the discussion prioritises effect sizes and uncertainty over binary significance claims. The sample is also one of convenience, drawn from the IIUM community, and is not representative of the wider driving population.

The third limitation is the workload confound. The stressful condition is more demanding, and demand is correlated with anxiety, effort, and fatigue. NASA-TLX is used as a manipulation check and a covariate, but covariate adjustment cannot fully separate anxiety from workload when the two are experimentally entangled. A future design could orthogonalise affective valence and task demand, for example by comparing a demanding but enjoyable condition with a demanding and threatening condition. The present study treats the calm-versus-stress contrast as a pragmatic elicitation of a mixed anxiety-demand state, not as a pure manipulation of anxiety.

The fourth limitation is simulator validity. The Playseat Challenge Actifit and G29 constitute a fixed-base, consumer-grade rig. It lacks the vestibular and motion cues of high-fidelity simulators, and its visual and physical fidelity may change steering behaviour and arousal relative to real driving. Simulator sickness can also confound the stress condition, particularly if the stressful scenario involves more visual motion or rapid lane changes. The SSQ is used to monitor sickness, and sessions with significant sickness are flagged, but the study cannot eliminate the problem. The results should therefore be read as simulator-specific evidence, not as direct evidence about on-road driving [9].

The fifth limitation concerns construct validity. TBR, FAA, RASM/DASM, and alpha reactivity are not specific to anxiety. They index aspects of arousal, attention, and hemispheric balance that are shared with workload, fatigue, and emotional valence. The self-report instruments are short forms chosen for session feasibility, and they are not clinical interviews. The study can show that the system tracks the experimental conditions and the questionnaire scores, but it cannot establish that the EEG index measures anxiety as a clinical construct.

The sixth limitation concerns signal processing. The two-second Welch window provides a reasonable frequency resolution but smooths transient changes; a shorter window would improve temporal resolution at the cost of spectral stability. Artifact rejection is necessarily conservative with four channels, and rejecting epochs can bias the remaining sample if artifacts are correlated with the condition. The lack of ICA limits the separation of cortical activity from ocular and muscular sources. These choices are documented so that the analysis can be reproduced and the sensitivity of the results can be tested.

The seventh limitation concerns personalisation. P2 uses a labelled calibration block, which is realistic only if the deployment workflow includes a calibration session. The calibration block is short, and a short block may produce unstable subject-specific parameters. The study reports the participant-level variability of the personalisation effect, but it cannot determine the optimal calibration duration. A future study should vary the calibration duration and test whether the benefit persists over days or weeks.

The eighth limitation concerns order and time-on-task effects. Counterbalancing reduces the average order effect, but it does not eliminate carryover, fatigue, or practice. The washout period is short relative to the time scale of some affective responses. The session log records order and timing so that sensitivity analyses can test whether the condition effect depends on order, but the sample is too small for a well-powered interaction test.

### D. Threats to Validity

Internal validity is threatened by order effects, participant fatigue, instrumentation drift, and artifact rejection that differs between conditions. Counterbalancing, a fixed protocol, session-level quality metrics, and a rejection log mitigate these threats, but they do not remove them. The most serious internal threat is leakage in the model evaluation. The nested LOSO design, the separation of calibration data, and the leakage audit are intended to address this threat; the analysis will report the audit result alongside the performance metrics.

Construct validity is threatened by the mismatch between the experimental manipulation and the construct of anxiety. The calm and stress conditions differ in demand, novelty, and possibly frustration, not only in anxiety. The questionnaires provide converging evidence, but they are self-report and can be influenced by demand characteristics. The study therefore reports the manipulation check transparently and avoids relabelling a workload effect as an anxiety effect.

External validity is threatened by the sample, the simulator, and the laboratory setting. The results may not generalise to older drivers, experienced professional drivers, or real-world traffic. The fixed-base rig may not reproduce the vestibular and proprioceptive cues of a moving vehicle. The dashboard and headset are laboratory instruments, not consumer products designed for daily driving. These limitations are inherent to the scope of this project and are stated as directions for future work rather than as defects to be concealed.

Statistical conclusion validity is threatened by the small sample, multiple comparisons, and researcher degrees of freedom. The analysis plan fixes the primary metric and the model comparison in advance, reports confidence intervals, applies FDR correction to feature families, and uses permutation tests for above-chance performance. These measures reduce, but do not eliminate, the risk of an optimistic conclusion. The study will report all pre-specified analyses, including null results, and will not select the most favourable model after seeing the test data.

Ecological validity is limited by the laboratory environment. Real driving involves noise, vibration, temperature variation, social context, and unpredictable events that are absent from the simulator. The event-aligned dashboard is a step toward ecological relevance because it preserves the temporal relationship between EEG and driving events, but it does not reproduce the real-world sensory environment.

### E. Ethical and Deployment Considerations

The system processes physiological data that could reveal information about a driver's state. Even pseudonymised EEG can be sensitive, and the combination of EEG, driving performance, and questionnaire data increases the risk of re-identification if stored carelessly. The study stores data locally, uses study codes, and restricts access to the research team. Any future deployment would need a clear data-governance framework, informed consent for the specific use of the data, and a mechanism for participants to withdraw their data.

A second ethical issue is the interpretation of the output. An anxiety index displayed in a vehicle could be misunderstood as a diagnosis or as a basis for restricting a person's driving. The dashboard therefore presents the output as a research estimate, displays confidence and signal quality, and includes a disclaimer. The system does not issue alerts or take control of the vehicle. Future work should involve human factors research on how drivers and fleet managers interpret such indices, including the consequences of false positives and false negatives.

A third issue is fairness. EEG features and questionnaire responses can vary with age, sex, culture, and medication. A model trained on a small IIUM sample may not perform equitably for other groups. The study reports the sample composition and avoids claims of universal validity. Future work should test measurement invariance and model fairness across relevant subgroups before any deployment.

## VI. Conclusion and Future Work

This paper presented NeuroDrive, a MetaDrive-based, personalised EEG anxiety monitoring system for drivers. The system combines a Muse S Athena headset, OpenMuse/LSL acquisition, a Logitech G29 and Playseat rig, a qEEG feature pipeline, a leakage-controlled model comparison, and a three-mode dashboard with event-aligned reporting. The experimental protocol targets fifteen participants, with a minimum of twelve, in a within-subject calm-versus-stressful driving design with eyes-open and eyes-closed baselines and STAI-6, SAM, NASA-TLX, and SSQ measurements.

The results are pending. This draft specifies the analysis and reporting template but does not claim that the system discriminates anxiety, that any model achieves a particular accuracy, or that the dashboard improves driver safety. The validation protocol is designed to produce interpretable estimates with uncertainty intervals and to treat near-perfect performance as a leakage signal rather than a success. The system is a research instrument, not a clinical diagnostic tool.

Future work will proceed in four directions. First, the sample should be expanded and stratified to estimate between-participant variability and to test fairness across subgroups. Second, the sensing should be strengthened with additional EEG channels or a research-grade amplifier, and with multimodal signals such as PPG, electrodermal activity, and eye tracking. Third, the experimental design should orthogonalise anxiety and workload and should include a real-world or higher-fidelity driving condition to test ecological validity. Fourth, the model and dashboard should be developed toward explainable, on-device inference with adaptive calibration, while preserving the leakage controls and the ethical safeguards described in this paper. A larger, pre-registered study with clinical collaboration would be required before any claim of clinical utility.

## Acknowledgment

The authors thank [ACKNOWLEDGMENT]. This work was supported by [FUNDING SOURCE]. The authors acknowledge the Department of Computer Science, Kulliyyah of Information and Communication Technology, International Islamic University Malaysia, for laboratory support.

## References

[1] J. A. Healey and R. W. Picard, "Detecting stress during real-world driving tasks using physiological sensors," *IEEE Trans. Intell. Transp. Syst.*, vol. 6, no. 2, pp. 156–166, Jun. 2005.

[2] C. D. Katsis, N. Katertsidis, G. Ganiatsas, and D. I. Fotiadis, "Toward emotion recognition in car-racing drivers: A biosignal processing approach," *IEEE Trans. Syst., Man, Cybern. A, Syst. Humans*, vol. 38, no. 3, pp. 502–512, May 2008.

[3] O. E. Krigolson, C. C. Williams, A. Norton, C. D. Hassall, and F. L. Colino, "Choosing MUSE: Validation of a low-cost, portable EEG system for ERP research," *Front. Neurosci.*, vol. 11, Art. no. 109, Mar. 2017.

[4] C. Kothe et al., "The Lab Streaming Layer for synchronized multimodal recording," *bioRxiv*, Feb. 2024, doi: 10.1101/2024.02.13.580071.

[5] D. Makowski, "OpenMuse: Record and stream Muse S Athena signals with Python," GitHub repository, 2025. [Online]. Available: https://github.com/DominiqueMakowski/OpenMuse

[6] A. Angelidis, W. van der Does, L. Schakel, and P. Putman, "Frontal EEG theta/beta ratio as an electrophysiological marker for attentional control and its test-retest reliability," *Biol. Psychol.*, vol. 121, pp. 49–52, Dec. 2016.

[7] J. A. Coan and J. J. B. Allen, "Frontal EEG asymmetry as a moderator and mediator of emotion," *Biol. Psychol.*, vol. 67, no. 1–2, pp. 7–49, Oct. 2004.

[8] G. Varoquaux, "Cross-validation failure: Small sample sizes lead to large error bars," *NeuroImage*, vol. 180, pp. 68–77, Oct. 2018.

[9] R. A. Wynne, V. Beanland, and P. M. Salmon, "Systematic review of driving simulator validation studies," *Saf. Sci.*, vol. 117, pp. 138–151, Aug. 2019.

[10] T. M. Marteau and H. Bekker, "The development of a six-item short-form of the state scale of the Spielberger State-Trait Anxiety Inventory (STAI)," *Br. J. Clin. Psychol.*, vol. 31, no. 3, pp. 301–306, Sep. 1992.

[11] M. M. Bradley and P. J. Lang, "Measuring emotion: The Self-Assessment Manikin and the semantic differential," *J. Behav. Ther. Exp. Psychiatry*, vol. 25, no. 1, pp. 49–59, Mar. 1994.

[12] S. G. Hart and L. E. Staveland, "Development of NASA-TLX (Task Load Index): Results of empirical and theoretical research," in *Human Mental Workload*, P. A. Hancock and N. Meshkati, Eds. Amsterdam, The Netherlands: North-Holland, 1988, pp. 139–183.

[13] R. S. Kennedy, N. E. Lane, K. S. Berbaum, and M. G. Lilienthal, "Simulator Sickness Questionnaire: An enhanced method for quantifying simulator sickness," *Int. J. Aviat. Psychol.*, vol. 3, no. 3, pp. 203–220, 1993.

[14] H. Nolan, R. Whelan, and R. B. Reilly, "FASTER: Fully Automated Statistical Thresholding for EEG artifact Rejection," *J. Neurosci. Methods*, vol. 192, no. 1, pp. 152–162, Sep. 2010.

[15] P. D. Welch, "The use of fast Fourier transform for the estimation of power spectra: A method based on time averaging over short, modified periodograms," *IEEE Trans. Audio Electroacoust.*, vol. 15, no. 2, pp. 70–73, Jun. 1967.

[16] L. Breiman, "Random forests," *Mach. Learn.*, vol. 45, no. 1, pp. 5–32, Oct. 2001.

[17] C. Cortes and V. Vapnik, "Support-vector networks," *Mach. Learn.*, vol. 20, no. 3, pp. 273–297, Sep. 1995.

[18] A. Niculescu-Mizil and R. Caruana, "Predicting good probabilities with supervised learning," in *Proc. 22nd Int. Conf. Mach. Learn. (ICML)*, Bonn, Germany, 2005, pp. 625–632.

[19] B. Efron and R. J. Tibshirani, *An Introduction to the Bootstrap*. New York, NY, USA: Chapman & Hall, 1993.

[20] M. Ojala and G. C. Garriga, "Permutation tests for studying classifier performance," *J. Mach. Learn. Res.*, vol. 11, pp. 1833–1863, Jun. 2010.

[21] Q. Li, Z. Peng, L. Feng, Q. Zhang, Z. Xue, and B. Zhou, "MetaDrive: Composing diverse driving scenarios for generalizable reinforcement learning," *IEEE Trans. Pattern Anal. Mach. Intell.*, vol. 45, no. 3, pp. 3461?3475, Mar. 2023.

## Appendix A. Drafting and Production Notes (Remove Before Submission)

This appendix is not part of the manuscript. It records the status of the draft, the placeholders that require real data, the figure and table plan, and the checks that must be completed before the paper is transferred to the IEEE template.

### A.1. Status and Claim Boundaries

- **Results:** pending. No participant data have been analysed for this draft.
- **Ethics:** approval reference is a placeholder. Data collection must not be described as approved until the reference is available.
- **Simulator:** the software and telemetry interface are placeholders.
- **Implementation:** the draft describes the intended final system. Verify each feature against the final codebase before submission.
- **Clinical claim:** none. The paper explicitly states that NeuroDrive is a research instrument, not a diagnostic tool.
- **Accuracy claim:** none. The paper explicitly treats near-perfect performance as a leakage signal and requires an audit.

### A.2. Placeholder Register

| Placeholder | Location | Replacement |
|---|---|---|
| `[supervisor email]` | Title block | Dr. Dini's email address (student names, IDs, and emails are filled) |
| `[RECRUITMENT CHANNEL]` | Section III-B | Recruitment method and venues |
| `[ETHICS APPROVAL NUMBER]` | Section III-B | IIUM ethics approval reference |
| `60/100` | Sections III-C, III-E | Pre-specified signal-quality acceptance threshold |
| `MetaDrive (version 0.3.0)` | Sections III-C, IV-F | Final simulator name and version |
| `the MetaDrive Python API and an LSL marker/telemetry adapter` | Section III-C | Telemetry protocol, file format, or API |
| `50` | Sections III-C, III-H | Fallback input logging rate |
| `a Windows 10 workstation with an Intel Xeon E5-2678 v3 CPU, 34 GB RAM, and an AMD Radeon RX 580 4 GB GPU` | Section III-C | CPU, RAM, GPU, and operating system |
| `the same procedural map and seed, traffic density 0.05 (calm) versus 0.45 (stress), and a visible five-minute timer` | Section III-D | Traffic density, event schedule, speed limits, and route details |
| `24 hours for alcohol and recreational drugs, usual caffeine, normal sleep, a light meal, and no vigorous exercise for 2 hours` | Section III-D | Caffeine, alcohol, sleep, and exercise controls |
| `+/-100 uV peak-to-peak`, `robust z = 4`, `line-noise ratio = 0.2` | Section III-E | Final artifact thresholds |
| `210` | Section III-E | Pre-specified inclusion threshold |
| `50` | Sections III-F, III-G | Final heuristic threshold and selection rule |
| `logistic C in {0.01, 0.1, 1, 10}; SVM C in {0.1, 1, 10} with RBF gamma='scale'; random forest 500 trees with max depth in {4, 8, None}` | Section III-G | Final grids, seeds, and software versions |
| `90 s per condition` | Section III-G | Duration of the held-out calibration block |
| `1,000` | Section III-G | Final number of bootstrap resamples |
| `1,000` | Section III-G | Final number of label permutations |
| `[ACKNOWLEDGMENT]` | Acknowledgment | Names and contributions, with consent |
| `[FUNDING SOURCE]` | Acknowledgment | Grant or institutional support, or "none" |
| `[N]`, `[RESULT]`, `[RESULT: ...]` | Abstract, Section IV, tables | Values computed from the final locked analysis dataset |

### A.3. Figure and Table Plan

| Item | Caption or content | Placement | Status |
|---|---|---|---|
| Fig. 1 | System architecture | Top of right column, page 2; two-column span if legible | To create |
| Fig. 2 | Experimental protocol timeline | Top of left column, page 3 | To create |
| Fig. 3 | Participant-level feature distributions | Top of right column, page 4 | After analysis |
| Fig. 4 | ROC and calibration panels | Top of page 5; two-column span | After analysis |
| Fig. 5 | Dashboard screenshot | Top of left column, page 5 or 6 | After system freeze |
| Table I | Data quality and analysable sample | After Section IV-A | After analysis |
| Table II | Manipulation check | After Section IV-B | After analysis |
| Table III | Condition effects on qEEG features | After Section IV-C | After analysis |
| Table IV | Classification performance | After Section IV-D | After analysis |
| Table V | Personalisation and ablation | After Section IV-E | After analysis |
| Table VI | Driving performance | After Section IV-F | After analysis |

Figures should be supplied as vector graphics (PDF, EPS, or SVG) or as 300 dpi raster images. Figure labels should use 8-point Times New Roman. Table captions should appear above the table; figure captions should appear below the figure. Every figure and table must be cited in the text before it appears.

### A.4. Pre-Submission Checks

1. Replace every placeholder and run a search for `[`, `RESULT`, `TBD`, and `TODO`.
2. Verify the ethics approval number and the exact consent procedure.
3. Verify the simulator name, version, scenario parameters, and telemetry interface.
4. Confirm that every numerical value in Section IV is generated by the locked analysis pipeline.
5. Confirm that the heuristic threshold and all model hyperparameters were selected inside the training folds.
6. Confirm that P2 calibration data are disjoint from the evaluation epochs.
7. Confirm that the bootstrap resamples participants, not epochs.
8. Confirm that the permutation test preserves the within-participant pairing.
9. Check that every reference is cited in numerical order and that every citation has a matching reference.
10. Check that no sentence claims clinical diagnosis, 100% accuracy, or on-road validation.
11. Confirm that the title's use of "MetaDrive-based" is supported by the final evaluation; otherwise discuss an alternative wording with the supervisor.
12. Remove this appendix, drafting notes, and all comments before generating the final PDF.

### A.5. Note on Legacy Artifacts

The repository contains a legacy `artifacts/models/model_metrics.json` that reports perfect classification accuracy on a small, likely leakage-prone dataset. That file must not be cited, merged, or used as evidence in this paper. The validation protocol in Section III-G is specifically designed to avoid the failure mode that such a result usually indicates. If a near-perfect result appears in the final analysis, audit the split and preprocessing order before reporting it.
