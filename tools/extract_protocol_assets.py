#!/usr/bin/env python3
"""Extract and compress protocol media from references/TarkeezNeuroslide.pptx.

Creates:
    static/protocol/images/{happy,calm,sad,fear}.jpg
    static/protocol/videos/{happy,calm,sad,fear}.webm
    static/protocol/audio/{happy,calm,sad,fear}.ogg

Requires ffmpeg + ffprobe on PATH for the video compression step. The images
are the poster JPEGs embedded in the PPTX emotion slides. The 60 s MP4 clips are
re-encoded to small 720p VP9/Opus WebM files (stereo audio preserved) for
browser and Qt WebEngine visual playback, and their original stereo audio is
also extracted to OGG Vorbis for the single server-side stage audio player.
"""

from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PPTX = ROOT / "references" / "TarkeezNeuroslide.pptx"
OUT_IMAGES = ROOT / "static" / "protocol" / "images"
OUT_VIDEOS = ROOT / "static" / "protocol" / "videos"
OUT_AUDIO = ROOT / "static" / "protocol" / "audio"

MEDIA_MAP = {
    "happy": {"image": "ppt/media/image3.jpeg", "video": "ppt/media/media1.mp4"},
    "calm": {"image": "ppt/media/image4.jpeg", "video": "ppt/media/media2.mp4"},
    "sad": {"image": "ppt/media/image5.jpeg", "video": "ppt/media/media3.mp4"},
    "fear": {"image": "ppt/media/image6.jpeg", "video": "ppt/media/media4.mp4"},
}


def extract_images(pptx: Path) -> None:
    OUT_IMAGES.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(pptx) as archive:
        for name, mapping in MEDIA_MAP.items():
            data = archive.read(mapping["image"])
            target = OUT_IMAGES / f"{name}.jpg"
            target.write_bytes(data)
            print(f"image {name}: {target.relative_to(ROOT)} ({len(data)} bytes)")


def compress_videos(pptx: Path, crf: int = 36, height: int = 720) -> None:
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise RuntimeError("ffmpeg is required for video compression but was not found on PATH")
    OUT_VIDEOS.mkdir(parents=True, exist_ok=True)
    OUT_AUDIO.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as temp_dir:
        temp = Path(temp_dir)
        with zipfile.ZipFile(pptx) as archive:
            for name, mapping in MEDIA_MAP.items():
                source = temp / f"{name}.mp4"
                source.write_bytes(archive.read(mapping["video"]))
                target = OUT_VIDEOS / f"{name}.webm"
                command = [
                    ffmpeg,
                    "-hide_banner",
                    "-loglevel",
                    "error",
                    "-y",
                    "-i",
                    str(source),
                    "-map",
                    "0:v:0",
                    "-map",
                    "0:a:0",
                    "-vf",
                    f"scale={height}:-2",
                    "-c:v",
                    "libvpx-vp9",
                    "-crf",
                    str(crf),
                    "-b:v",
                    "0",
                    "-row-mt",
                    "1",
                    "-cpu-used",
                    "4",
                    "-deadline",
                    "good",
                    "-c:a",
                    "libopus",
                    "-b:a",
                    "96k",
                    "-ac",
                    "2",
                    str(target),
                ]
                subprocess.run(command, check=True)
                print(f"video {name}: {target.relative_to(ROOT)} ({target.stat().st_size} bytes)")
                audio_target = OUT_AUDIO / f"{name}.ogg"
                audio_command = [
                    ffmpeg,
                    "-hide_banner",
                    "-loglevel",
                    "error",
                    "-y",
                    "-i",
                    str(source),
                    "-vn",
                    "-map",
                    "0:a:0",
                    "-c:a",
                    "libvorbis",
                    "-q:a",
                    "5",
                    "-ac",
                    "2",
                    str(audio_target),
                ]
                subprocess.run(audio_command, check=True)
                print(f"audio {name}: {audio_target.relative_to(ROOT)} ({audio_target.stat().st_size} bytes)")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--pptx", type=Path, default=PPTX)
    parser.add_argument("--images-only", action="store_true")
    parser.add_argument("--videos-only", action="store_true")
    parser.add_argument("--crf", type=int, default=36)
    args = parser.parse_args()
    if not args.pptx.is_file():
        print(f"PPTX not found: {args.pptx}", file=sys.stderr)
        return 1
    if not args.videos_only:
        extract_images(args.pptx)
    if not args.images_only:
        compress_videos(args.pptx, crf=args.crf)
    print("Done.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
