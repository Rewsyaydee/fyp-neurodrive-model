# Session Checklist

**Study:** NeuroDrive — EEG-based driver anxiety monitoring in a driving simulator
**Ethics approval:** `[ETHICS APPROVAL NO.]`
**Participant ID:** `P____`  **Session ID:** `P____S01`
**Date:** ______ / ______ / ________  **Condition order:** ☐ Calm → Stress  ☐ Stress → Calm
**Researcher(s):** ______________________________  **Room:** `[LAB LOCATION]`

> **Print one copy per session.** Tick each box and write the actual values.
> If anything is unclear, stop and check with `Asst. Prof. Ts. Dr. Dini Oktarina Dwi Handayani`; do not
> improvise a change to the protocol.
>
> **Simulator update:** the active simulator is City Car Driving 2.0 with the
> NeuroDrive HUD. The MetaDrive steps below are historical; the current setup is
> in `docs/HUD_OVERLAY.md`.

## Session timing (target 37 minutes; 45-minute booking)

| Time | Stage | Duration | Cumulative |
|---|---|---|---|
| 00:00 | Welcome, consent check, day-of health check, pre-session demographics | 4 min | 4 min |
| 04:00 | EEG, G29, rig, and simulator setup; signal check | 6 min | 10 min |
| 10:00 | Baseline: 2 min eyes open + 2 min eyes closed; then pre-condition STAI-6, SAM, SSQ-style checklist | 5 min | 15 min |
| 15:00 | Practice drive (not analysed) | 2 min | 17 min |
| 17:00 | **Calm drive** | 6 min | 23 min |
| 23:00 | Break + post-calm STAI-6, SAM, NASA-TLX | 2 min | 25 min |
| 25:00 | **Stress drive** (1-min warm-up + 5-min high demand) | 6 min | 31 min |
| 31:00 | Post-stress STAI-6, SAM, NASA-TLX | 2 min | 33 min |
| 33:00 | Post-session SSQ-style checklist + open questions | 2 min | 35 min |
| 35:00 | Debrief, symptom check, data verification, cleanup | 2 min | 37 min |

The remaining time in the 45-minute booking is buffer for setup overruns,
questions, and cleaning. **Do not shorten the drives to make up time**; use the
buffer or reschedule.

---

## Before the session

### The day before

- [ ] Confirm the participant by their preferred contact method; repeat the
      date, time, `[LAB LOCATION]`, and that the session takes about 37 minutes
      (allow 45).
- [ ] Send the information sheet and consent form; invite questions.
- [ ] Remind the participant to:
  - [ ] avoid alcohol and recreational drugs for 24 hours;
  - [ ] keep caffeine to their usual amount (not more) and avoid a large
        caffeine load within 4 hours;
  - [ ] get their usual sleep;
  - [ ] eat something light;
  - [ ] wear comfortable clothing and avoid hair products on the forehead;
  - [ ] bring glasses/contact lenses if needed;
  - [ ] tell the researcher if they feel unwell, have a headache, or are
        motion-sick before arriving.
- [ ] Charge the **Muse S Athena** fully overnight; confirm the charger and
      cable are in the lab bag.
- [ ] Confirm G29 wheel, pedals, shifter, power supply, USB cables, and the
      Playseat Challenge are available and not borrowed.
- [ ] Print: this checklist, one questionnaire pack, two consent forms, and the
      screening form if not already filed.
- [ ] Check the encrypted study drive has free space and the backup drive is
      present.
- [ ] Confirm the simulator `MetaDrive` launches and the route/car
      settings are saved.

### On arrival

- [ ] Welcome the participant; offer water and a seat.
- [ ] Check the consent form is signed and dated; give the participant their
      copy. Answer any questions.
- [ ] Confirm the participant is still willing to take part.
- [ ] Day-of health and readiness check:

| Check | Response |
|---|---|
| Alcohol or recreational drugs in the last 24 h? | ☐ No  ☐ Yes → **reschedule** |
| Unusual caffeine or a large amount within 4 h? | ☐ No  ☐ Yes → note; consider reschedule |
| Sleep last night | ______ h; ☐ usual  ☐ poor |
| Headache, fever, cold, or feeling unwell? | ☐ No  ☐ Yes → **reschedule** |
| Current nausea, dizziness, or motion sickness? | ☐ No  ☐ Yes → **reschedule** |
| Any change since screening (medication, injury, health)? | ☐ No  ☐ Yes → review with supervisor |
| Vision/hearing correction needed? | ☐ No  ☐ Glasses  ☐ Contacts  ☐ Hearing aid |

- [ ] If the participant is unwell or unsure, reschedule. Do not pressure them
      to continue.
- [ ] Assign/confirm the participant ID and condition order in the tracker.
- [ ] Ask the participant to silence their phone and place it away from the rig.
- [ ] Confirm no video or audio recording is being made. (If the approved
      protocol later adds recording, use the updated consent form.)

---

## Setup

### Muse S Athena and OpenMuse/LSL

- [ ] Headband charged; record battery level: ______ %. Do not charge while
      recording.
- [ ] Clean the electrodes and your hands. Wipe the forehead and behind the ears
      with an alcohol-free wipe or water; dry the skin.
- [ ] Dampen the electrode sites slightly with clean water or saline per the
      manufacturer's instructions. Do not soak the headband.
- [ ] Fit the headband snugly: electrodes on **AF7, AF8, TP9, TP10**; the band
      should not wobble when the participant turns their head. Do not overtighten.
- [ ] Start **OpenMuse** and confirm the headset connects. Record the OpenMuse
      version: ______________.
- [ ] Confirm the EEG stream is visible:
      - [ ] Run `python tools/check_muse_athena.py` (or `pylsl.resolve_streams()`).
      - [ ] Record stream name: ______________________
      - [ ] Record stream type: ______________________
      - [ ] Record channel count: ______ (expected 4 EEG channels)
      - [ ] Record nominal rate: ______ Hz
- [ ] Check signal quality in OpenMuse/dashboard:
      - [ ] All four channels show plausible EEG, not flat lines.
      - [ ] No excessive 50 Hz noise or clipping.
      - [ ] Participant can blink and the signal responds.
- [ ] If a channel is flat or noisy: pause, reseat the band, damp/reposition the
      electrode, and re-check. Record the issue in the quality log.
- [ ] Start the marker stream and send a test marker. Confirm it appears in the
      recording before the participant begins.
- [ ] Record the host clock and LSL clock at the start of the session; send
      `SYNC` at the start and end.

### Logitech G29 and Playseat Challenge

- [ ] Wheel, pedals, and shifter connected to powered USB ports; power supply
      connected.
- [ ] Windows **Set up USB game controllers** shows the G29; test every axis:
      - [ ] Steering left/right reaches full range.
      - [ ] Throttle, brake, and clutch pedals respond smoothly.
      - [ ] Shifter gears register correctly (if used).
      - [ ] Buttons/paddles work (if used).
- [ ] Wheel is centred and clamped; pedals do not slide; seat position is
      comfortable and the participant can reach the pedals safely.
- [ ] Check the G29 axes with `python tools\game_event_bridge.py --list`; confirm
      steering, throttle, and brake move the expected axes. Confirm the HUD
      overlay appears over City Car Driving 2.0 and the bridge logs events.
- [ ] Set force feedback to **low or off** and keep it identical across
      participants and conditions.
- [ ] Confirm the participant can safely exit the rig without pulling cables.

### Simulator settings

Record the actual values; keep them identical across participants unless the
protocol says otherwise.

| Setting | Calm condition | Stress condition | Actual value |
|---|---|---|---|
| Software and version | `MetaDrive` | `MetaDrive` | ____________ |
| Track/route | Same route | Same route | ____________ |
| Car | Fixed | Fixed | ____________ |
| Transmission | Fixed | Fixed | ____________ |
| Weather / time of day | Fixed | Fixed | ____________ |
| Traffic density | 0.05 | 0.45 | ____________ |
| Time pressure / timer | None | Visible timer or instruction | ____________ |
| Driving assists | Fixed | Fixed | ____________ |
| Field of view / resolution | Fixed | Fixed | ____________ |
| Audio | Game audio only; no music | Game audio only; no music | ____________ |
| Force feedback | Low/off | Low/off | ____________ |
| Wheel range | 900° | 900° | ____________ |
| Drive length | 6 min | 6 min (1-min warm-up + 5-min high demand) | ____________ |
| Telemetry logging | On | On | ____________ |

- [ ] Confirm the same route, car, weather, and assists in both conditions; only
      traffic density and time pressure should differ.
- [ ] Disable notifications, auto-updates, screen savers, and sleep mode.
- [ ] Confirm the simulator does not auto-pause when the window loses focus.
- [ ] Test the emergency stop/pause key and show it to the participant.

---

## Baseline

- [ ] Participant seated comfortably, hands on lap, feet supported, facing a
      fixed point; phone away.
- [ ] Confirm the recording is running; send `SESSION_START`.
- [ ] Send `BASELINE_START` and `BASELINE_EO_START`; start the 2-minute
      eyes-open rest. Minimal talking.
- [ ] At the end of the eyes-open period, send `BASELINE_EO_END` and
      `BASELINE_EC_START`; start the 2-minute eyes-closed rest. Keep the room
      quiet and avoid prompting.
- [ ] At the end of the eyes-closed period, send `BASELINE_EC_END` and
      `BASELINE_END`; check signal quality again.
- [ ] Check that the participant understood the 1–4, 1–9, and 0–3 scales.
- [ ] Send `PRE_Q_START`; administer pre-condition forms in this order:
      1. STAI-6 (state: "right now")
      2. SAM valence and arousal
      3. SSQ-style checklist (pre-session)
- [ ] Send `PRE_Q_END` after the forms.
- [ ] Record any movement, coughing, or talking during baseline.

---

## Practice drive

- [ ] Read the standard instruction:

  > "This is a short practice drive. Please drive normally and get used to the
  > wheel, pedals, and the simulator. It is not part of the study data."

- [ ] Send `PRACTICE_START`; start the 2-minute practice.
- [ ] Confirm the participant can steer, accelerate, brake, and use the shifter
      safely.
- [ ] Send `PRACTICE_END`; stop the car safely.
- [ ] Do not analyse practice data.

---

## Calm condition

- [ ] Read the standard instruction:

  > "This drive is the calm condition. Please drive normally and comfortably,
  > following the road and traffic rules. There is no timer and no need to
  > rush. I will tell you when the drive is ending. You can stop at any time."

- [ ] Send `CALM_START`; start the 6-minute drive.
- [ ] Keep researcher speech minimal and neutral. Do not comment on speed,
      mistakes, or time.
- [ ] Monitor:
  - [ ] EEG signal and battery.
  - [ ] G29 inputs and simulator behaviour.
  - [ ] Participant comfort (posture, face, requests).
- [ ] At 5:30, say: "Thirty seconds remaining; please continue normally."
- [ ] Send `CALM_END`; stop the car safely; end the drive.
- [ ] Offer water and a short break. Do not rush the questionnaires.
- [ ] Send `POST_CALM_Q_START`; administer post-calm forms (brief answers are
      fine; use the 45-min buffer if more time is needed):
      - [ ] STAI-6
      - [ ] SAM valence and arousal
      - [ ] NASA-TLX
      - [ ] Post-condition questions (Form F)
- [ ] Send `POST_CALM_Q_END` after the forms.
- [ ] Record any event that could affect the data (traffic anomaly, simulator
      glitch, loud noise, participant comment).

---

## Stress condition

- [ ] Before starting, read the standard instruction:

  > "This drive is the more demanding condition. There will be denser traffic,
  > a time target, and more frequent lane changes. It is a simulated drive and
  > you are safe. It is not a test of your driving ability. Please drive as you
  > normally would, and tell me immediately if you feel unwell or want to stop."

- [ ] Confirm the participant still consents to continue.
- [ ] Send `STRESS_START`; start the 6-minute drive.
- [ ] First 1 minute: moderate traffic, let the participant settle. Send
      `STRESS_WARMUP_END` at the 1-minute mark.
- [ ] Next 5 minutes: denser traffic, time pressure, lane changes, occasional
      horn or close-traffic event. **Do not** induce a deliberate crash, use
      abusive language, or create a genuinely frightening event.
- [ ] Keep instructions brief and neutral; do not shout or hurry the participant
      with urgency beyond the scenario.
- [ ] Monitor closely for motion sickness, distress, and fatigue. Use the stop
      rule below at any time.
- [ ] At 5:30, say: "Thirty seconds remaining; please continue safely."
- [ ] Send `STRESS_END`; stop the car safely; end the drive.
- [ ] Send `POST_STRESS_Q_START`; administer post-stress forms:
      - [ ] STAI-6
      - [ ] SAM valence and arousal
      - [ ] NASA-TLX
      - [ ] Post-condition questions (Form F)
- [ ] Send `POST_STRESS_Q_END`; send `SSQ_POST`; then administer:
      - [ ] SSQ-style checklist (post-session)
      - [ ] Post-session open questions (Form G)

---

## After the session

- [ ] Send `SESSION_END`; stop the LSL recording and close all files cleanly.
- [ ] Check that the raw EEG, event markers, telemetry (or G29 log), and
      questionnaire scores exist and are non-empty.
- [ ] Copy data to the encrypted study drive. Do not use personal cloud storage,
      email, or WhatsApp for raw data.
- [ ] Verify the copy: file sizes match, first/last rows look correct, and the
      event markers include the expected start/end codes.
- [ ] Rename files using the convention in `08_data_dictionary.md`; never put
      the participant's name in a filename.
- [ ] Record a checksum in the data manifest if this is part of the lab workflow.
- [ ] Score questionnaires the same day:
      - [ ] STAI-6: reverse items 1, 4, 5; sum; record raw score and optional
            20–80 conversion.
      - [ ] SAM: record valence and arousal (1–9).
      - [ ] NASA-TLX: record six subscales; raw TLX = mean of six (0–100).
      - [ ] SSQ-style checklist: sum the 10 items (0–30); record any item ≥ 2.
      - [ ] Enter scores into the questionnaire score table; double-check reverse
            scoring.
- [ ] Update the screening tracker: attended, data quality pass, notes.
- [ ] Update the session schedule: Attended / No-show; keep the condition order.
- [ ] Debrief the participant:
      - [ ] Explain the calm vs stress manipulation and the purpose again.
      - [ ] Ask how they feel; offer water and a quiet seat.
      - [ ] Remind them of the contact for questions or withdrawal.
      - [ ] Provide the incentive and record it in the separate finance log.
- [ ] Remove the headband gently; clean/dry electrodes per manufacturer; charge
      the headband for the next session.
- [ ] Clean the wheel, pedals, and rig surfaces.
- [ ] File the signed consent form in the locked consent folder, separate from
      the study data.
- [ ] Check that no personal information was written on questionnaires or data
      sheets.

---

## Motion-sickness and distress stop rule

**Stop the simulator immediately if any of the following occurs:**

- Participant reports nausea, dizziness, disorientation, or headache at **≥ 4
  out of 10**, or asks to stop.
- Any vomiting, faintness, cold sweat, or unusual pallor.
- Visual discomfort, flashing-light discomfort, or a suspected aura.
- The participant appears distressed, panicked, or unable to continue safely.
- The researcher has any safety concern.

**After stopping:**

1. Stop the car and the recording; send `STOP_RULE`.
2. Help the participant out of the rig; sit upright, loosen the headband, offer
   water and fresh air.
3. Do not restart the drive. Monitor for at least 15–30 minutes.
4. If symptoms do not resolve, worsen, or the participant is concerned, seek
   medical advice and contact `Asst. Prof. Ts. Dr. Dini Oktarina Dwi Handayani`; follow the IIUM incident
   procedure `[IIUM INCIDENT PROCEDURE]`.
5. Arrange safe transport home; do not let the participant drive themselves if
   they feel unwell.
6. Record the event, time, symptoms, actions, and outcome in the quality log and
   tracker. Mark the condition/session as invalid if appropriate.
7. Offer to reschedule only if symptoms fully resolve and the participant is
   willing. Never pressure them to return.

---

## LSL event marker map

Use a dedicated marker stream (for example, `NeuroDrive_Markers`, type
`Markers`, one string channel, irregular rate). Send a test marker before the
session and confirm it is recorded.

| Marker | When | Suggested manual key |
|---|---|---|
| `SESSION_START` | Participant ready; recording started | F1 |
| `BASELINE_START` | Start of baseline block | F2 |
| `BASELINE_EO_START` | Start of eyes-open baseline | F3 |
| `BASELINE_EO_END` | End of eyes-open baseline | F4 |
| `BASELINE_EC_START` | Start of eyes-closed baseline | F5 |
| `BASELINE_EC_END` | End of eyes-closed baseline | F6 |
| `BASELINE_END` | End of baseline block | F7 |
| `PRACTICE_START` | Practice drive begins | F8 |
| `PRACTICE_END` | Practice drive ends | F9 |
| `CALM_START` | Calm drive begins | F10 |
| `CALM_END` | Calm drive ends | F11 |
| `STRESS_START` | Stress drive begins | F12 |
| `STRESS_WARMUP_END` | 1 minute into stress drive | Q |
| `STRESS_END` | Stress drive ends | W |
| `SESSION_END` | All driving and forms finished | E |
| `PAUSE` | Unscheduled pause | P |
| `STOP_RULE` | Session stopped for safety | X |
| `SYNC` | Clock alignment at start/end | S |

Also send `PRE_Q_START`/`PRE_Q_END`, `POST_CALM_Q_START`/`POST_CALM_Q_END`,
`POST_STRESS_Q_START`/`POST_STRESS_Q_END`, and `SSQ_POST` if the marker script
supports them. If not, note the questionnaire times in the session log.

### Fallback: G29 input logging + manual LSL markers

Use this only if `MetaDrive` cannot emit telemetry or LSL events.

- [ ] Start a small Python marker script using `pylsl.StreamOutlet` with
      `pylsl.StreamInfo("NeuroDrive_Markers", "Markers", 1, 0, pylsl.cf_string,
      "NeuroDrive marker stream")`; bind the keys above and push string samples.
- [ ] Start a G29 logger using `pygame.joystick` (or an equivalent HID logger) at
      about 50 Hz. Install the optional tool dependency with
      `python -m pip install -r requirements-study.txt` first. Log
      `host_time`, `lsl_time`, steering, throttle, brake, clutch, gear, and
      buttons to CSV. Run `python tools/g29_logger.py --list` to confirm the
      device and axis order.
- [ ] Send `SYNC` at the start and end of the session and at each condition
      boundary.
- [ ] Write the wall-clock time of each manual marker in the session log as a
      backup.
- [ ] After the session, verify that the marker stream and G29 log overlap in
      time. If clock drift is greater than 1 second, flag the session.
- [ ] Remember: G29 input logs are **not** vehicle telemetry. Do not report
      speed, lane position, or collisions unless the simulator provides them.

---

## Session log

| Item | Entry |
|---|---|
| Actual start / end time | __________ / __________ |
| Muse battery start / end | ______ % / ______ % |
| EEG stream name / rate | ______________________ / ______ Hz |
| OpenMuse version | ______________________ |
| Simulator / version | `MetaDrive` / ______________________ |
| Track / car | ______________________ / ______________________ |
| Wheel range / FFB | ______° / ______________________ |
| Calm drive actual duration | ______ min ______ s |
| Stress drive actual duration | ______ min ______ s |
| Marker stream verified | ☐ Yes  ☐ No — action: ______________________ |
| Data backed up and verified | ☐ Yes  ☐ No — action: ______________________ |
| Questionnaires complete | ☐ Yes  ☐ No — missing: ______________________ |
| Adverse events / stop rule | ☐ No  ☐ Yes — describe: ______________________ |
| Data quality pass | ☐ Yes  ☐ No  ☐ Pending — reason: ______________________ |
| Researcher initials | __________ |

---

## Troubleshooting

| Problem | Check first | Action |
|---|---|---|
| No EEG stream in OpenMuse | Headband on and charged; Bluetooth not paired in Windows; only one backend running | Restart OpenMuse; re-seat band; run `python check_pylsl.py`; if still missing, do not collect EEG — reschedule |
| Flat or noisy channel | Electrode contact, dampness, hair, movement, cable | Pause; clean/damp/reposition; check battery; record `EEG_FLATLINE`/`EEG_NOISE` |
| 50 Hz interference | Charger, monitor, cables, nearby electronics | Move cables, unplug charger, check notch filter; record if persistent |
| Marker stream not visible | Script running; stream name/type; network | Restart marker script; test marker; use manual wall-clock log; flag `MARKER_MISSING` |
| G29 not detected | USB/power; Windows game controllers; simulator input settings | Reconnect to powered USB; restart simulator; test axes; record `G29_DISCONNECT` |
| Wheel pulls or is off-centre | Calibration; FFB; wheel range | Recalibrate; lower/disable FFB; centre wheel; keep settings identical |
| Simulator crashes or freezes | Logs; disk space; GPU; window focus | Stop recording; save logs; restart; if crash occurred > 1 min into a condition, repeat that condition after a 2-min neutral break; flag `SIM_CRASH` |
| Data file not saving | Disk space; path; permissions | Stop and restart recording; confirm file grows; do not continue without logging |
| Clock drift / sync uncertainty | Start/end `SYNC` markers; host vs LSL time | Record offset; flag `CLOCK_DRIFT`; do not use affected windows |
| Participant feeling sick | Symptoms, severity, stop rule | **Stop immediately**; follow the stop rule above |
| Participant distressed | Safety and consent | Stop; debrief; contact supervisor; do not continue |
| Low battery | Battery percentage | Pause and charge/replace before continuing; flag `LOW_BATTERY` if it affected data |

---

*Protocol version: `[VERSION]`. This checklist is a research procedure, not
medical advice. Any change to the protocol must be approved and recorded in the
deviation log.*
