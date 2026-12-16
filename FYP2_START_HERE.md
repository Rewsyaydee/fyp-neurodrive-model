# FYP2 Start Here

This repository now contains the FYP2 rescue package. Read these in order.

## 1. Today

1. Open `docs/FYP2_4WEEK_PLAN.md`.
2. Send `docs/FYP2_SUPERVISOR_UPDATE.md` to your supervisor.
3. Start recruitment using `study/01_participant_screening_form.md`,
   `study/02_screening_tracker.csv`, and
   `study/12_screening_appointment_schedule.csv`.
4. Read `study/11_data_collection_quickstart.md` before the first pilot.

## 2. Study pack

- `study/01_participant_screening_form.md` — screening form + Google Forms guide
- `study/02_screening_tracker.csv` — 20 participant rows, private
- `study/03_session_schedule.csv` — 15 main + 5 backup testing slots
- `study/04_recruitment_message.md` — WhatsApp/email/poster copy
- `study/05_session_checklist.md` — day-of procedure and troubleshooting
- `study/06_questionnaire_pack.md` — STAI-6, SAM, NASA-TLX, SSQ-style forms
- `study/07_consent_information_sheet.md` — information sheet + consent
- `study/08_data_dictionary.md` — data schema and privacy rules
- `study/09_analysis_plan.md` — pre-registered analysis plan
- `study/10_contact_log_TEMPLATE.csv` — private contact log
- `study/11_data_collection_quickstart.md` — terminal commands for recording
- `study/12_screening_appointment_schedule.csv` — screening-call slots

## 3. Paper

- `docs/paper/NeuroDrive_FYP2_IEEE_Paper.md` — full IEEE draft
- `docs/paper/NeuroDrive_FYP2_IEEE_Paper.docx` — two-column content draft
- `docs/paper/NeuroDrive_FYP2_IEEE_TemplateDraft.docx` — draft built on the official IEEE template
- `docs/paper/NeuroDrive_FYP2_IEEE_TemplateDraft.pdf` — PDF preview of the template draft
- [Google Doc working draft](https://docs.google.com/document/d/1XA9WXNbzsHrOah_SWooq5dk3DjdB_V9N3o15ruzVV34/edit) — content synced 2026-12-11; shared with Imran
- `docs/paper/GOOGLE_DOC.md` — shared Google Doc link
- `docs/paper/IEEE_Formatting_Guide.md` — how to transfer into the template
- `docs/paper/_template/IEEE_Conference_Template.doc` — safe copy of your template

All results are placeholders. Do not submit until they are replaced with real
data and the ethics approval number is filled in.

## 4. Data quality

- `reports/data_quality_report.md` — audit of the existing 580k rows
- `reports/data_quality_summary.json` — machine-readable summary
- `analysis/data_audit.py` — rerun with `python analysis/data_audit.py`

The existing data are unlabelled legacy test data. They are for signal-quality
work only, not for emotion-model accuracy claims.

## 5. Pipeline

- `neurodrive/live_session.py` — continuous dashboard session engine and reconnect loop
- `neurodrive/features.py` — per-channel filtering, Welch PSD, 29 primary features
- `neurodrive/artifacts.py` — flat/rail/amplitude quality checks
- `analysis/build_features.py` — raw recording + label JSON segments (or markers) → epoch feature table with 2-class/3-class labels
- `templates/fypdashboard.html` — live dashboard with session naming and Start/End markers
- `templates/hud_overlay.html` + `tools/hud_overlay.py` — transparent HUD over City Car Driving 2.0 (see `docs/HUD_OVERLAY.md`); CALM/STRESS/BASELINE segment hotkeys
- `tools/session_runner.py` — one owner for dashboard + HUD + bridge + OpenMuse; stops everything when the dashboard stops
- `tools/game_event_bridge.py` — G29 events and 50 Hz controls → `data/raw/<session>_game_events.csv` and `data/raw/<session>_telemetry.csv`
- `tools/review_app.py` + `templates/review_*.html` + `review_assets/` — Session Library & Review dashboard on port 8000 (`START_REVIEW.bat` or launcher option 4): timeline, labels, questionnaires, compare, model results (`docs/REVIEW_DASHBOARD.md`)
- `neurodrive/session_catalog.py` — session discovery, auto-segments, labels/aliases, quality flags and manifest
- `neurodrive/questionnaires.py` — STAI-6, SAM, NASA-TLX, SSQ-style scoring
- `analysis/export_study_dataset.py` — Ready sessions → frozen `data/processed/study_v1/` dataset + manifest
- `analysis/manipulation_check.py` — H1 manipulation check (STAI-6, SAM, supporting measures)
- `analysis/train_study_model.py` + `config/study_model.json` — pre-registered LOSO model, CI, permutation test, secondary analyses → `artifacts/models/study_v1/` (`docs/STUDY_MODEL.md`)
- `config/hud.json`, `config/game_events.json`, `config/labels.json` — overlay layout/hotkeys, wheel thresholds, label taxonomy
- `tools/record_session.py` — separate raw EEG recorder fallback
- `tools/lsl_marker.py` — separate manual LSL event markers fallback
- `tools/g29_logger.py` — G29 input logger fallback
- `tools/check_muse_athena.py` — LSL/Muse Athena diagnostic
- `tests/test_features.py` and `tests/test_live_session.py` — synthetic and session tests
- `tests/test_game_events.py` and `tests/test_hud_tools.py` — HUD and driving-event tests
- `tests/test_review_catalog.py` and `tests/test_study_model.py` — labels, questionnaires, export, leakage-safe model tests

Run the tests:

```powershell
python -m unittest discover -s tests -v
```

## 6. Still missing

- Study protocol and IEEE draft still reference MetaDrive; update them to City Car
  Driving 2.0 + the HUD before data collection or submission.
- In-game speed, lane position, and collision telemetry are not exposed; driving
  metrics are limited to G29 controls/events unless optional OCR is added.
- Ethics approval number and final consent wording.
- Participant names/emails for the author block (student/supervisor).
- Actual study results (Tables I–VI and abstract).

Do not fill these with guesses. Fill them with verified information.
