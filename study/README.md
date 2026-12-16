# NeuroDrive Study Pack

**Project:** NeuroDrive — EEG-based driver anxiety monitoring in a driving simulator
**Programme:** IIUM Computer Science (Data Science), Final Year Project 2
**Status:** Draft v0.1 — for supervisor, ethics, and pilot review
**Ethics approval:** `[ETHICS APPROVAL NO.]`

> **Simulator update:** the active simulator is City Car Driving 2.0 with the
> NeuroDrive HUD. MetaDrive references below are historical; see
> [`../docs/HUD_OVERLAY.md`](../docs/HUD_OVERLAY.md).

> **This folder contains blank templates and study documents only.**
> Do not write names, contact details, signed consent forms, raw EEG, simulator
> data, or questionnaire responses into this folder or commit them to git.
> Completed forms and study data must be stored in the encrypted study-data
> location described in [`08_data_dictionary.md`](08_data_dictionary.md).

## Study summary

This within-subject study investigates whether consumer-grade EEG from a Muse S
Athena headband can distinguish calm from stressful simulated driving. We aim to
recruit 15 participants (minimum 12) who hold a valid driving licence and can
complete two counterbalanced, ~6-minute driving conditions (calm and stressful)
in a Playseat Challenge rig with a Logitech G29 wheel and shifter. Each session
lasts about 37 minutes of participation within a 45-minute booked slot and
includes consent, EEG/rig setup, a short resting baseline, the two drives, and
self-report questionnaires (STAI-6, SAM, NASA-TLX, and a short simulator-sickness
checklist). EEG, LSL event markers, simulator telemetry (or G29 input logs plus
manual markers as a fallback), and questionnaire scores are linked by
pseudonymous participant and session IDs. The primary analysis is a two-class
calm-vs-stress classifier evaluated with leave-one-subject-out cross-validation;
secondary analyses examine a three-level demand classification, personalisation,
and associations with driving performance. No clinical or diagnostic claims are
made.

## Files

| File | Purpose | Use |
|---|---|---|
| [`01_participant_screening_form.md`](01_participant_screening_form.md) | Printable screening form and Google Forms field guide | Screen and assign `P01`-style IDs |
| [`02_screening_tracker.csv`](02_screening_tracker.csv) | Blank 20-row screening tracker (`P01`–`P20`) | Keep private; never commit a filled copy |
| [`03_session_schedule.csv`](03_session_schedule.csv) | 5 testing days x 4 slots: 15 main + 5 backup | Book and counterbalance sessions |
| [`04_recruitment_message.md`](04_recruitment_message.md) | WhatsApp/email messages and poster copy | Advertise the study |
| [`05_session_checklist.md`](05_session_checklist.md) | Day-of operational checklist | Print one per session |
| [`06_questionnaire_pack.md`](06_questionnaire_pack.md) | Printable questionnaires and scoring notes | Print one pack per session |
| [`07_consent_information_sheet.md`](07_consent_information_sheet.md) | Participant information sheet and consent form | Print two copies; one for participant |
| [`08_data_dictionary.md`](08_data_dictionary.md) | Data schema, file naming, storage, git rules | Use before collecting any data |
| [`09_analysis_plan.md`](09_analysis_plan.md) | Pre-specified analysis plan | Freeze before data collection |
| [`10_contact_log_TEMPLATE.csv`](10_contact_log_TEMPLATE.csv) | Blank private contact log | Copy into `study/private/`; never commit filled copies |
| [`11_data_collection_quickstart.md`](11_data_collection_quickstart.md) | Terminal commands and session file workflow | Follow on the testing day |
| [`12_screening_appointment_schedule.csv`](12_screening_appointment_schedule.csv) | 20 screening-call slots across 4 days | Book 15-minute screening calls before the testing week |

**Schedule design:** each testing day has three main slots (10:00, 11:30, 14:00)
and one on-call backup (15:30). The 15 main slots contain 8 `Calm→Stress` and 7
`Stress→Calm`; the 5 backups contain 3 `Stress→Calm` and 2 `Calm→Stress`, so the
full 20-slot template is balanced 10/10 overall.

**CSV encoding:** `02` and `03` are UTF-8. If Excel shows the arrow as garbled
text, import the file with UTF-8 encoding (Data → From Text/CSV) or open it in
Google Sheets/LibreOffice.

## Suggested workflow

1. **Before recruitment:** fill every placeholder in this pack; obtain ethics
   approval; confirm questionnaire permissions; freeze the protocol and analysis
   plan; create the encrypted study-data folder.
2. **Screen:** complete `01` with the participant, assign the next free ID from
   `02`, and record only the minimum health information needed for eligibility.
3. **Schedule:** assign the participant to a main slot in `03` and keep the
   pre-filled condition order. Use backup slots only when needed.
4. **Run the session:** follow `05` and administer `06` at the stated
   timepoints. Use `07` for consent.
5. **After the session:** score questionnaires, verify and back up data, then
   update `02` and `03` with attendance and quality status.
6. **Before analysis:** freeze a de-identified analysis dataset and record its
   version in `08`.
7. **Before submission:** check `git status`; ensure no real data or personal
   information is staged.

## Placeholders to resolve before use

| Placeholder | Where it appears | Replace with |
|---|---|---|
| `[ETHICS APPROVAL NO.]` | README, consent, recruitment, forms | Approved IIUM ethics reference number |
| `[supervisor email]` | Consent, recruitment, data dictionary | Dr. Dini's email address |
| `[LAB LOCATION]` | Recruitment, consent, checklist | Building and room |
| `[INCENTIVE]` | Recruitment, consent | Approved reimbursement or token |
| `[RETENTION PERIOD]` | Consent, data dictionary | Ethics-approved retention period |
| `[PRE-REGISTRATION LINK]` | Analysis plan | Time-stamped plan URL or repository tag |
| `[DATE]` / `[VERSION]` | Document footers | Document control values |
| `[WITHDRAWAL DEADLINE]` | Consent, recruitment | Last date for data removal |
| `[SCREENING LINK]` / QR code | Recruitment | Link to the screening form |
| `[ETHICS COMMITTEE CONTACT]` | Consent | Ethics office contact for concerns |
| `[DATA FREEZE DATE]` / `[REPOSITORY / COMMIT]` | Data dictionary, analysis plan | Freeze and code version |
| `[IIUM INCIDENT PROCEDURE]` / `[TRAVEL NOTE]` | Checklist, consent | Local safety and travel details |
| Other bracketed fields | Various | `[STUDY_DATA_ROOT]`, `[SCREENING LINK]`, etc. — fill before use |

## Assumptions

- Participants are adults (18–60) and consent for themselves.
- Questionnaires are administered in English; this should be stated in
  recruitment and checked at screening.
- No video or audio is recorded. If the final protocol adds either, the consent
  form and data dictionary must be updated before data collection.
- The simulator is MetaDrive (approved alternative to CARLA). MetaDrive's upstream
  steering-wheel controller is Linux/macOS-only, so a Windows-compatible G29
  controller is used; force feedback is disabled for consistency. The protocol
  still includes a fallback using G29 input logging and manually sent LSL event
  markers if the simulator telemetry or wheel patch fails.
- `02` and `03` contain blank templates, not real participant data.

## Document control

| Item | Value |
|---|---|
| Pack version | 0.1 (draft) |
| Protocol version | `[VERSION]` |
| Prepared by | `Rusyaidi Bin Mohd Husni` |
| Reviewed by | `Asst. Prof. Ts. Dr. Dini Oktarina Dwi Handayani` |
| Last updated | `[DATE]` |
