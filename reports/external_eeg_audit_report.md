# External EEG Dataset Audit Report

Generated: 2026-12-29T11:14:01

Anonymised audit of the external EEG dataset. No participant names, emails or questionnaire answers are included. The dataset uses a different protocol from NeuroDrive (emotion videos, Stroop/numerical Stroop attention tasks, eyes-open/closed baselines; no driving segments).

## Summary

- Archives/participants: **31** (pseudonymous IDs EXT01–EXT31)
- Participants with all four valid emotion stages (>=30 s, stable 200–300 Hz): **26**
- Participants with all four emotion stages and no selected stage >=10% clipped: **20**
- Participants with both attention tasks valid: **26**
- Participants with complete emotion + attention: **22**
- Raw CSV format: classic Muse/muselsl `timestamps, TP9, AF7, AF8, TP10, Right AUX`; raw values centred around 0.
- No driving CALM/STRESS labels exist in this dataset; it is usable only as additional emotion-training data (and optionally a separate attention analysis).

## Per-participant audit

| ID | Emotion stages | Attention stages | Selected stages | Emotion seconds | Median clip % | Max-clip flag | Notes |
|---|---:|---:|---|---:|---:|---|---|
| EXT01 | 3/4 | 2/2 | emotion_happy;emotion_calm;emotion_fear;attention_stroop;attention_numstroop;eo;ec_post;eo_post | 210.2 | 7.9 | no | emotion_sad: no valid file (unstable timestamps or excessive gaps); ec: no valid file (unstable timestamps or excessive gaps) |
| EXT02 | 4/4 | 2/2 | emotion_happy;emotion_sad;emotion_calm;emotion_fear;attention_stroop;attention_numstroop;ec;eo;ec_post;eo_post | 281.5 | 22.6 | YES |  |
| EXT03 | 4/4 | 2/2 | emotion_happy;emotion_sad;emotion_calm;emotion_fear;attention_stroop;attention_numstroop;ec;eo;ec_post;eo_post | 290.4 | 1.0 | no |  |
| EXT04 | 1/4 | 2/2 | emotion_happy;attention_stroop;attention_numstroop;ec;eo;ec_post;eo_post | 33.3 | 24.6 | YES | emotion_sad: no valid file (stage shorter than 30 s); emotion_calm: no valid file (stage shorter than 30 s); emotion_fear: no valid file (stage shorter than 30 s) |
| EXT05 | 4/4 | 2/2 | emotion_happy;emotion_sad;emotion_calm;emotion_fear;attention_stroop;attention_numstroop;ec;eo;eo_post | 292.1 | 19.5 | YES | ec_post: no valid file (unstable timestamps or excessive gaps) |
| EXT06 | 4/4 | 2/2 | emotion_happy;emotion_sad;emotion_calm;emotion_fear;attention_stroop;attention_numstroop;ec;eo;ec_post;eo_post | 295.8 | 8.4 | no |  |
| EXT07 | 4/4 | 2/2 | emotion_happy;emotion_sad;emotion_calm;emotion_fear;attention_stroop;attention_numstroop;ec;eo;ec_post;eo_post | 294.1 | 5.0 | no |  |
| EXT08 | 4/4 | 1/2 | emotion_happy;emotion_sad;emotion_calm;emotion_fear;attention_stroop;ec;eo;ec_post;eo_post | 294.4 | 0.0 | no | attention_numstroop: no valid file (stage shorter than 30 s) |
| EXT09 | 4/4 | 2/2 | emotion_happy;emotion_sad;emotion_calm;emotion_fear;attention_stroop;attention_numstroop;ec;eo;ec_post;eo_post | 331.7 | 5.0 | no |  |
| EXT10 | 4/4 | 2/2 | emotion_happy;emotion_sad;emotion_calm;emotion_fear;attention_stroop;attention_numstroop;ec;eo;ec_post;eo_post | 265.8 | 3.7 | no |  |
| EXT11 | 4/4 | 2/2 | emotion_happy;emotion_sad;emotion_calm;emotion_fear;attention_stroop;attention_numstroop;ec;eo;ec_post;eo_post | 283.5 | 0.1 | no |  |
| EXT12 | 4/4 | 1/2 | emotion_happy;emotion_sad;emotion_calm;emotion_fear;attention_stroop;ec;eo;ec_post;eo_post | 307.1 | 4.3 | no | attention_numstroop: no valid file (unstable timestamps or excessive gaps) |
| EXT13 | 1/4 | 2/2 | emotion_fear;attention_stroop;attention_numstroop;ec;ec_post;eo_post | 67.8 | 14.3 | YES | emotion_happy: no valid file (stage shorter than 30 s); emotion_sad: no valid file (unstable timestamps or excessive gaps); emotion_calm: no valid file (stage shorter than 30 s); eo: no valid file (stage shorter than 30 s) |
| EXT14 | 3/4 | 2/2 | emotion_happy;emotion_sad;emotion_fear;attention_stroop;attention_numstroop;ec;eo;ec_post;eo_post | 209.2 | 0.0 | no | emotion_calm: no valid file (unstable timestamps or excessive gaps) |
| EXT15 | 4/4 | 2/2 | emotion_happy;emotion_sad;emotion_calm;emotion_fear;attention_stroop;attention_numstroop;ec;eo;ec_post;eo_post | 287.5 | 22.9 | YES |  |
| EXT16 | 4/4 | 1/2 | emotion_happy;emotion_sad;emotion_calm;emotion_fear;attention_numstroop;ec;eo;ec_post;eo_post | 284.7 | 19.5 | YES | attention_stroop: no valid file (unstable timestamps or excessive gaps) |
| EXT17 | 4/4 | 2/2 | emotion_happy;emotion_sad;emotion_calm;emotion_fear;attention_stroop;attention_numstroop;ec;eo;ec_post;eo_post | 295.0 | 6.3 | no |  |
| EXT18 | 4/4 | 2/2 | emotion_happy;emotion_sad;emotion_calm;emotion_fear;attention_stroop;attention_numstroop;ec;eo;ec_post;eo_post | 296.0 | 23.0 | YES |  |
| EXT19 | 4/4 | 1/2 | emotion_happy;emotion_sad;emotion_calm;emotion_fear;attention_stroop;ec;eo;ec_post;eo_post | 298.1 | 2.1 | no | attention_numstroop: no valid file (unstable timestamps or excessive gaps) |
| EXT20 | 4/4 | 2/2 | emotion_happy;emotion_sad;emotion_calm;emotion_fear;attention_stroop;attention_numstroop;ec;eo;eo_post | 296.5 | 0.0 | no | ec_post: no valid file (too few rows) |
| EXT21 | 0/4 | 0/2 | — | 0 | — | no | emotion_happy: no valid file (too few rows); emotion_sad: no valid file (too few rows); emotion_calm: no valid file (too few rows); emotion_fear: no valid file (too few rows); attention_stroop: no valid file (too few rows); attention_numstroop: no valid file (too few rows); ec: missing; eo: missing; ec_post: no valid file (too few rows); eo_post: no valid file (too few rows) |
| EXT22 | 4/4 | 2/2 | emotion_happy;emotion_sad;emotion_calm;emotion_fear;attention_stroop;attention_numstroop;ec;ec_post | 310.6 | 8.9 | YES | eo: no valid file (unstable timestamps or excessive gaps); eo_post: no valid file (unstable timestamps or excessive gaps) |
| EXT23 | 4/4 | 2/2 | emotion_happy;emotion_sad;emotion_calm;emotion_fear;attention_stroop;attention_numstroop;ec;eo;eo_post | 292.0 | 4.8 | no | ec_post: no valid file (unstable timestamps or excessive gaps) |
| EXT24 | 4/4 | 2/2 | emotion_happy;emotion_sad;emotion_calm;emotion_fear;attention_stroop;attention_numstroop;ec;eo;ec_post;eo_post | 280.8 | 0.1 | no |  |
| EXT25 | 4/4 | 2/2 | emotion_happy;emotion_sad;emotion_calm;emotion_fear;attention_stroop;attention_numstroop;ec;eo;ec_post;eo_post | 275.9 | 0.1 | no |  |
| EXT26 | 4/4 | 2/2 | emotion_happy;emotion_sad;emotion_calm;emotion_fear;attention_stroop;attention_numstroop;ec;eo;ec_post;eo_post | 271.6 | 0.2 | no |  |
| EXT27 | 4/4 | 2/2 | emotion_happy;emotion_sad;emotion_calm;emotion_fear;attention_stroop;attention_numstroop;ec;eo;ec_post;eo_post | 270.1 | 0.1 | no |  |
| EXT28 | 4/4 | 2/2 | emotion_happy;emotion_sad;emotion_calm;emotion_fear;attention_stroop;attention_numstroop;ec;eo;ec_post;eo_post | 267.8 | 0.1 | no |  |
| EXT29 | 4/4 | 2/2 | emotion_happy;emotion_sad;emotion_calm;emotion_fear;attention_stroop;attention_numstroop;ec;eo;ec_post;eo_post | 267.1 | 0.0 | no |  |
| EXT30 | 4/4 | 2/2 | emotion_happy;emotion_sad;emotion_calm;emotion_fear;attention_stroop;attention_numstroop;ec;eo;ec_post;eo_post | 294.4 | 0.1 | no |  |
| EXT31 | 4/4 | 2/2 | emotion_happy;emotion_sad;emotion_calm;emotion_fear;attention_stroop;attention_numstroop;ec;eo;ec_post;eo_post | 267.6 | 0.1 | no |  |

## Cleaning rules

- Split filename prefixes inside one archive are grouped under that participant ID.
- Duplicate stage candidates are resolved deterministically: valid candidates first, then longest duration, then lower clipping.
- Isolated single-row timestamp glitches are repaired only when the rest of the file is stable at 200–300 Hz and gaps are minimal; otherwise the file is rejected.
- Files with median sampling rate outside 200–300 Hz, excessive timestamp gaps, <30 s duration or unreadable CSV are rejected.
- ≥10% clipping is flagged for sensitivity analysis; it does not automatically delete a participant from training.

## Files

- Anonymised stage CSVs: `data/external/raw/EXTxx/` (local/git-ignored)
- Audit table: `reports/external_eeg_audit.csv`
- Candidate stage audit: `data/external/candidate_stage_audit.csv`
- Private ID mapping: `data/metadata/external_eeg_mapping.json` (git-ignored; do not publish)

