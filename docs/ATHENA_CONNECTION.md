# Muse S Athena connection guide

How NeuroDrive connects to the **Muse S Athena** through OpenMuse, what the
launcher does when the Bluetooth link drops, and how to diagnose problems
before a recording session.

## Quick start

1. Turn the Muse S Athena on and keep it near the computer.
2. Do **not** pair the headband in Windows Bluetooth settings. OpenMuse
   connects to it directly over BLE.
3. Close the Muse phone app and any other Bluetooth/LSL app. Run only one
   backend (OpenMuse **or** muselsl).
4. Start `START_NEURODRIVE.bat` and choose `2` (Muse S Athena / OpenMuse).
5. Watch the dashboard top bar:
   - **Muse: Waiting for headset** - no headset was found by the Bluetooth scan yet.
   - **Muse: Connecting** - OpenMuse is starting / connecting.
   - **Muse: Streaming** - EEG samples are arriving.
   - **Muse: Reconnecting (attempt N)** - the link dropped or stalled and the
     supervisor is restarting OpenMuse with backoff.
6. If the link is stuck, click **Reconnect Muse** in the dashboard top bar.

The session stays open through drops. Short gaps are marked in the raw marker
file (`STREAM_LOST`, `STREAM_RECONNECTED`, `SIGNAL_GAP_START/END`) and counted on
the dashboard, so interrupted data is never mistaken for clean data.

## What the launcher does (drop protection)

`tools/session_runner.py` supervises OpenMuse instead of only waiting for the
process to exit:

- **BLE preflight scan** - before starting OpenMuse the supervisor scans for
  Muse headsets (OpenMuse `find_muse`). If the configured address is not found
  and `NEURODRIVE_ATHENA_AUTO_ADDRESS` is enabled (default), it uses the first
  Muse found. If no headset is found, it shows *Waiting for headset* and keeps
  scanning gently instead of spawning OpenMuse over and over.
- **EEG-only streaming** - only the `EEG` sensor is requested from OpenMuse by
  default, cutting BLE traffic (the previous default also streamed `ACCGYRO`).
  This is the main lever against mid-session drops.
- **Exit + stall watchdog** - if OpenMuse exits, or stays alive but produces no
  LSL stream / no samples for several seconds, the supervisor stops it and
  starts a fresh connection.
- **Exponential backoff** - quick restart first (1 s), then 2, 5, 10, 20, 30 s
  if failures repeat. The retry counter resets after a stable connection.
- **Status + manual reconnect** - the supervisor writes
  `data/metadata/muse_status.json`; the dashboard polls `/api/muse/status` and
  its **Reconnect Muse** button writes `data/metadata/muse_reconnect.flag`,
  which the supervisor consumes immediately.

### Environment variables

| Variable | Default | Meaning |
| --- | --- | --- |
| `NEURODRIVE_ATHENA_ADDRESS` | `00:55:DA:BB:C4:8E` | Preferred headset MAC address |
| `NEURODRIVE_ATHENA_AUTO_ADDRESS` | `1` | Use the first discovered Muse if the configured MAC is not advertising |
| `NEURODRIVE_ATHENA_SCAN` | `1` | Run the BLE preflight scan before spawning OpenMuse |
| `NEURODRIVE_ATHENA_SCAN_TIMEOUT` | `5` | BLE scan duration per attempt (seconds) |
| `NEURODRIVE_ATHENA_SCAN_RETRY` | `3` | Wait before scanning again when no headset is found (seconds) |
| `NEURODRIVE_ATHENA_SENSORS` | `EEG` | Sensors passed to OpenMuse, space/comma separated: `EEG ACCGYRO OPTICS BATTERY` |
| `NEURODRIVE_ATHENA_CONNECT_TIMEOUT` | `30` | Seconds OpenMuse may take to expose an EEG stream before restart |
| `NEURODRIVE_ATHENA_STALE_TIMEOUT` | `8` | Seconds without EEG samples before restarting a connected stream |

Muse 2 / muselsl continues to use `NEURODRIVE_MUSE_ADDRESS`,
`NEURODRIVE_MUSE_NAME`, and `NEURODRIVE_MUSELSL_MODEL`.

## Connection doctor

Run this before a session or whenever the headset will not connect:

```bash
# Full diagnosis: BLE scan -> LSL stream check -> 3 s sample pull
.venv\Scripts\python.exe tools/check_muse_athena.py --doctor

# Bluetooth scan only
.venv\Scripts\python.exe tools\check_muse_athena.py --scan

# LSL streams only (no headset scan)
.venv\Scripts\python.exe tools\check_muse_athena.py

# Inspect an already-running stream for 5 s and save a report
.venv\Scripts\python.exe tools\check_muse_athena.py --test-seconds 5 --json reports\lsl_streams.json
```

When `--doctor` runs, the launcher/OpenMuse must already be streaming for the
LSL part to succeed; `--scan` works on its own and shows which Muse headsets are
advertising along with their MAC addresses.

## If the headset keeps dropping

1. **Charge / power** - a low battery weakens BLE range and increases drops.
2. **Distance** - keep the headset within ~1-2 m of the computer, away from the
   phone and microwave/Wi-Fi congestion.
3. **Bluetooth power saving** - Device Manager -> Bluetooth adapter ->
   Properties -> Power Management -> turn off *Allow the computer to turn off
   this device to save power*.
4. **USB adapter placement** - built-in laptop Bluetooth is often weaker; use a
   USB Bluetooth 5 dongle or a short USB extension cable away from USB 3 ports.
5. **Single backend** - close OpenMuse windows, muselsl, Muse apps, and other
   EEG apps. Only one program may hold the headset.
6. **No Windows pairing** - if Windows paired the Muse, remove it in Bluetooth
   settings and let OpenMuse connect directly.
7. **Dashboard reconnect** - click **Reconnect Muse**; the supervisor stops and
   restarts OpenMuse immediately and rescans for the headset.

## Related files

- `tools/start_stream.py` - OpenMuse command, sensors, scan settings.
- `tools/session_runner.py` - supervisor state machine, backoff, status file.
- `tools/check_muse_athena.py` - connection doctor and LSL checker.
- `app.py` - `/api/muse/status` and `/api/muse/reconnect`.
- `templates/fypdashboard.html` - Muse status pill and Reconnect button.
