#!/usr/bin/env python3
"""Prepare the latest IEEE Markdown draft for Google Docs.

Outputs a plain-text upload file and a JSON payload with heading offsets. The
JSON is fetched by the One Google Docs connector and inserted with heading
styles, so the collaborative Google Doc is readable instead of blank.
"""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from typing import Any, Dict, List, Tuple

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_SOURCE = ROOT / "docs" / "paper" / "NeuroDrive_FYP2_IEEE_Paper.md"
DEFAULT_TEXT = ROOT / "docs" / "paper" / "NeuroDrive_FYP2_GoogleDocs.txt"
DEFAULT_JSON = ROOT / "docs" / "paper" / "NeuroDrive_FYP2_GoogleDoc_upload.json"


def clean_inline(text: str) -> str:
    text = re.sub(r"!\[([^\]]*)\]\([^)]+\)", r"\1", text)
    text = re.sub(r"\[([^\]]+)\]\(([^)]+)\)", r"\1 (\2)", text)
    text = re.sub(r"`([^`]+)`", r"\1", text)
    text = re.sub(r"\*\*([^*]+)\*\*", r"\1", text)
    text = re.sub(r"\*([^*]+)\*", r"\1", text)
    # Do not treat underscores as emphasis: the paper uses names such as
    # IEEE_Formatting_Guide.md and AR_rest. Removing them corrupts the text.
    text = re.sub(r"<[^>]+>", "", text)
    return text.rstrip()


def convert(source: Path) -> Tuple[str, List[Dict[str, Any]], int]:
    lines = source.read_text(encoding="utf-8").replace("\r\n", "\n").split("\n")
    output: List[str] = []
    headings: List[Dict[str, Any]] = []
    offset = 0
    title_length = 0

    for raw in lines:
        line = raw.rstrip()
        if line.strip().startswith("```"):
            continue
        if re.match(r"^\s*\|?[-:| ]+\|?\s*$", line):
            continue
        if line.strip() in {"---", "***", "___"}:
            line = ""
        if line.startswith(">"):
            line = line.lstrip(">").lstrip()

        level = 0
        match = re.match(r"^(#{1,3})\s+(.*)$", line)
        if match:
            level = len(match.group(1))
            line = match.group(2).strip()
        line = clean_inline(line)
        if not line and (not output or not output[-1]):
            continue

        start = offset
        output.append(line)
        offset += len(line) + 1
        if level:
            headings.append({"start": start, "end": offset, "level": level})
            if level == 1 and not title_length:
                title_length = len(line)

    text = "\n".join(output).rstrip() + "\n"
    return text, headings, title_length


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", type=Path, default=DEFAULT_SOURCE)
    parser.add_argument("--text", type=Path, default=DEFAULT_TEXT)
    parser.add_argument("--json", type=Path, default=DEFAULT_JSON)
    args = parser.parse_args()

    text, headings, title_length = convert(args.source)
    payload = {
        "source": str(args.source),
        "text": text,
        "headings": headings,
        "title_length": title_length,
        "characters": len(text),
        "lines": text.count("\n"),
    }
    args.text.parent.mkdir(parents=True, exist_ok=True)
    args.text.write_text(text, encoding="utf-8")
    args.json.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    print(f"Text:   {args.text} ({len(text)} characters)")
    print(f"JSON:   {args.json} ({len(headings)} headings)")
    print(f"Title:  {text.splitlines()[0][:100]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
