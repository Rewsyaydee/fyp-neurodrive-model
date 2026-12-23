# NeuroDrive Study Readiness Report

Generated: 2026-12-23T23:56:41

## Summary

- Raw sessions found: **21**
- Ready sessions in current catalog: **0**
- Status counts: empty=1, incomplete=3, needs_labels=9, needs_review=8
- Sessions with complete live questionnaire schedule and labels: **4**
- Sessions passing pre-registered offline epoch rules (>=70% valid and >=300 s per condition): **0**

> The pre-registered primary model cannot be trained on the current recordings: no participant passes the epoch-quality eligibility rule. Results below are reported descriptively for transparency, not as a validated classification result.

## Session inventory

| Alias | Session | Status | Calm s | Stress s | Live all-4 clean % | Offline valid epochs | Q required | Q full schedule |
|---|---|---|---:|---:|---:|---|---|---|
| P01 | samsul | empty | 4.3 | 0.0 | 0.0% | — | no | no |
| P02 | kuangsong | needs_labels | 0.0 | 0.0 | 2.2% | — | no | no |
| P03 | imran | incomplete | 4.4 | 0.0 | 0.0% | — | no | no |
| P04 | amoi | needs_labels | 19.6 | 0.0 | 0.0% | — | no | no |
| P05 | husni | needs_review | 120.0 | 0.0 | 15.8% | CALM 0/59 (0.0%); BASELINE_EO 0/0 (0.0%) | yes | no |
| P06 | test(no car) | incomplete | 0.0 | 0.0 | 0.0% | — | no | no |
| P07 | test(remove_ | incomplete | 0.0 | 0.0 | 0.0% | — | no | no |
| P08 | testremoveee | needs_labels | 0.0 | 0.0 | 0.0% | — | no | no |
| P09 | 3petang | needs_labels | 303.0 | 61.4 | 0.0% | — | no | no |
| P10 | 350petang | needs_labels | 0.0 | 519.2 | 0.0% | — | no | no |
| P11 | imranbetul | needs_labels | 0.0 | 0.0 | 0.0% | — | no | no |
| P12 | mainmin | needs_review | 360.0 | 483.2 | 0.0% | STRESS 48/422 (11.4%); CALM 5/298 (1.7%) | yes | no |
| P13 | imranmunshi | needs_labels | 0.0 | 0.0 | 0.0% | — | no | no |
| P14 | imranbetulmunshi | needs_review | 360.0 | 360.0 | 0.0% | STRESS 0/299 (0.0%); CALM 0/298 (0.0%) | yes | no |
| P15 | kelassyaryarwani | needs_labels | 0.0 | 19.0 | 0.0% | — | no | no |
| P16 | cureoliviarodrigo | needs_review | 0.9 | 2.5 | 0.0% | STRESS 0/0 (0.0%) | no | no |
| P17 | aiman | needs_review | 360.0 | 474.5 | 0.0% | STRESS 0/413 (0.0%); CALM 0/299 (0.0%) | yes | yes |
| P18 | jemansyahmadi | needs_review | 360.0 | 360.0 | 0.0% | STRESS 0/299 (0.0%); CALM 0/278 (0.0%) | yes | yes |
| P19 | syahmiwajdi | needs_labels | 0.0 | 0.0 | 0.0% | — | no | no |
| P20 | syahmiwajdi_2 | needs_review | 360.0 | 360.0 | 29.6% | STRESS 128/298 (43.0%); CALM 87/257 (33.9%) | yes | yes |
| Mansur | Mansur | needs_review | 753.9 | 360.0 | 29.9% | STRESS 180/299 (60.2%); CALM 141/302 (46.7%) | yes | yes |

## Pre-registered eligibility check

Eligibility requires both CALM and STRESS segments, each with >=70% valid 2-s epochs and >=300 s valid (1-s step), plus complete post-calm/post-stress STAI-6 and SAM.

**0 participants pass.** The main blockers are noisy AF7/TP10 channels and protocol overrides of the preflight signal check.

## Questionnaire descriptive results

Descriptive only (all complete new sessions; N=4). No significance claims.

| Session | Baseline STAI | Stress STAI | Calm STAI | Stress arousal | Calm arousal | Stress valence | Calm valence | Stress rating stress/calm |
|---|---:|---:|---:|---:|---:|---:|---:|---|
| aiman | 16 | 13 | 12 | 4 | 6 | 4 | 6 | 0/1 |
| jemansyahmadi | 15 | 19 | 13 | 6 | 7 | 6 | 7 | 7/8 |
| syahmiwajdi_2 | 12 | 19 | 9 | 8 | 7 | 3 | 6 | 9/1 |
| Mansur | 15 | 18 | 12 | 8 | 3 | 3 | 8 | 3/7 |

## Notes

- Segment labels for the four complete new sessions were repaired from actual protocol markers (see `tools/repair_label_segments.py`); existing data were not invented.
- New live questionnaires were saved at the correct gates with `questionnaire_meta` timestamps and `source: live_gate`.
- `SIGNAL_CHECK_OVERRIDE` was used in all new completed sessions; future sessions should not override the signal gate until all four channels are clean.
- The live anxiety estimate is a quality-aware, clean-channel median heuristic with smoothing; it is **not** a trained or clinically validated anxiety model.
