#!/usr/bin/env python3
"""Generate the pre-recorded neural TTS cue WAV files for the protocol.

Cue texts and output filenames come from ``config/protocol.json`` (each stage's
``tts`` and ``tts_audio`` fields). By default every cue is generated with the
Edge neural voice ``en-US-AriaNeural`` and written as 48 kHz stereo 16-bit WAV
into ``static/protocol/tts/``.

Requirements (only needed when regenerating, not at runtime):
    python -m pip install edge-tts
    ffmpeg on PATH is optional; without it pygame converts the MP3 cue to WAV.

Examples:
    .venv\\Scripts\\python.exe tools\\generate_tts_assets.py
    .venv\\Scripts\\python.exe tools\\generate_tts_assets.py --voice en-GB-SoniaNeural
    .venv\\Scripts\\python.exe tools\\generate_tts_assets.py --list
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import shutil
import subprocess
import sys
import tempfile
import wave
from pathlib import Path
from typing import Dict, List, Optional

ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / "config" / "protocol.json"
DEFAULT_OUTPUT = ROOT / "static" / "protocol" / "tts"
DEFAULT_VOICE = "en-US-AriaNeural"


def load_cues(config_path: Path) -> Dict[str, str]:
    """Return {filename: text} from the stage tts_audio/tts fields."""
    data = json.loads(config_path.read_text(encoding="utf-8"))
    cues: Dict[str, str] = {}
    for stage in data.get("stages") or []:
        audio = str(stage.get("tts_audio") or "").strip()
        text = " ".join(str(stage.get("tts") or "").split())
        if not audio or not text:
            continue
        filename = Path(audio).name
        if filename in cues and cues[filename] != text:
            raise ValueError(
                f"Cue file {filename} is shared by stages with different text: "
                f"{cues[filename]!r} vs {text!r}"
            )
        cues[filename] = text
    if not cues:
        raise ValueError(f"No tts_audio cues found in {config_path}")
    return cues


def convert_with_ffmpeg(ffmpeg: str, source: Path, target: Path) -> None:
    subprocess.run(
        [
            ffmpeg,
            "-hide_banner",
            "-loglevel",
            "error",
            "-y",
            "-i",
            str(source),
            "-ar",
            "48000",
            "-ac",
            "2",
            "-c:a",
            "pcm_s16le",
            str(target),
        ],
        check=True,
    )


def convert_with_pygame(source: Path, target: Path) -> None:
    os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
    os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
    import pygame

    if not pygame.mixer.get_init():
        pygame.mixer.init(frequency=48000, size=-16, channels=2, buffer=1024)
    try:
        sound = pygame.mixer.Sound(str(source))
        samples = pygame.sndarray.array(sound)
        pcm = samples.astype("<i2", copy=False).tobytes()
    finally:
        try:
            pygame.mixer.quit()
        except Exception:
            pass
    with wave.open(str(target), "wb") as handle:
        handle.setnchannels(2)
        handle.setsampwidth(2)
        handle.setframerate(48000)
        handle.writeframes(pcm)


def convert_to_wav(source: Path, target: Path, ffmpeg: Optional[str]) -> None:
    temp_target = target.with_name(target.stem + ".tmp.wav")
    try:
        if ffmpeg:
            convert_with_ffmpeg(ffmpeg, source, temp_target)
        else:
            convert_with_pygame(source, temp_target)
        temp_target.replace(target)
    finally:
        try:
            if temp_target.exists():
                temp_target.unlink()
        except Exception:
            pass


async def generate_cue(
    text: str,
    target: Path,
    *,
    voice: str,
    rate: str,
    volume: str,
    pitch: str,
    ffmpeg: Optional[str],
) -> None:
    import edge_tts

    with tempfile.TemporaryDirectory() as temp_dir:
        mp3 = Path(temp_dir) / "cue.mp3"
        communicate = edge_tts.Communicate(
            text,
            voice,
            rate=rate,
            volume=volume,
            pitch=pitch,
        )
        await communicate.save(str(mp3))
        if not mp3.is_file() or mp3.stat().st_size <= 0:
            raise RuntimeError(f"Edge TTS produced no audio for {target.name}")
        convert_to_wav(mp3, target, ffmpeg)


async def generate_all(args: argparse.Namespace) -> int:
    cues = load_cues(args.config)
    output_dir: Path = args.output_dir
    output_dir.mkdir(parents=True, exist_ok=True)
    ffmpeg = shutil.which("ffmpeg")
    if ffmpeg is None and args.ffmpeg_only:
        print("ffmpeg was not found on PATH.", file=sys.stderr)
        return 1
    print(
        f"Generating {len(cues)} cue WAV files with voice {args.voice} "
        f"({args.rate}, {args.volume}, {args.pitch}) -> {output_dir}"
    )
    for index, (filename, text) in enumerate(cues.items(), start=1):
        target = output_dir / filename
        if args.skip_existing and target.is_file() and target.stat().st_size > 0:
            print(f"[{index}/{len(cues)}] skip {filename} (exists)")
            continue
        print(f"[{index}/{len(cues)}] {filename}: {text}")
        await generate_cue(
            text,
            target,
            voice=args.voice,
            rate=args.rate,
            volume=args.volume,
            pitch=args.pitch,
            ffmpeg=ffmpeg,
        )
        print(f"    -> {target.relative_to(ROOT) if target.is_relative_to(ROOT) else target} "
              f"({target.stat().st_size} bytes)")
    print("Done.")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=CONFIG)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--voice", default=DEFAULT_VOICE)
    parser.add_argument("--rate", default="+0%", help="Edge TTS rate, e.g. +0%% or -5%%")
    parser.add_argument("--volume", default="+0%", help="Edge TTS volume, e.g. +0%%")
    parser.add_argument("--pitch", default="+0Hz", help="Edge TTS pitch, e.g. +0Hz")
    parser.add_argument("--skip-existing", action="store_true")
    parser.add_argument("--ffmpeg-only", action="store_true")
    parser.add_argument("--list", action="store_true", help="List cue files and exit")
    args = parser.parse_args()
    cues = load_cues(args.config)
    if args.list:
        for filename, text in cues.items():
            print(f"{filename}: {text}")
        return 0
    try:
        import edge_tts  # noqa: F401
    except Exception as exc:
        print(
            "edge-tts is required to regenerate cues: "
            "python -m pip install edge-tts "
            f"({exc})",
            file=sys.stderr,
        )
        return 1
    return asyncio.run(generate_all(args))


if __name__ == "__main__":
    raise SystemExit(main())
