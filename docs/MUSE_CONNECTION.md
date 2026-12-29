# Muse 2 / original Muse S connection guide (muselsl)

Use **option `1`** in `START_NEURODRIVE.bat` for a Muse 2 or an original
**Muse S** (Bluetooth name `MuseS-XXXX`, older GATT protocol). Use option `2`
only for **Muse S Athena** (Gen 3).

A quick way to tell them apart: if option `2` / OpenMuse connects but prints
warnings that characteristics `273e0013-4c4d-454d-96be-f03bac821358` and
`273e0014-4c4d-454d-96be-f03bac821358` were not found, the headset is not an
Athena. Stop option `2` and use option `1`.

## Quick start

1. Turn the headset on and keep it within about 1-2 m of the computer.
2. Do **not** pair it in Windows Bluetooth settings.
3. Close the Muse phone app and any other app that may hold the headset.
4. Run `START_NEURODRIVE.bat`, enter a session ID, and choose `1`.
5. The launcher:
   - loads the saved headset from `data/metadata/muse_device.json` if present;
   - otherwise scans over Bluetooth and selects the first Muse it finds;
   - saves a newly discovered address to `data/metadata/muse_device.json`;
   - starts muselsl with `--model auto` unless another model is configured.

The file is inside git-ignored `data/metadata/`, so headset addresses are not
published in this repository.

## Saving a specific headset

When more than one Muse is nearby, save the intended one explicitly:

```json
{
  "name": "MuseS-XXXX",
  "address": "AA:BB:CC:DD:EE:FF",
  "model": "auto"
}
```

Write it to `data/metadata/muse_device.json`, then run option `1` again. To
choose a different device, edit or delete that file (or override it for one run
with environment variables).

List nearby Muse headsets before saving:

```bash
.venv\Scripts\python.exe tools/check_muse_athena.py --scan
.venv\Scripts\python.exe -m muselsl list
```

`--model auto` probes the GATT protocol and works for Muse 2 and original Muse
S. `legacy` and `athena` remain valid explicit overrides.

## Resolution order

For the muselsl path, the target is resolved in this order:

1. Environment variables:
   - `NEURODRIVE_MUSE_ADDRESS` - BLE MAC address; set empty to skip the saved address
   - `NEURODRIVE_MUSE_NAME` - device name such as `MuseS-XXXX`
   - `NEURODRIVE_MUSELSL_MODEL` - `auto` (default), `athena`, or `legacy`
2. Local file `data/metadata/muse_device.json`
3. Bluetooth auto-discovery (first Muse found)

If no address is known, the supervisor waits in **Waiting for headset**, keeps
scanning gently, and starts muselsl as soon as a Muse advertises. If the
Bluetooth scan itself is unavailable, muselsl falls back to its own scan.

## Connection settings

| Variable | Default | Meaning |
| --- | --- | --- |
| `NEURODRIVE_MUSE_ADDRESS` | from local file | Preferred BLE address |
| `NEURODRIVE_MUSE_NAME` | from local file | Display name / name-based target |
| `NEURODRIVE_MUSELSL_MODEL` | `auto` | `auto`, `athena`, or `legacy` |
| `NEURODRIVE_MUSE_CONFIG` | `data/metadata/muse_device.json` | Alternate local device file |
| `NEURODRIVE_MUSE_SCAN` | `1` | Run the BLE preflight scan |
| `NEURODRIVE_MUSE_AUTO_ADDRESS` | `1` | Use the first discovered Muse when the configured address is absent |
| `NEURODRIVE_MUSE_SCAN_TIMEOUT` | `5` | Scan duration in seconds |
| `NEURODRIVE_MUSE_SCAN_RETRY` | `3` | Wait before scanning again when nothing is found |
| `NEURODRIVE_MUSE_CONNECT_TIMEOUT` | `30` | Seconds allowed for the EEG stream to appear |
| `NEURODRIVE_MUSE_STALE_TIMEOUT` | `8` | Seconds without EEG samples before restarting muselsl |

## 50 Hz mains interference and amplifier clipping

The classic Muse S (muselsl) raw stream is a 12-bit signal centred on zero and
clipped at about **−1000 / +999.5 µV**. If all four channels show large,
regular waves around ±1000 µV and the dashboard reports **amplitude** on every
channel, check the raw spectrum/diagnostics for 50 Hz:

- A strong 50 Hz peak plus rail-flat samples means **mains interference is
  clipping the amplifier before the EEG is digitised**.
- A 50 Hz notch or 1–45 Hz band-pass **cannot recover that data**; clipping
  creates harmonics that alias back into the EEG bands. Fix the source before
  recording.

Do this before every session:

1. **Do not charge the headset while wearing it.** Unplug the headset charger.
2. **Run the laptop on battery during the test.** Unplug the laptop charger; if
   the noise disappears, the charger/ground loop was the cause.
3. Move away from power strips, extension cords, phone/laptop chargers, monitor
   power bricks, desk lamps, speakers, and USB hubs. Try another room/outlet.
4. Clean forehead and behind-ear skin with alcohol, let it dry, clear hair from
   the electrodes, and make the headband snug.
5. Place the powered headset on a dry non-metal table away from chargers as an
   isolation test. If 50 Hz clipping remains off the head, it is not electrode
   contact — it is the electrical environment or a faulty headset.
6. If clipping persists on battery in another room and on another PC, the
   headset likely needs repair/replacement.

Software diagnostics report this explicitly:

- The live dashboard switches the waveform panel to a **display-only 1–45 Hz
  view** by default (button toggles back to raw; raw CSV recording is never
  altered). A mains/clipping banner remains visible regardless of the display
  mode.
- `tools/check_muse_athena.py --doctor` now prints raw encoding, per-channel
  clipping percentage, dominant line-noise ratio, and a `READY` / `NOT READY`
  verdict for both centred muselsl and unipolar OpenMuse data.
- These diagnostics do not change the pre-specified artifact-rejection rules or
  study results.

## Troubleshooting

- **All channels look like dense vertical waves / ±1000 µV:** see the 50 Hz
  section above. Unplug chargers and run on battery first.
- **Option 1 keeps looking for an old headset:** a previously saved address or
  environment variable is overriding discovery. Delete
  `data/metadata/muse_device.json`, or set `NEURODRIVE_MUSE_ADDRESS=` (empty)
  before launching.
- **Headset not listed by the scan:** confirm it is on, charged, not connected
  to the Muse phone app, and not paired in Windows Bluetooth settings. Turn
  Windows Bluetooth off/on, then retry.
- **OpenMuse says characteristics were not found:** that headset is original
  Muse S / Muse 2, not Athena. Use option `1`.
- **Drops during a session:** keep the headset close, disable Bluetooth power
  saving in Device Manager, and click **Reconnect Muse** in the dashboard.

## Related files

- `start.py` - launcher menu and muselsl target display
- `tools/start_muselsl.py` - muselsl command, BLE preflight, local save callback
- `tools/muse_device.py` - device config, environment resolution, BLE scan
- `neurodrive/signal_health.py` - raw-encoding-aware 50 Hz and clipping diagnostics
- `tools/session_runner.py` - supervisor, reconnect, and status reporting
- `tests/test_muse_device.py` - resolution, command, and supervisor tests
- `tests/test_signal_health.py` - mains/clipping diagnostic tests
