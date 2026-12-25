# NeuroDrive FYP2 — Slide-by-Slide AI Generation Prompts

**Deck:** `NeuroDrive_FYP2_10Slide_Canva.pptx`  
**Format:** 10 slides · 16:9 · 9 min 30 s content + 30 s margin  
**Presenters:** Rusyaidi — Slides 1–6 (5:00) · Imran — Slides 7–10 (4:30)  
**Audience:** FYP2 examiners / supervisor  
**Purpose:** Recreate, restyle, or regenerate the deck with an AI slide tool while keeping every fact, required line, timing, and academic constraint exact.

---

## 1. How to Use These Prompts

1. Paste the **Global Design Prompt** first into your AI slide tool (Canva AI, Gamma, ChatGPT, Claude, etc.) or prepend it to any single-slide prompt.
2. Use each **per-slide prompt** as a self-contained block. Every prompt repeats the essential facts, constraints, required evidence, and speaker notes so it works standalone.
3. Attach or reference the real assets listed in Section 3. Never replace data screenshots or charts with fake/AI-generated dashboard images.
4. After generation, run the **Compliance Checklist** at the end.

**Meaning of “creative freedom”:** you have **complete creative authority over visual identity** — colour palette, typography, layout system, backgrounds, composition, iconography, illustration style, imagery, visual metaphors, decorative motifs, and chart styling. Only the locked wording, numbers, facts, evidence assets, slide structure, timing, legibility rules, and academic constraints below are fixed.

---

## 2. Global Design Prompt

> You are a senior presentation designer creating a Final Year Project 2 (FYP2) defence deck for **NeuroDrive**, a real-time EEG driver-anxiety research platform. The deck must feel credible, clear, confident, and honest about limitations — with a distinctive visual concept you invent.
>
> **Deck contract**
> - Exactly **10 slides**, 16:9 widescreen (13.333 × 7.5 in / 1920 × 1080).
> - Talk length: **9 min 30 s content + 30 s margin**. Presenters: Rusyaidi for Slides 1–6, Imran for Slides 7–10.
> - **One idea per slide**. Maximum **6 body lines of text** per slide (excluding the title; keep line count low).
> - Every piece of slide text must be **at least 24 pt**; never shrink text to make it fit — cut words instead. Hero numbers may be larger.
> - Readable in **4 seconds**. High contrast only: dark text on light or light text on dark. Strong hierarchy, clear margins, no text walls, no crowding.
>
> **Complete creative authority**
> - You have **full creative freedom over visual identity**: colour palette, typography, backgrounds, layout system, grid, illustration/photo/icon style, decorative motifs, chart styling, and overall mood.
> - Invent one cohesive visual concept for the whole deck before designing slides. Make it distinctive and memorable, suited to a modern research/engineering FYP defence — never generic template-work — while keeping every slide instantly legible and uncluttered.
> - Charts may be recreated in your own visual style, but every value, label, threshold, unit, and meaning must remain exact and legible (chart text ≥ 24 pt). Never show a numeric result without stating what it means.
> - You may crop or frame the provided real screenshots decoratively; do not replace them with generated mock-ups or alter their data content.
>
> **Academic honesty guardrails — non-negotiable**
> - Use only the real verified facts and numbers supplied below.
> - **Never invent** accuracy, precision, participant counts, p-values, model results, or fake data.
> - Do **not** claim the primary ML classifier was trained, validated, or accurate. The current dataset has **0 of 4 complete sessions eligible** under pre-registered quality rules (≥70% valid epochs and ≥300 s valid per condition), with a **minimum sample of 12 participants**.
> - The STAI-6 comparison is **descriptive only at N = 4**; make no significance claims.
> - The live anxiety estimate is a **quality-aware heuristic**, not a trained or clinically validated model. Make no clinical/diagnostic claims.
> - Keep the exact project title, names, matric numbers, Project ID, supervisor, programme, semester, and the three objective sentences unchanged wherever they appear.
> - Do not add extra slides, agenda slides, fake dashboards, fabricated charts, or unverified references.

---

## 3. Real Assets Library

Use these existing files as real evidence or data sources. The charts may be recreated in any visual style as long as values, labels, thresholds, and meanings stay exact; the screenshots must remain the real captures.

| Asset | Path | Used on |
|---|---|---|
| Existing deck (content baseline only — do not copy its visual style) | `NeuroDrive_FYP2_10Slide_Canva.pptx` | All slides |
| Funnel chart data: 21 sessions → 4 complete → 0 eligible | `artifacts/fyp_presentation/charts/funnel_21_4_0.png` | Slide 6 |
| STAI-6 mean bar chart data: 14.5 / 11.5 / 17.25 | `artifacts/fyp_presentation/charts/stai6_means.png` | Slide 7 |
| Valid-epoch % vs 70% threshold chart data | `artifacts/fyp_presentation/charts/valid_epochs_vs_70.png` | Slide 8 |
| Decorative EEG waveform reference (optional, title slide only) | `artifacts/fyp_presentation/charts/title_wave.png` | Slide 1 |
| Actual Review Library screenshot | `artifacts/fyp_presentation/screenshots/review_library.png` | Slide 6 |
| Actual Review Questionnaires panel screenshot | `artifacts/fyp_presentation/screenshots/review_questionnaires_panel.png` | Slide 7 |
| Actual Review session timeline screenshot | `artifacts/fyp_presentation/screenshots/review_session.png` | Slide 10 |
| Full speaker notes backup | `artifacts/fyp_presentation/SPEAKER_NOTES.md` | All slides |

---

## 4. Slide Prompts

---

### Slide 1 — Title (20 s · Rusyaidi)

**Copy-paste prompt**

> Design **Slide 1 of 10**, the title slide for the NeuroDrive FYP2 defence. Use the visual concept defined in the Global Design Prompt, or invent a cohesive new one. One idea: introduce the project and team. All slide text must be at least 24 pt.
>
> **LOCKED TEXT — use exactly, maintaining this information hierarchy:**
> - Project title: **NEURODRIVE: REAL-TIME DRIVING ANXIETY DETECTION USING EEG BIOSIGNALS**
> - Project ID: **17068D**
> - **Rusyaidi Bin Mohd Husni (2310491)**
> - **Muhamad Imran Husaini Bin Munshi (2314889)**
> - **Supervisor: Asst. Prof. Ts. Dr. Dini Oktarina Dwi Handayani**
> - **Programme: IIUM Computer Science (Data Science)**
> - **Semester: Sem 1 26/27**
>
> **Content emphasis:** Make the full project title the dominant hero element. Present the Project ID, both member names with matric numbers, supervisor, programme, and semester clearly with a logical reading order.
>
> **Creative freedom:** Full creative freedom over the title-card concept — typographic, editorial, abstract signal art, minimal, dimensional, illustrative, or anything else that feels distinctive and credible. If you include a waveform or signal motif, it must read as decorative art, not as a real data chart or result. Avoid stock photos of brains/doctors/glowing heads, extra taglines, external logos, or any text not listed above.
>
> **Hard constraints:** Exact title wording; all listed metadata present; every text run ≥ 24 pt; no invented claims; no extra content lines beyond the locked metadata; readable in 4 seconds; 16:9.
>
> **Speaker notes (put in notes pane):** “SLIDE 1 | TITLE | 20 s | Presenter: Rusyaidi — Good morning. We are Rusyaidi and Imran, presenting NeuroDrive, Project ID 17068D, supervised by Asst. Prof. Ts. Dr. Dini Oktarina Dwi Handayani. I will cover the overview, objectives and methodology. Imran will present the results, conclusion and working prototype.”

---

### Slide 2 — Overview / Introduction (40 s · Rusyaidi)

**Copy-paste prompt**

> Design **Slide 2 of 10**, an overview slide for the NeuroDrive FYP2 defence. Use the visual concept defined in the Global Design Prompt, or invent a cohesive new one. One idea: the problem, who it affects, and the proposed solution. All slide text must be at least 24 pt.
>
> **LOCKED CONTENT — three items with these exact labels and statements:**
> 1. **PROBLEM** — “Driver anxiety impairs attention and road safety.”
> 2. **WHO IT AFFECTS** — “Drivers and researchers need affordable, objective monitoring.”
> 3. **PROPOSED SOLUTION** — “NeuroDrive: consumer-EEG platform for real-time anxiety monitoring.”
>
> **Locked slide title:** **“Overview: Problem and Proposed Solution”**
>
> **Creative freedom:** Full creative freedom over how the three items are presented — cards, narrative panels, columns, editorial layout, visual metaphor, icons, diagrams, or any composition that makes the three-part story clear in 4 seconds. Emphasise the proposed solution; it must read as one clear line statement.
>
> **Hard constraints:** Use the three locked statements verbatim; no extra bullets, paragraphs, statistics, or claims; maximum 6 body lines; all text ≥ 24 pt; high contrast only; readable in 4 seconds; 16:9.
>
> **Speaker notes:** “SLIDE 2 | OVERVIEW / INTRODUCTION | 40 s | Presenter: Rusyaidi — Driver anxiety can reduce attention and decision-making and compromise road safety. Yet continuous anxiety assessment is usually tied to expensive clinical equipment, so it is difficult to study in realistic driving conditions. This affects drivers and researchers who need affordable, objective monitoring. NeuroDrive addresses this gap with a low-cost consumer-EEG platform. It records brain signals from a Muse headset, guides a structured driving-simulator session, collects timed self-reports, and provides review and analysis tools.”

---

### Slide 3 — Objectives (60 s · Rusyaidi)

**Copy-paste prompt**

> Design **Slide 3 of 10**, the Objectives slide for the NeuroDrive FYP2 defence. Use the visual concept defined in the Global Design Prompt, or invent a cohesive new one. One idea: exactly three objectives. All slide text must be at least 24 pt.
>
> **LOCKED CONTENT — exactly these three one-line objectives, each starting with one verb:**
> 1. **To design** a consumer-EEG driving-anxiety collection protocol.
> 2. **To develop** a real-time monitoring and questionnaire platform.
> 3. **To evaluate** signal quality and classification feasibility.
>
> Add the supporting line: **“Each objective returns as a results slide title (Slides 6–8).”**
>
> **Locked slide title:** **“Objectives”**
>
> **Creative freedom:** Full creative freedom over layout and visual treatment — editorial columns, numbered sequence, timeline, oversized numerals, custom iconography, colour, type, or any composition that keeps the three objectives instantly scannable. You may highlight the leading verbs (“To design”, “To develop”, “To evaluate”) in bold or a contrasting treatment.
>
> **Hard constraints:** Exactly 3 objectives — not 2, not 4. Each objective stays one line with one leading verb. Keep exact wording. Do not add a fourth objective, scope creep, extra sub-bullets, or fake metrics. All text ≥ 24 pt; readable in 4 seconds; 16:9.
>
> **Speaker notes:** “SLIDE 3 | OBJECTIVES | 60 s | Presenter: Rusyaidi — This project has exactly three objectives. First, to design a consumer-EEG driving-anxiety collection protocol. The protocol covers eye baselines, emotion tasks, calm and stress driving in the simulator, and questionnaires at fixed times. Second, to develop a real-time monitoring and questionnaire platform. This includes the live dashboard, the in-game HUD, timed questionnaire gates, and the Review application with export and analysis tools. Third, to evaluate signal quality and classification feasibility. Using pre-registered quality rules, we assess whether the collected EEG can support a valid calm-versus-stress classifier. Each objective returns as the title of one of our three results slides.”

---

### Slide 4 — Methodology: System Development Flow (60 s · Rusyaidi)

**Copy-paste prompt**

> Design **Slide 4 of 10**, a methodology slide showing the **system development flow** for NeuroDrive. Use the visual concept defined in the Global Design Prompt, or invent a cohesive new one. One idea: the four-step engineering workflow. All slide text must be at least 24 pt.
>
> **LOCKED SLIDE TITLE:** **“Methodology: System Development Flow”**
>
> **REQUIRED VISUAL EVIDENCE — a flow diagram made of boxes and arrow connectors only, containing these labels in order:**
> **Requirements → Design → Build → Test**
>
> **Creative freedom:** Full creative freedom over the diagram’s visual language — horizontal, vertical, curved, stepped, isometric, chevron, pipeline, or playful engineering metaphor. Explore shape, colour, typography, icons, line work, depth, texture, and composition. Icons that pictorially represent each phase are welcome as long as they add no extra text.
>
> **Hard constraints:** Boxes and arrows only; no paragraphs, bullet lists, or extra descriptive text on the slide. Labels exactly Requirements, Design, Build, Test, in that order. Do not add extra phases or steps. All text ≥ 24 pt; readable in 4 seconds; 16:9.
>
> **Speaker notes (details for the presenter, not extra slide text):** “SLIDE 4 | METHODOLOGY: SYSTEM DEVELOPMENT FLOW | 60 s | Presenter: Rusyaidi — The system methodology followed four phases. Requirements defined the hardware and research needs: four-channel Muse S Athena EEG at 256 hertz, City Car Driving 2.0 with a Logitech G29 wheel, and timed self-report questionnaires. Design specified the twenty-three-stage protocol, the signal-quality gates, and the questionnaire gates. Build delivered the signal-processing pipeline, live dashboard, HUD overlay, Review application, and study analysis pipeline. Test verified the platform with one hundred and twenty-seven automated tests covering protocol timing, questionnaire scoring, audio cues, signal checks, artifact rejection, exports, and the study model; all tests pass. We also ran hardware and diagnostic checks during setup.”

---

### Slide 5 — Methodology: Study and Evaluation Flow (60 s · Rusyaidi)

**Copy-paste prompt**

> Design **Slide 5 of 10**, a methodology slide showing the **study and evaluation flow** for NeuroDrive. Use the visual concept defined in the Global Design Prompt, or invent a cohesive new one. One idea: the five-step participant-to-dataset journey. All slide text must be at least 24 pt.
>
> **LOCKED SLIDE TITLE:** **“Methodology: Study and Evaluation Flow”**
>
> **REQUIRED VISUAL EVIDENCE — a flow diagram of five boxes connected by arrows, containing these labels in this order:**
> **Setup → 23-Stage Protocol → EEG Epoching → Timed Questionnaire → Export & LOSO**
>
> Add the bottom line: **“Platform: Muse S Athena · City Car Driving 2.0 · Logitech G29”**.
>
> **Creative freedom:** Full creative freedom over the diagram’s visual language — chevron timeline, metro-line journey, pipeline, numbered stage sequence, isometric path, illustrated flow, or any other compelling composition. You may wrap labels onto two lines where needed and use simple pictorial icons without adding extra text.
>
> **Hard constraints:** Flow diagram with boxes and arrows only; no paragraphs on the slide. Keep the five stage names and their order; no extra stages. Do not add invented durations or metrics. All text ≥ 24 pt; readable in 4 seconds; 16:9.
>
> **Speaker notes (details for the presenter, not extra slide text):** “SLIDE 5 | METHODOLOGY: STUDY AND EVALUATION FLOW | 60 s | Presenter: Rusyaidi — The study methodology follows the participant and data flow shown here. In Setup, the participant is briefed, consented, and the headset is checked. The 23-Stage Protocol then runs eye baselines, emotion videos, and calm and stress driving scenarios in City Car Driving 2.0, with spoken buffers between stages. EEG Epoching converts raw recordings into two-second epochs with one-second steps and rejects artifacts. Timed Questionnaires prompt Form A before setup, STAI-6 and SAM at baseline, immediately after each drive, and at session end. Finally, Export and the LOSO Plan freeze eligible sessions into a participant-level dataset for leave-one-participant-out validation, requiring at least twelve participants.”

---

### Slide 6 — Results: Objective 1 (60 s · Rusyaidi)

**Copy-paste prompt**

> Design **Slide 6 of 10**, the first results slide for the NeuroDrive FYP2 defence. Use the visual concept defined in the Global Design Prompt, or invent a cohesive new one. One idea: evaluate the collection protocol design. All slide text must be at least 24 pt.
>
> **LOCKED TITLE (exact):** **“To design a consumer-EEG driving-anxiety collection protocol.”**
>
> **LOCKED BODY LINES — four lines, each number paired with its meaning:**
> - **21** sessions recorded — collection workflow operational.
> - **4** completed all 5 timed questionnaire gates — live flow works.
> - **0** eligible — signal quality blocks model training.
> - **Meaning:** protocol delivered; usable labelled data still limited.
>
> **REQUIRED VISUAL EVIDENCE:**
> - A chart showing the session attrition with these exact values and labels: **Sessions recorded = 21**, **All 5 timed gates = 4**, **Eligible for model = 0**. You may use `artifacts/fyp_presentation/charts/funnel_21_4_0.png` as-is or recreate the chart in any original visual style (funnel, drop-off graphic, stage bars, or another data story) with the same exact values and labels; chart text ≥ 24 pt.
> - The real Review Library screenshot (`artifacts/fyp_presentation/screenshots/review_library.png`), presented with the caption **“Actual Review Library screen”** in at least 24 pt. The screenshot shows 0 Ready across 21 sessions. Do not fabricate or alter its data content.
>
> **Creative freedom:** Full creative freedom over composition, colour, typography, chart style, framing of the screenshot, visual metaphors, texture, and layout. You could treat the numbers as a dramatic drop-off story or a clean research-figure narrative. The number 0 and the real screenshot together must make “0 eligible” instantly obvious.
>
> **Hard constraints:** Do not invent accuracy or model results. Do not add participant names to the slide. Keep “21 sessions recorded” as recorded sessions (they include pilot/test runs), not 21 unique participants. Keep to the four locked body lines plus the screenshot caption; no extra bullet points or claims. All text ≥ 24 pt; readable in 4 seconds; 16:9.
>
> **Speaker notes:** “SLIDE 6 | RESULTS: OBJECTIVE 1 | 60 s | Presenter: Rusyaidi — For Objective 1, the collection protocol was implemented and used across twenty-one recorded sessions, including pilot and test runs. The Review Library on the right shows the current audit: zero sessions are Ready. Four sessions completed all five timed questionnaire gates: pre-session, baseline, post-stress, post-calm, and post-session. Their segment labels were recovered from the actual protocol markers, not re-entered by hand. However, zero sessions reached Ready status because none passed the pre-registered data-quality rules. The meaning is clear: the protocol is delivered and the collection workflow operates, but usable labelled data is still limited by signal quality. The next slides show the questionnaire trend and the quality measurements behind this result.”

*Data notes (for verification): the four complete sessions are `aiman`, `jemansyahmadi`, `syahmiwajdi_2`, and `Mansur`; segment labels were repaired from actual protocol markers. Source: `reports/study_readiness_report.md` and `reports/study_readiness_sessions.csv`.*

---

### Slide 7 — Results: Objective 2 (60 s · Imran)

**Copy-paste prompt**

> Design **Slide 7 of 10**, the second results slide for the NeuroDrive FYP2 defence. Use the visual concept defined in the Global Design Prompt, or invent a cohesive new one. One idea: evaluate the real-time monitoring and questionnaire platform. All slide text must be at least 24 pt.
>
> **LOCKED TITLE (exact):** **“To develop a real-time monitoring and questionnaire platform.”**
>
> **LOCKED BODY LINES — four lines:**
> - **Delivered:** live dashboard, HUD, Review wizard and timed gates.
> - **Verified:** 127 automated tests pass.
> - **STAI-6 (N=4):** stress 17.25 vs calm 11.5; higher in 4/4.
> - **Meaning:** platform works; questionnaire trend is descriptive only.
>
> **REQUIRED VISUAL EVIDENCE:**
> - A chart of mean STAI-6 scores for the four complete sessions: **Baseline 14.5**, **Calm 11.5**, **Stress 17.25**. You may use `artifacts/fyp_presentation/charts/stai6_means.png` as-is or recreate it in any original visual style with the same exact values: y-axis labelled “STAI-6 score”, 0–24 scale, values shown for the three conditions, chart text ≥ 24 pt. Do not imply statistical significance.
> - The real Review Questionnaires panel screenshot (`artifacts/fyp_presentation/screenshots/review_questionnaires_panel.png`), showing the five timed questionnaire gates marked Done and “timing verified”. Present it as real evidence; you may frame/crop decoratively without changing its content.
>
> **Creative freedom:** Full creative freedom over layout, colour, typography, chart design, screenshot treatment, annotations, background, and overall composition. Explore split-screen, layered UI, editorial data story, or any visual approach that keeps the chart and real screenshot prominent and legible.
>
> **Hard constraints:** The STAI-6 result is descriptive only, N = 4; never claim statistical significance, clinical relevance, or model accuracy. Keep “127 automated tests pass”. Keep chart values exact (mean baseline 14.5, calm 11.5, stress 17.25; post-stress > post-calm in 4/4). Do not add extra charts or claims. All text ≥ 24 pt; readable in 4 seconds; 16:9.
>
> **Speaker notes:** “SLIDE 7 | RESULTS: OBJECTIVE 2 | 60 s | Presenter: Imran — For Objective 2, the platform was delivered with a live dashboard, HUD, Review wizard, and timed questionnaire gates. Timing metadata confirms when each form was completed live, and the Review view marks timing as verified. One hundred and twenty-seven automated tests pass, covering protocol timing, scoring, audio, signal checks, and exports. The chart shows mean STAI-6 scores for the four complete sessions: baseline fourteen point five, calm eleven point five, and stress seventeen point two five. Post-stress anxiety was higher than post-calm in all four sessions. This is descriptive only at N equals four; we make no significance claim. The meaning: the platform works, and the questionnaire trend is encouraging but preliminary.”

*Data notes (for verification): individual session STAI-6 (baseline / stress / calm): aiman 16/13/12; jemansyahmadi 15/19/13; syahmiwajdi_2 12/19/9; Mansur 15/18/12. Means: baseline 14.5, stress 17.25, calm 11.5. Stress > calm in 4/4. Source: `reports/study_readiness_report.md`.*

---

### Slide 8 — Results: Objective 3 (60 s · Imran)

**Copy-paste prompt**

> Design **Slide 8 of 10**, the third results slide for the NeuroDrive FYP2 defence. Use the visual concept defined in the Global Design Prompt, or invent a cohesive new one. One idea: evaluate signal quality and classification feasibility. All slide text must be at least 24 pt.
>
> **LOCKED TITLE (exact):** **“To evaluate signal quality and classification feasibility.”**
>
> **REQUIRED VISUAL EVIDENCE:**
> - A grouped comparison chart showing valid-epoch percentage against the **70% threshold** for the four complete sessions:
>   - **Mansur:** stress 60.2%, calm 46.7%
>   - **syahmiwajdi_2:** stress 43.0%, calm 33.9%
>   - **jemansyahmadi:** 0% valid in both conditions
>   - **aiman:** 0% valid in both conditions
>   - Include a clear legend distinguishing Stress and Calm, a prominent line/marker at 70% labelled **“70% threshold”**, a 0–100 scale, and all chart text ≥ 24 pt. You may use `artifacts/fyp_presentation/charts/valid_epochs_vs_70.png` as-is or recreate it in any original visual style with the same exact data.
> - A clear callout containing **“0 / 4”** (large), **“eligible”**, and **“12 participants minimum”**.
>
> **LOCKED BODY LINES — three lines:**
> - **Rule:** ≥70% valid epochs and ≥300 s valid per condition.
> - **Best:** Mansur 60.2% stress / 46.7% calm; AF7/TP10 noisy in all 4.
> - **Meaning:** no valid classifier can be trained; no accuracy reported.
>
> **Creative freedom:** Full creative freedom over visual language — a “quality gate” metaphor the bars fail to cross, a scorecard, an editorial research-figure spread, bold data storytelling, custom iconography, colour, texture, type, and composition. Keep the 70% threshold prominent and the 0/4 callout dramatic but tasteful and factual, not alarmist.
>
> **Hard constraints:** Never display a classification accuracy, F1, AUC, sensitivity, or model performance number. Do not imply an ML model was trained. Keep the pre-registered rule exact (≥70% valid epochs, ≥300 s valid per condition) and the minimum sample of 12. Chart values must be exact; AF7/TP10 noisy in all four new sessions; all four new sessions were started using the signal-quality override (use in notes; optional on slide only if it does not add a 7th line). Keep to the three locked body lines plus the required callout; no extra claims. All text ≥ 24 pt; readable in 4 seconds; 16:9.
>
> **Speaker notes:** “SLIDE 8 | RESULTS: OBJECTIVE 3 | 60 s | Presenter: Imran — For Objective 3, we evaluated signal quality against the pre-registered rule: at least seventy percent valid epochs and at least three hundred seconds of valid data in each condition. The chart shows valid-epoch percentages for the four complete sessions. Two sessions had zero valid epochs. The best session reached sixty point two percent in stress and forty-six point seven percent in calm. AF7 and TP10 were noisy, and all four new sessions were started using the signal-quality override. Zero of four sessions were eligible, and the minimum sample is twelve participants. The meaning: a valid primary classifier cannot be trained on this dataset, so no accuracy is reported.”

*Data notes (for verification): offline valid epochs from the readiness report — aiman STRESS 0/413 (0.0%), CALM 0/299 (0.0%); jemansyahmadi STRESS 0/299 (0.0%), CALM 0/278 (0.0%); syahmiwajdi_2 STRESS 128/298 (43.0%), CALM 87/257 (33.9%); Mansur STRESS 180/299 (60.2%), CALM 141/302 (46.7%). 0 sessions pass. All four used `SIGNAL_CHECK_OVERRIDE`; AF7/TP10 noisy. Source: `reports/study_readiness_report.md`.*

---

### Slide 9 — Conclusion (60 s · Imran)

**Copy-paste prompt**

> Design **Slide 9 of 10**, the Conclusion slide for the NeuroDrive FYP2 defence. Use the visual concept defined in the Global Design Prompt, or invent a cohesive new one. One idea: what was achieved, what the project contributes, and what comes next. All slide text must be at least 24 pt.
>
> **LOCKED CONTENT — three items with one label and one statement each:**
> 1. **ACHIEVED** — “End-to-end EEG protocol, dashboard, HUD, and review pipeline.”
> 2. **CONTRIBUTION** — “A quality-controlled platform and transparent feasibility audit.”
> 3. **NEXT** — “Fix electrode contact; collect 12–15 eligible participants; train LOSO.”
>
> **Locked slide title:** **“Conclusion”**
>
> **Creative freedom:** Full creative freedom over visual treatment — outcome board, closing roadmap, editorial closing statement, three-column layout, icons, illustration, colour, typography, texture, or any composition that gives the three items a clear hierarchy and a confident finish. Keep the labels exact and the statements intact. Avoid extra slogans or thank-you text.
>
> **Hard constraints:** Use the three locked statements verbatim (one line each where possible; if a statement must wrap, never shrink below 24 pt). Do not claim the ML model was completed — the next step is to collect eligible data and then train/validate LOSO. Do not invent numbers beyond 12–15 eligible participants. All text ≥ 24 pt; readable in 4 seconds; 16:9.
>
> **Speaker notes:** “SLIDE 9 | CONCLUSION | 60 s | Presenter: Imran — In conclusion, the project achieved a complete end-to-end EEG collection and monitoring platform: the protocol, dashboard, HUD, timed questionnaires, review, export, and analysis pipeline. The contribution is a quality-controlled research platform and a transparent feasibility audit that shows exactly where the data-quality barrier occurs. Next, electrode contact must be improved, and the signal gate should be enforced without overrides. Then twelve to fifteen eligible participants can be collected before training and validating the pre-registered leave-one-participant-out classifier. The original primary objective remains open, but it is now properly instrumented and honestly evaluated, and the system is ready to collect a valid dataset.”

---

### Slide 10 — Working Prototype (1 min 30 s · Imran)

**Copy-paste prompt**

> Design **Slide 10 of 10**, the Working Prototype slide for the NeuroDrive FYP2 defence. Use the visual concept defined in the Global Design Prompt, or invent a cohesive new one. This must be a **single clear full-slide photo/screenshot of the real working prototype with one caption**. One idea: show the actual system running. All slide text must be at least 24 pt.
>
> **REQUIRED VISUAL EVIDENCE:** Use the real Review session screenshot `artifacts/fyp_presentation/screenshots/review_session.png` as an edge-to-edge full-bleed 16:9 hero image. It shows the NeuroDrive Review interface with timeline, anxiety estimate, band-power features, G29 steering/brake traces, protocol markers, questionnaire markers, and labelled Stress/Calm segments. Do not replace it with a generated mock-up; do not fabricate data; do not blur or crop away key UI regions.
>
> **LOCKED CAPTION — one short line:** **“Working Prototype — NeuroDrive Review timeline and labels”** (at least 24 pt).
>
> Add a small **“10 / 10”** slide number at bottom-right (at least 24 pt).
>
> **Creative freedom:** Full creative freedom over how the full-bleed screenshot is framed and how the caption is integrated — elegant caption bar, floating label, typographic treatment, subtle vignette, lighting/glow, or any clean treatment that keeps the real screenshot crisp, dominant, and unobstructed. The screenshot must remain the single clear hero image; no additional images, callouts, annotations, or headings.
>
> **Hard constraints:** Single full-slide screenshot; real capture unaltered and legible; caption exact; all slide text ≥ 24 pt; no model accuracy claims or extra headings; 16:9.
>
> **Speaker notes:** “SLIDE 10 | WORKING PROTOTYPE | 90 s | Presenter: Imran — This is the working prototype: the NeuroDrive Review interface for a real recorded session. The timeline on the left shows the anxiety estimate, band-power features, G29 steering and brake traces, and protocol markers, including questionnaire gates and the signal-quality override. The right panel shows the two labelled driving segments, stress and calm, recovered from the protocol markers. [Live demo: switch to the live dashboard and show the session controls, protocol view, channel-quality panel, and a questionnaire gate; then return to Review and show the readiness view.] In a live session, the dashboard waits at the signal-quality gate and at each timed questionnaire, and saves every response with a timestamp. The Review app then verifies timing and supports export. This demonstrates a complete working workflow, even though the primary classifier is blocked by current signal quality. If the live demo is unavailable, this full-screen capture is the fallback. Thank you.”

---

## 5. Compliance Checklist (Verify After Generation)

- [ ] Exactly **10 slides**, 16:9.
- [ ] **Slide 1** contains exact title, Project ID `17068D`, both member names + matric numbers, supervisor, programme, semester.
- [ ] **Slide 2** states problem, who it affects, and the proposed solution in one line.
- [ ] **Slide 3** has exactly **3 objectives**, one line each, one leading verb each (`To design`, `To develop`, `To evaluate`).
- [ ] **Slides 4–5** are box-and-arrow flow diagrams with **no paragraphs**.
- [ ] **Slides 6–8** use the exact objective sentences as titles.
- [ ] **Slides 6–8** include real charts / baseline comparisons and real working screenshots; every number has meaning stated.
- [ ] **Slide 6** says 21 recorded sessions, 4 completed all 5 timed gates, 0 eligible — and explains the meaning.
- [ ] **Slide 7** shows mean STAI-6 (baseline 14.5, calm 11.5, stress 17.25, N = 4, descriptive only, stress > calm in 4/4) and 127 passing tests.
- [ ] **Slide 8** shows valid-epoch chart vs 70% threshold, 0/4 eligible, minimum sample 12, AF7/TP10 noisy, no accuracy reported.
- [ ] **Slide 9** covers Achieved / Contribution / Next.
- [ ] **Slide 10** is a single full-slide working-prototype screenshot with caption.
- [ ] **No model accuracy** or fabricated metric appears anywhere.
- [ ] **No clinical claim** or implication that the heuristic is a validated model.
- [ ] **Speaker notes** exist on every slide; timings sum to **9:30** (Rusyaidi 5:00, Imran 4:30), leaving 0:30 margin.
- [ ] **All slide text ≥ 24 pt**; max 6 body lines per slide; high contrast; one idea per slide; readable in 4 seconds.
- [ ] **Real assets** used for data evidence (charts, screenshots); no fabricated dashboard or fake data.

---

## 6. Quick Timing Map

| Slide | Section | Time | Presenter |
|---:|---|---:|---|
| 1 | Title | 20 s | Rusyaidi |
| 2 | Overview / Introduction | 40 s | Rusyaidi |
| 3 | Objectives | 60 s | Rusyaidi |
| 4 | Methodology: System Development Flow | 60 s | Rusyaidi |
| 5 | Methodology: Study and Evaluation Flow | 60 s | Rusyaidi |
| 6 | Results: Objective 1 | 60 s | Rusyaidi |
| 7 | Results: Objective 2 | 60 s | Imran |
| 8 | Results: Objective 3 | 60 s | Imran |
| 9 | Conclusion | 60 s | Imran |
| 10 | Working Prototype | 90 s | Imran |
| | **Content total** | **9:30** | |
| | **Margin** | **0:30** | |
| | **Grand total** | **10:00** | |
