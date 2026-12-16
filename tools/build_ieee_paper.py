#!/usr/bin/env python3
"""Build an IEEE-style .docx draft from the Markdown paper source.

This is a convenience converter, not a replacement for the official IEEE
template. It creates a two-column US-Letter draft that is easy to paste into
`docs/paper/_template/IEEE_Conference_Template.docx` for final formatting.

Usage:
    python tools/build_ieee_paper.py
    python tools/build_ieee_paper.py --source docs/paper/NeuroDrive_FYP2_IEEE_Paper.md
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

from docx import Document
from docx.enum.section import WD_SECTION
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Mm, Pt, RGBColor


ROOT = Path(__file__).resolve().parent.parent
DEFAULT_SOURCE = ROOT / "docs" / "paper" / "NeuroDrive_FYP2_IEEE_Paper.md"
DEFAULT_OUTPUT = ROOT / "docs" / "paper" / "NeuroDrive_FYP2_IEEE_Paper.docx"


def set_run_font(run, size: float | None = None, bold: bool | None = None,
                 italic: bool | None = None) -> None:
    run.font.name = "Times New Roman"
    run._element.rPr.rFonts.set(qn("w:eastAsia"), "Times New Roman")
    if size is not None:
        run.font.size = Pt(size)
    if bold is not None:
        run.bold = bold
    if italic is not None:
        run.italic = italic


def add_inline_runs(paragraph, text: str) -> None:
    """Very small inline formatter for **bold**, *italic*, and `code`."""
    pattern = re.compile(r"(\*\*[^*]+\*\*|\*[^*]+\*|`[^`]+`)")
    position = 0
    for match in pattern.finditer(text):
        if match.start() > position:
            run = paragraph.add_run(text[position:match.start()])
            set_run_font(run)
        token = match.group(0)
        if token.startswith("**"):
            run = paragraph.add_run(token[2:-2])
            set_run_font(run, bold=True)
        elif token.startswith("*"):
            run = paragraph.add_run(token[1:-1])
            set_run_font(run, italic=True)
        else:
            run = paragraph.add_run(token[1:-1])
            set_run_font(run)
            run.font.name = "Courier New"
        position = match.end()
    if position < len(text):
        run = paragraph.add_run(text[position:])
        set_run_font(run)


def set_columns(section, count: int) -> None:
    sect_pr = section._sectPr
    cols = sect_pr.xpath("./w:cols")
    if not cols:
        cols = [OxmlElement("w:cols")]
        sect_pr.append(cols[0])
    cols[0].set(qn("w:num"), str(count))
    cols[0].set(qn("w:space"), "360")  # 0.25 inch


def add_page_number_footer(section) -> None:
    footer = section.footer
    paragraph = footer.paragraphs[0]
    paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = paragraph.add_run()
    fld_char1 = OxmlElement("w:fldChar")
    fld_char1.set(qn("w:fldCharType"), "begin")
    instr_text = OxmlElement("w:instrText")
    instr_text.set(qn("xml:space"), "preserve")
    instr_text.text = "PAGE"
    fld_char2 = OxmlElement("w:fldChar")
    fld_char2.set(qn("w:fldCharType"), "end")
    run._r.append(fld_char1)
    run._r.append(instr_text)
    run._r.append(fld_char2)
    set_run_font(run, size=8)


def parse_table(lines: list[str]) -> list[list[str]]:
    rows = []
    for line in lines:
        stripped = line.strip().strip("|")
        if not stripped:
            continue
        cells = [cell.strip() for cell in stripped.split("|")]
        if all(re.fullmatch(r":?-{2,}:?", cell) for cell in cells):
            continue
        rows.append(cells)
    return rows


def add_table(document: Document, rows: list[list[str]]) -> None:
    if not rows:
        return
    width = max(len(row) for row in rows)
    table = document.add_table(rows=len(rows), cols=width)
    table.style = "Table Grid"
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    table.autofit = True
    for row_index, row in enumerate(rows):
        for col_index in range(width):
            cell = table.cell(row_index, col_index)
            text = row[col_index] if col_index < len(row) else ""
            cell.text = ""
            paragraph = cell.paragraphs[0]
            add_inline_runs(paragraph, text)
            for run in paragraph.runs:
                run.font.size = Pt(8)
                if row_index == 0:
                    run.bold = True


def build(source: Path, output: Path) -> Path:
    lines = source.read_text(encoding="utf-8").splitlines()
    if not lines:
        raise ValueError(f"Paper source is empty: {source}")

    document = Document()
    section = document.sections[0]
    # Match the provided IEEE template: A4, narrow side margins, two-column body.
    section.page_width = Mm(210)
    section.page_height = Mm(297)
    section.top_margin = Mm(19.05)
    section.bottom_margin = Mm(25.4)
    section.left_margin = Mm(15.75)
    section.right_margin = Mm(15.75)

    normal = document.styles["Normal"]
    normal.font.name = "Times New Roman"
    normal.font.size = Pt(10)
    normal.paragraph_format.space_after = Pt(0)
    normal.paragraph_format.line_spacing = 1.0

    # Keep the draft free of page numbers; the official IEEE template does not
    # use page numbers in the paper body.

    title_done = False
    abstract_done = False
    in_body = False
    paragraph_buffer: list[str] = []
    table_buffer: list[str] = []
    in_table = False
    in_code = False

    def flush_paragraph() -> None:
        nonlocal paragraph_buffer
        text = " ".join(part.strip() for part in paragraph_buffer).strip()
        paragraph_buffer = []
        if not text:
            return
        paragraph = document.add_paragraph()
        paragraph.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
        paragraph.paragraph_format.first_line_indent = Inches(0.2)
        paragraph.paragraph_format.space_after = Pt(2)
        add_inline_runs(paragraph, text)

    def flush_table() -> None:
        nonlocal table_buffer, in_table
        if table_buffer:
            add_table(document, parse_table(table_buffer))
            # Spacer after table
            spacer = document.add_paragraph()
            spacer.paragraph_format.space_after = Pt(2)
            for run in spacer.runs:
                set_run_font(run, size=8)
        table_buffer = []
        in_table = False

    for raw_line in lines:
        line = raw_line.rstrip()
        stripped = line.strip()

        if stripped.startswith("```"):
            in_code = not in_code
            continue
        if in_code:
            paragraph = document.add_paragraph()
            paragraph.paragraph_format.left_indent = Inches(0.2)
            run = paragraph.add_run(line)
            set_run_font(run, size=8)
            run.font.name = "Courier New"
            continue

        if stripped.startswith("|"):
            if not in_table:
                flush_paragraph()
                in_table = True
            table_buffer.append(stripped)
            continue
        elif in_table:
            flush_table()

        if not stripped:
            flush_paragraph()
            continue

        if stripped.startswith("# "):
            flush_paragraph()
            title = stripped[2:].strip()
            paragraph = document.add_paragraph()
            paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
            paragraph.paragraph_format.space_before = Pt(12)
            paragraph.paragraph_format.space_after = Pt(8)
            run = paragraph.add_run(title)
            set_run_font(run, size=24, bold=False)
            title_done = True
            continue

        if stripped.startswith("## "):
            flush_paragraph()
            heading = stripped[3:].strip()
            heading_lower = heading.lower()
            # Title, authors, abstract, and keywords span both columns.
            # The first real body heading starts the two-column section.
            if title_done and not in_body and not (
                heading_lower.startswith("abstract")
                or heading_lower.startswith("keywords")
                or heading_lower.startswith("author")
            ):
                body_section = document.add_section(WD_SECTION.CONTINUOUS)
                set_columns(body_section, 2)
                in_body = True
            paragraph = document.add_paragraph()
            paragraph.paragraph_format.space_before = Pt(8)
            paragraph.paragraph_format.space_after = Pt(2)
            run = paragraph.add_run(heading)
            set_run_font(run, size=10, bold=False)
            run.font.small_caps = True
            if heading_lower.startswith("abstract"):
                abstract_done = True
            continue

        if stripped.startswith("### "):
            flush_paragraph()
            heading = stripped[4:].strip()
            paragraph = document.add_paragraph()
            paragraph.paragraph_format.space_before = Pt(4)
            paragraph.paragraph_format.space_after = Pt(1)
            run = paragraph.add_run(heading)
            set_run_font(run, size=10, italic=True)
            continue

        if stripped.startswith("#### "):
            flush_paragraph()
            heading = stripped[5:].strip()
            paragraph = document.add_paragraph()
            paragraph.paragraph_format.space_before = Pt(2)
            paragraph.paragraph_format.space_after = Pt(1)
            run = paragraph.add_run(heading)
            set_run_font(run, size=10, italic=True)
            continue

        if stripped.startswith("> "):
            flush_paragraph()
            paragraph = document.add_paragraph()
            paragraph.paragraph_format.left_indent = Inches(0.2)
            paragraph.paragraph_format.right_indent = Inches(0.2)
            add_inline_runs(paragraph, stripped[2:].strip())
            for run in paragraph.runs:
                run.italic = True
                run.font.size = Pt(9)
            continue

        if re.match(r"^[-*]\s+", stripped):
            flush_paragraph()
            paragraph = document.add_paragraph(style="List Bullet")
            paragraph.paragraph_format.space_after = Pt(1)
            add_inline_runs(paragraph, re.sub(r"^[-*]\s+", "", stripped))
            continue

        if re.match(r"^\d+\.\s+", stripped):
            flush_paragraph()
            paragraph = document.add_paragraph(style="List Number")
            paragraph.paragraph_format.space_after = Pt(1)
            add_inline_runs(paragraph, re.sub(r"^\d+\.\s+", "", stripped))
            continue

        if stripped.startswith("---"):
            flush_paragraph()
            continue

        paragraph_buffer.append(stripped)

    flush_paragraph()
    if in_table:
        flush_table()

    output.parent.mkdir(parents=True, exist_ok=True)
    document.save(output)
    return output


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", type=Path, default=DEFAULT_SOURCE)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args()

    if not args.source.exists():
        print(f"ERROR: source not found: {args.source}")
        return 1
    output = build(args.source, args.output)
    print(f"Wrote: {output}")
    print("Open it in Word, then copy the content into the official IEEE template")
    print("if your faculty requires the exact template formatting.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
