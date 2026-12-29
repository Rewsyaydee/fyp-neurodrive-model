#!/usr/bin/env python3
"""Diagnose the Muse Bluetooth + LSL connection and raw EEG quality.

Use this before a session to confirm the headset is discoverable over Bluetooth,
that an EEG stream with the expected channels is present, and that the raw
signal is not dominated by mains interference or amplifier clipping. Works for
both OpenMuse (unipolar 0-1450) and muselsl (centred +/-1000) raw formats.

Usage:
    python tools/check_muse_athena.py                  # list LSL streams
    python tools/check_muse_athena.py --scan           # Bluetooth scan only
    python tools/check_muse_athena.py --doctor         # scan + LSL + 3 s sample pull
    python tools/check_muse_athena.py --test-seconds 3
    python tools/check_muse_athena.py --json reports/lsl_streams.json
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path
from typing import Any, List, Tuple

DEFAULT_ATHENA_ADDRESS = "00:55:DA:BB:C4:8E"

CONNECTION_TIPS = [
    "Turn the Muse on (not charging) and keep it close to the computer.",
    "Do NOT pair the headband in Windows Bluetooth settings; let muselsl/OpenMuse connect directly.",
    "Close the Muse phone app and any other Bluetooth/LSL apps; use only one backend (OpenMuse or muselsl).",
    "50 Hz mains/clipping: unplug the headset and laptop chargers, run on laptop battery, and move away from power strips.",
    "In Device Manager > Bluetooth adapter > Power Management, turn off power saving.",
    "If drops continue, use a USB Bluetooth adapter or USB extension cable away from USB 3 ports.",
    "In the live dashboard, click 'Reconnect Muse' or restart START_NEURODRIVE.bat.",
    "For noisy AF7/TP10: clean the skin, re-seat the headband, relax the jaw, and wait for all 4 channels OK.",
]


def _value(stream: Any, name: str, default: Any = "") -> Any:
    try:
        value = getattr(stream, name, default)
        return value() if callable(value) else value
    except Exception:
        return default


def _labels(stream: Any) -> list[str]:
    try:
        import xml.etree.ElementTree as ET
        root = ET.fromstring(stream.as_xml())
        return [
            (node.findtext("label") or "").strip()
            for node in root.findall(".//channels/channel")
            if (node.findtext("label") or "").strip()
        ]
    except Exception:
        return []


def print_tips() -> None:
    print("\nConnection checklist:")
    for tip in CONNECTION_TIPS:
        print(f"  - {tip}")


def ble_scan(timeout: float) -> Tuple[List[dict], int]:
    """Scan for Muse headsets. Returns (devices, exit_code)."""
    print("=" * 70)
    print(f"NeuroDrive - Bluetooth scan ({timeout:.0f} s)")
    print("=" * 70)
    try:
        from OpenMuse.muse import find_muse
    except Exception as exc:
        print("ERROR: OpenMuse Bluetooth helper is not available.")
        print(f"  {exc}")
        print("Install OpenMuse with:")
        print("  python -m pip install https://github.com/DominiqueMakowski/OpenMuse/zipball/main")
        return [], 1

    try:
        muses = list(find_muse(timeout=timeout, verbose=False) or [])
    except Exception as exc:
        print(f"ERROR: Bluetooth scan failed: {exc}")
        print("Check that Bluetooth is turned on and the adapter is working.")
        return [], 1

    if not muses:
        print("No Muse headset found.")
        print("Make sure the headset is on, not connected to a phone, and within range.")
        return [], 2

    configured = os.environ.get("NEURODRIVE_ATHENA_ADDRESS", DEFAULT_ATHENA_ADDRESS).strip()
    addresses = []
    for device in muses:
        name = str(device.get("name") or "Muse") if isinstance(device, dict) else "Muse"
        address = str(device.get("address") or "") if isinstance(device, dict) else str(device)
        if not address:
            continue
        addresses.append(address)
        marker = ""
        if configured and address.casefold() == configured.casefold():
            marker = "  <- configured address"
        print(f"Found {name}  {address}{marker}")

    if configured:
        if any(address.casefold() == configured.casefold() for address in addresses):
            print(f"\nConfigured headset {configured} is advertising.")
            return muses, 0
        print(f"\nWARNING: configured address {configured} was not found.")
        print("The launcher's auto-address option will use the first Muse it discovers")
        print("unless NEURODRIVE_ATHENA_AUTO_ADDRESS=0 is set.")
        return muses, 0

    print("\nFound Muse headset(s); the launcher will auto-select the first one.")
    return muses, 0


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--json", type=Path, help="Write a JSON report to this path")
    parser.add_argument(
        "--test-seconds",
        type=float,
        default=None,
        help="Open the best EEG stream and pull samples for this many seconds",
    )
    parser.add_argument(
        "--scan",
        action="store_true",
        help="Run a Bluetooth (BLE) scan for Muse headsets and exit",
    )
    parser.add_argument(
        "--scan-timeout",
        type=float,
        default=6.0,
        help="Bluetooth scan timeout in seconds for --scan/--doctor (default: 6)",
    )
    parser.add_argument(
        "--doctor",
        action="store_true",
        help="Run the full check: BLE scan, LSL stream check, and a 3 s sample pull",
    )
    args = parser.parse_args()

    if args.doctor:
        args.scan = True
    test_seconds = args.test_seconds
    if test_seconds is None:
        test_seconds = 3.0 if args.doctor else 0.0

    scan_code = 0
    if args.scan:
        _muses, scan_code = ble_scan(args.scan_timeout)
        if not args.doctor:
            if scan_code == 2:
                print_tips()
            return scan_code
        if scan_code != 0:
            print("\nContinuing with the LSL check in case OpenMuse is already streaming...")
        print()

    try:
        import pylsl
    except Exception as exc:
        print("ERROR: pylsl is not installed or could not be imported.")
        print(f"  {exc}")
        print("Install it with: python -m pip install pylsl")
        return 1

    print("=" * 70)
    print("NeuroDrive - LSL stream check")
    print("=" * 70)

    streams = pylsl.resolve_streams(wait_time=5.0) or []
    if not streams:
        print("No LSL streams found.")
        print("Check that the streaming backend (muselsl or OpenMuse) is running and the Muse is on.")
        print("Example: OpenMuse stream --address <ATHENA-MAC> --sensors EEG")
        if args.scan:
            print_tips()
        return scan_code if scan_code and args.scan else 2

    report = []
    for index, stream in enumerate(streams, start=1):
        info = {
            "index": index,
            "name": str(_value(stream, "name", "")),
            "type": str(_value(stream, "type", "")),
            "channels": int(_value(stream, "channel_count", 0) or 0),
            "nominal_srate": float(_value(stream, "nominal_srate", 0.0) or 0.0),
            "source_id": str(_value(stream, "source_id", "")),
            "hostname": str(_value(stream, "hostname", "")),
            "labels": _labels(stream),
        }
        report.append(info)

        print(f"\n[{index}] {info['name'] or '(unnamed)'}  type={info['type'] or '?'}")
        print(f"    channels: {info['channels']}  nominal rate: {info['nominal_srate']:.2f} Hz")
        print(f"    source_id: {info['source_id'] or '-'}")
        print(f"    hostname:  {info['hostname'] or '-'}")
        if info["labels"]:
            print(f"    labels:    {', '.join(info['labels'])}")
        else:
            print("    labels:    (not advertised)")

    eeg_candidates = [
        item for item in report
        if "eeg" in (item["type"] + " " + item["name"]).lower()
        and item["channels"] >= 4
    ]
    print("\n" + "-" * 70)
    if eeg_candidates:
        best = eeg_candidates[0]
        print(f"Best EEG candidate: [{best['index']}] {best['name']} ({best['channels']} ch, {best['nominal_srate']:.2f} Hz)")
        expected = {"AF7", "AF8", "TP9", "TP10"}
        found = {
            label.upper().replace("EEG_", "").strip()
            for label in best["labels"]
        }
        missing = sorted(expected - found)
        if missing:
            print(f"WARNING: expected Muse labels missing: {', '.join(missing)}")
        else:
            print("Expected Muse labels found: AF7, AF8, TP9, TP10")
    else:
        print("No EEG stream with at least 4 channels found.")
        print("Make sure OpenMuse is streaming EEG, not only PPG/IMU.")

    sample_count = None
    channel_report: List[Tuple[str, Dict[str, Any]]] = []
    signal_diagnostics: Optional[Dict[str, Any]] = None
    if test_seconds > 0 and eeg_candidates:
        best_index = eeg_candidates[0]["index"] - 1
        inlet = pylsl.StreamInlet(streams[best_index], max_buflen=8, recover=True)
        print(f"\nPulling samples for {test_seconds:.1f} s ...")
        count = 0
        samples: List[List[float]] = []
        deadline = time.monotonic() + test_seconds
        while time.monotonic() < deadline:
            sample, _timestamp = inlet.pull_sample(timeout=0.25)
            if sample is not None:
                count += 1
                try:
                    samples.append([float(value) for value in sample])
                except (TypeError, ValueError):
                    pass
        elapsed = max(1e-9, test_seconds)
        print(f"Received {count} samples (~{count / elapsed:.1f} Hz).")
        if count == 0:
            print("WARNING: no samples received. Check OpenMuse and Bluetooth.")
        sample_count = count
        inlet.close_stream()

        # Per-channel contact diagnostics for the four Muse EEG channels.
        best = eeg_candidates[0]
        labels = [str(label).upper().replace("EEG_", "").strip() for label in best["labels"]]
        if samples and labels:
            print("\nPer-channel amplitude check:")
            for target in ("AF7", "AF8", "TP9", "TP10"):
                try:
                    index = labels.index(target)
                except ValueError:
                    print(f"  {target:4s}: label not advertised")
                    continue
                values = [row[index] for row in samples if index < len(row)]
                if not values:
                    print(f"  {target:4s}: no samples")
                    continue
                mean = sum(values) / len(values)
                variance = sum((value - mean) ** 2 for value in values) / len(values)
                std = variance ** 0.5
                p2p = max(values) - min(values)
                zero_pct = sum(1 for value in values if abs(value) < 1e-6) / len(values) * 100.0
                rail_pct = sum(1 for value in values if abs(abs(value) - 1450.0) <= 1e-6) / len(values) * 100.0
                bad = std < 0.5 or p2p > 100.0 or zero_pct > 5.0 or rail_pct > 5.0
                metrics = {
                    "mean": round(mean, 1),
                    "std": round(std, 1),
                    "p2p": round(p2p, 1),
                    "zero_pct": round(zero_pct, 1),
                    "rail_pct": round(rail_pct, 1),
                    "bad": bool(bad),
                }
                channel_report.append((target, metrics))
                status_text = "BAD - re-seat electrode" if bad else "OK"
                print(
                    f"  {target:4s}: mean={metrics['mean']} std={metrics['std']} "
                    f"p2p={metrics['p2p']} zero={metrics['zero_pct']}% rail={metrics['rail_pct']}% "
                    f"-> {status_text}"
                )
            if any(metrics["bad"] for _name, metrics in channel_report):
                print(
                    "  Tip: clean AF7/TP10 skin, re-seat the headband, keep the jaw relaxed, "
                    "and wait for all 4 channels to show OK before recording."
                )

        # Encoding-aware mains/clipping diagnosis (classic Muse S vs OpenMuse).
        if samples and all(label in labels for label in ("AF7", "AF8", "TP9", "TP10")):
            try:
                import numpy as np
                from neurodrive.signal_health import analyze_signal_diagnostics

                matrix = np.asarray(
                    [
                        [row[labels.index(label)] for row in samples]
                        for label in ("AF7", "AF8", "TP9", "TP10")
                    ],
                    dtype=float,
                )
                signal_diagnostics = analyze_signal_diagnostics(
                    matrix, float(best["nominal_srate"] or 256.0)
                )
                print("\nMains / clipping diagnostic:")
                encoding = signal_diagnostics.get("encoding")
                print(f"  Raw encoding: {encoding}")
                clip_pcts = signal_diagnostics.get("clip_fractions") or {}
                print(
                    "  Rail/clipping: "
                    + ", ".join(f"{name}={float(value) * 100.0:.1f}%" for name, value in clip_pcts.items())
                )
                line_hz = signal_diagnostics.get("line_noise_hz")
                ratio = float(signal_diagnostics.get("line_noise_ratio") or 0.0)
                if line_hz:
                    print(f"  Strongest line noise: {line_hz:g} Hz (ratio {ratio:.1f}x in-band baseline)")
                else:
                    print(f"  Line noise: none dominant (best ratio {ratio:.1f}x)")
                print(f"  Assessment: {signal_diagnostics.get('issue', 'ok')}")
                hint = str(signal_diagnostics.get("hint") or "")
                if hint:
                    print(f"  Action: {hint}")
            except Exception as exc:
                print(f"  Could not compute mains/clipping diagnostics: {exc}")

    if args.json:
        args.json.parent.mkdir(parents=True, exist_ok=True)
        args.json.write_text(json.dumps(report, indent=2), encoding="utf-8")
        print(f"\nWrote JSON report: {args.json}")

    print("\nDone.")
    if args.doctor:
        channel_bad = any(metrics["bad"] for _name, metrics in channel_report)
        signal_bad = bool(signal_diagnostics and signal_diagnostics.get("issue") != "ok")
        healthy = (
            bool(eeg_candidates)
            and (sample_count is None or sample_count > 0)
            and not channel_bad
            and not signal_bad
        )
        if not healthy:
            print("\nDoctor result: NOT READY")
            if channel_bad:
                print("One or more EEG channels failed the contact check (see per-channel output above).")
            if signal_bad:
                print(str(signal_diagnostics.get("hint") or "Mains interference or clipping was detected."))
            print_tips()
            return 2 if not eeg_candidates else 3
        print("\nDoctor result: READY (Muse headset and EEG stream look good).")
    return scan_code if (args.scan and scan_code == 1 and not args.doctor) else 0


if __name__ == "__main__":
    sys.exit(main())
