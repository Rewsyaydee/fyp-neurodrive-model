#!/usr/bin/env python3
"""Record raw Muse S Athena EEG from LSL to CSV for a NeuroDrive session.

This is a standalone fallback recorder. The live dashboard (`app.py`) now
records raw EEG, features, and markers itself, so use this script only when the
dashboard is not running. It can run alongside `tools/lsl_marker.py` and
`tools/g29_logger.py` if you prefer the older multi-process workflow.

Usage:
    python tools/record_session.py --session-id P01_S01
    python tools/record_session.py --session-id PILOT01 --seconds 60
    python tools/record_session.py --list

Output:
    data/raw/<session>_eeg_raw.csv
    data/raw/<session>_session.json

The recorder flushes to disk every second. Press Ctrl+C to stop cleanly.
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import Any

TARGET_LABELS = ("AF7", "AF8", "TP9", "TP10")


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
        ]
    except Exception:
        return []


def _canonical_label(label: str) -> str:
    text = label.strip().upper().replace("EEG_", "").replace("EEG", "").replace("-", "_").strip()
    aliases = {
        "AF7": "AF7", "AF8": "AF8", "TP9": "TP9", "TP10": "TP10",
        "TP9_": "TP9", "TP10_": "TP10",
    }
    return aliases.get(text, text)


def _find_eeg_stream(pylsl: Any) -> Any:
    streams = pylsl.resolve_streams(wait_time=5.0) or []
    candidates = []
    for stream in streams:
        name = str(_value(stream, "name", "")).lower()
        stream_type = str(_value(stream, "type", "")).lower()
        channels = int(_value(stream, "channel_count", 0) or 0)
        labels = [_canonical_label(x) for x in _labels(stream)]
        score = 0
        if "muse" in name:
            score += 100
        if "eeg" in stream_type:
            score += 50
        if channels >= 4:
            score += 20
        if all(label in labels for label in TARGET_LABELS):
            score += 100
        if score > 0:
            candidates.append((score, stream, labels))
    if not candidates:
        return None
    candidates.sort(key=lambda item: item[0], reverse=True)
    return candidates[0]


def _format_iso() -> str:
    return datetime.now().isoformat(timespec="milliseconds")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--session-id", help="e.g. P01_S01")
    parser.add_argument("--output", type=Path, default=None)
    parser.add_argument("--seconds", type=float, default=0.0, help="Stop after N seconds; 0 = until Ctrl+C")
    parser.add_argument("--list", action="store_true", help="List LSL streams and exit")
    parser.add_argument("--no-marker", action="store_true", help="Do not subscribe to markers (EEG only)")
    args = parser.parse_args()

    try:
        import pylsl
    except Exception as exc:
        print("ERROR: pylsl is not installed or could not be imported.")
        print(f"  {exc}")
        print("Install it with: python -m pip install pylsl")
        return 1

    if args.list:
        streams = pylsl.resolve_streams(wait_time=5.0) or []
        if not streams:
            print("No LSL streams found. Is OpenMuse running?")
            return 2
        for index, stream in enumerate(streams, start=1):
            print(f"[{index}] {_value(stream, 'name', '(unnamed)')}  "
                  f"type={_value(stream, 'type', '?')}  "
                  f"channels={_value(stream, 'channel_count', '?')}  "
                  f"rate={_value(stream, 'nominal_srate', '?')}  "
                  f"labels={', '.join(_labels(stream))}")
        return 0

    if not args.session_id:
        print("ERROR: --session-id is required unless --list is used.")
        return 1

    found = _find_eeg_stream(pylsl)
    if found is None:
        print("No Muse/EEG stream found. Start OpenMuse and check the Bluetooth connection.")
        return 2
    _score, stream, labels = found
    stream_name = str(_value(stream, "name", ""))
    stream_type = str(_value(stream, "type", ""))
    channel_count = int(_value(stream, "channel_count", len(labels)) or len(labels))
    nominal_srate = float(_value(stream, "nominal_srate", 0.0) or 0.0)

    print("=" * 64)
    print("NeuroDrive raw EEG recorder")
    print("=" * 64)
    print(f"Session: {args.session_id}")
    print(f"Stream:  {stream_name} ({stream_type}), {channel_count} channels")
    print(f"Labels:  {', '.join(labels)}")
    print(f"Rate:    {nominal_srate:.2f} Hz")
    if nominal_srate and abs(nominal_srate - 256.0) > 1.0:
        print("WARNING: nominal rate is not 256 Hz. Record it in the session metadata.")

    inlet = pylsl.StreamInlet(stream, max_buflen=60, recover=True)
    marker_inlet = None
    marker_labels: list[str] = []
    if not args.no_marker:
        try:
            marker_streams = pylsl.resolve_byprop("name", "NeuroDrive_Markers", timeout=1.0)
            if marker_streams:
                marker_inlet = pylsl.StreamInlet(marker_streams[0], max_buflen=60, recover=True)
                marker_labels = _labels(marker_streams[0])
                print("Marker stream: connected")
            else:
                print("Marker stream: not found (EEG-only recording)")
        except Exception as exc:
            print(f"Marker stream: unavailable ({exc})")

    output = args.output or Path("data") / "raw" / f"{args.session_id}_eeg_raw.csv"
    output.parent.mkdir(parents=True, exist_ok=True)
    metadata_path = output.with_name(f"{args.session_id}_session.json")
    marker_path = output.with_name(f"{args.session_id}_markers.csv")

    metadata = {
        "session_id": args.session_id,
        "started_at": _format_iso(),
        "stream_name": stream_name,
        "stream_type": stream_type,
        "channel_count": channel_count,
        "channel_labels": labels,
        "nominal_srate_hz": nominal_srate,
        "target_labels": list(TARGET_LABELS),
        "recorder": "tools/record_session.py",
        "lsl_library": getattr(pylsl, "__version__", "unknown"),
    }

    print(f"Output:  {output}")
    print("Press Ctrl+C to stop. Data are flushed every second.")
    print()

    # Determine source indices for the four target labels; fall back to the
    # first four channels if the labels are not advertised.
    indices = []
    canonical = [_canonical_label(x) for x in labels]
    for target in TARGET_LABELS:
        if target in canonical:
            indices.append(canonical.index(target))
    if len(indices) != 4:
        print(f"WARNING: could not map all labels; using first four channels.")
        indices = list(range(min(4, channel_count)))

    sample_count = 0
    marker_count = 0
    last_flush = time.monotonic()
    start = time.monotonic()
    deadline = start + args.seconds if args.seconds > 0 else None

    with output.open("w", newline="", encoding="utf-8") as eeg_file, \
            marker_path.open("w", newline="", encoding="utf-8") as marker_file:
        eeg_writer = csv.writer(eeg_file)
        marker_writer = csv.writer(marker_file)
        eeg_writer.writerow(["sample_index", "lsl_time_s", "host_time_iso",
                             "af7", "af8", "tp9", "tp10"])
        marker_writer.writerow(["event_index", "marker", "lsl_time_s", "host_time_iso"])
        eeg_file.flush()
        marker_file.flush()

        try:
            while True:
                sample, timestamp = inlet.pull_sample(timeout=0.25)
                if sample is not None:
                    values = [sample[i] for i in indices]
                    eeg_writer.writerow([
                        sample_count,
                        f"{timestamp:.6f}",
                        _format_iso(),
                        *[f"{float(v):.6f}" for v in values],
                    ])
                    sample_count += 1

                if marker_inlet is not None:
                    marker_sample, marker_timestamp = marker_inlet.pull_sample(timeout=0.0)
                    if marker_sample:
                        marker_writer.writerow([
                            marker_count,
                            str(marker_sample[0]),
                            f"{marker_timestamp:.6f}",
                            _format_iso(),
                        ])
                        marker_count += 1

                now = time.monotonic()
                if now - last_flush >= 1.0:
                    eeg_file.flush()
                    marker_file.flush()
                    last_flush = now
                if deadline is not None and now >= deadline:
                    break
        except KeyboardInterrupt:
            print("\nStopping recorder...")
        finally:
            eeg_file.flush()
            marker_file.flush()
            metadata["ended_at"] = _format_iso()
            metadata["duration_s"] = round(time.monotonic() - start, 3)
            metadata["samples"] = sample_count
            metadata["markers"] = marker_count
            metadata_path.write_text(json.dumps(metadata, indent=2), encoding="utf-8")
            try:
                inlet.close_stream()
            except Exception:
                pass
            if marker_inlet is not None:
                try:
                    marker_inlet.close_stream()
                except Exception:
                    pass
            print(f"Recorded {sample_count} EEG samples and {marker_count} markers.")
            print(f"Metadata: {metadata_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
