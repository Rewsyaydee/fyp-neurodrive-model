#!/usr/bin/env python3
"""Build a draft using the official IEEE conference template.

This keeps the template's sections, margins, styles and two-column body, while
replacing the title, authors, abstract, keywords, and body text with the
NeuroDrive FYP2 draft. It is still a draft: figures must be inserted and tables
verified in Word.
"""

from __future__ import annotations

import re
from pathlib import Path

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Pt
import re as _re
import shutil
import zipfile

ROOT = Path(__file__).resolve().parent.parent
TEMPLATE = ROOT / "docs" / "paper" / "_template" / "IEEE_Conference_Template.docx"
PAPER = ROOT / "docs" / "paper" / "NeuroDrive_FYP2_IEEE_Paper.md"
OUTPUT = ROOT / "docs" / "paper" / "NeuroDrive_FYP2_IEEE_TemplateDraft.docx"

AUTHORS = [
    [
        "Rusyaidi Bin Mohd Husni",
        "Department of Computer Science",
        "International Islamic University Malaysia",
        "Kuala Lumpur, Malaysia",
        "rusyaidi@gmail.com",
        "Student ID: 2310491",
    ],
    [
        "Muhamad Imran Husaini Bin Munshi",
        "Department of Computer Science",
        "International Islamic University Malaysia",
        "Kuala Lumpur, Malaysia",
        "muhdimranhusaini@gmail.com",
        "Student ID: 2314889",
    ],
    [
        "Asst. Prof. Ts. Dr. Dini Oktarina Dwi Handayani",
        "Department of Computer Science",
        "International Islamic University Malaysia",
        "Kuala Lumpur, Malaysia",
        "[supervisor email]",
        "Supervisor",
    ],
]


def clear_paragraph(paragraph) -> None:
    for run in list(paragraph.runs):
        run._element.getparent().remove(run._element)


def set_blocks(paragraph, lines: list[str]) -> None:
    clear_paragraph(paragraph)
    for index, line in enumerate(lines):
        run = paragraph.add_run(line)
        if index < len(lines) - 1:
            run.add_break()


def clean_text(text: str) -> str:
    text = text.replace("**", "").replace("`", "")
    text = re.sub(r"(?<!\*)\*(?!\*)", "", text)
    # The Word .doc template uses legacy fonts/encodings that render some
    # Unicode symbols as question marks. Use ASCII equivalents in the draft.
    text = text.replace("±", "+/-").replace("µ", "u").replace("–", "-").replace("—", "-")
    return text.strip()


def strip_heading_number(text: str) -> str:
    text = re.sub(r"^[IVXLC]+\.\s*", "", text, flags=re.IGNORECASE)
    text = re.sub(r"^[A-Z]\.\s*", "", text)
    text = re.sub(r"^\d+\)\s*", "", text)
    return text.strip()


def add_before(anchor, element) -> None:
    anchor._p.addprevious(element)


def add_paragraph_before(doc, anchor, text: str, style: str):
    try:
        paragraph = doc.add_paragraph(text, style=style)
    except KeyError:
        paragraph = doc.add_paragraph(text, style="Body Text")
    add_before(anchor, paragraph._p)
    return paragraph


def add_table_before(doc, anchor, rows: list[list[str]]):
    if not rows:
        return
    width = max(len(row) for row in rows)
    table = doc.add_table(rows=len(rows), cols=width)
    try:
        table.style = "Table Grid"
    except KeyError:
        pass
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    for r, row in enumerate(rows):
        for c in range(width):
            cell = table.cell(r, c)
            cell.text = ""
            paragraph = cell.paragraphs[0]
            text = clean_text(row[c]) if c < len(row) else ""
            run = paragraph.add_run(text)
            run.font.size = Pt(8)
            if r == 0:
                run.bold = True
    add_before(anchor, table._tbl)


def parse_table(lines: list[str]) -> list[list[str]]:
    rows = []
    for line in lines:
        cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
        if all(re.fullmatch(r":?-{2,}:?", cell) for cell in cells):
            continue
        rows.append(cells)
    return rows


def main() -> int:
    doc = Document(TEMPLATE)
    paragraphs = doc.paragraphs
    # Title and a single full-width author block in the title section. The
    # template's six-slot author grid is unnecessary for three authors and
    # splits multi-line blocks across columns when the text is longer than the
    # original placeholders.
    paragraphs[0].text = "NeuroDrive: A MetaDrive-Based, Personalised EEG Anxiety Monitoring System for Drivers"
    author_paragraph = paragraphs[1]
    author_paragraph.style = doc.styles["Normal"]
    author_paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
    author_paragraph.paragraph_format.space_before = Pt(0)
    author_paragraph.paragraph_format.space_after = Pt(0)
    author_paragraph.paragraph_format.line_spacing = 1.0
    set_blocks(author_paragraph, [
        "Rusyaidi Bin Mohd Husni, Muhamad Imran Husaini Bin Munshi,",
        "and Asst. Prof. Ts. Dr. Dini Oktarina Dwi Handayani",
        "Department of Computer Science, Kulliyyah of Information and Communication Technology",
        "International Islamic University Malaysia, Kuala Lumpur, Malaysia",
        "Emails: rusyaidi@gmail.com; muhdimranhusaini@gmail.com; [supervisor email]",
        "Student IDs: 2310491 (Rusyaidi); 2314889 (Imran)",
    ])
    for run in author_paragraph.runs:
        run.font.name = "Times New Roman"
        run.font.size = Pt(10)
    clear_paragraph(paragraphs[2])
    # Remove the unused author-grid paragraphs but keep every paragraph that
    # carries a section break; those breaks define the template layout.
    for paragraph in paragraphs[4:25]:
        p_pr = paragraph._p.find(qn("w:pPr"))
        if p_pr is not None and p_pr.find(qn("w:sectPr")) is not None:
            clear_paragraph(paragraph)
            continue
        parent = paragraph._p.getparent()
        if parent is not None:
            parent.remove(paragraph._p)

    # Clear the template's conference header/footer; this is an FYP report, not
    # a submission to the 2024 Karachi conference.
    for section in doc.sections:
        for paragraph in section.header.paragraphs:
            paragraph.text = ""
        for paragraph in section.footer.paragraphs:
            paragraph.text = ""

    abstract_par = paragraphs[25]
    keywords_par = paragraphs[26]
    anchor = paragraphs[100]

    markdown = PAPER.read_text(encoding="utf-8")
    markdown = markdown.split("\n## Appendix A.")[0]
    abstract_match = re.search(r"## Abstract\s+(.*?)\s+\*\*Keywords", markdown, re.S)
    if not abstract_match:
        raise SystemExit("abstract not found")
    abstract = re.sub(r"\s+", " ", clean_text(abstract_match.group(1))).strip()
    keywords_match = re.search(r"\*\*Keywords—\*\*\s*(.*?)\n", markdown)
    keywords = clean_text(keywords_match.group(1)) if keywords_match else ""

    abstract_par.text = f"Abstract—{abstract}"
    keywords_par.text = f"Keywords—{keywords}"

    body_start = markdown.find("## I. Introduction")
    if body_start < 0:
        raise SystemExit("body start not found")
    body = markdown[body_start:]

    # Anchor is the paragraph that carries the section break after the
    # two-column body. Keep it so the template's column layout is preserved.
    body_element = doc.element.body
    children = list(body_element.iterchildren())
    start_index = None
    end_index = None
    for idx, child in enumerate(children):
        if child is keywords_par._p:
            start_index = idx
        if child is anchor._p:
            end_index = idx
            break
    if start_index is None or end_index is None:
        raise SystemExit("could not locate body range")
    for child in children[start_index + 1:end_index]:
        body_element.remove(child)

    lines = body.splitlines()
    buffer: list[str] = []
    table_buffer: list[str] = []
    in_table = False

    def flush_paragraphs() -> None:
        nonlocal buffer
        text = " ".join(part.strip() for part in buffer).strip()
        buffer = []
        if text:
            add_paragraph_before(doc, anchor, clean_text(text), "Body Text")

    def flush_table() -> None:
        nonlocal table_buffer, in_table
        if table_buffer:
            add_paragraph_before(
                doc,
                anchor,
                "[Table placeholder - insert the final results table in Word.]",
                "Body Text",
            )
        table_buffer = []
        in_table = False

    for raw in lines:
        line = raw.rstrip()
        stripped = line.strip()
        if stripped.startswith("|"):
            if not in_table:
                flush_paragraphs()
                in_table = True
            table_buffer.append(stripped)
            continue
        if in_table:
            flush_table()
        if not stripped:
            flush_paragraphs()
            continue
        if stripped.startswith("## "):
            flush_paragraphs()
            add_paragraph_before(doc, anchor, strip_heading_number(clean_text(stripped[3:])), "Heading 1")
            continue
        if stripped.startswith("### "):
            flush_paragraphs()
            add_paragraph_before(doc, anchor, strip_heading_number(clean_text(stripped[4:])), "Heading 2")
            continue
        if stripped.startswith("#### "):
            flush_paragraphs()
            add_paragraph_before(doc, anchor, strip_heading_number(clean_text(stripped[5:])), "Heading 3")
            continue
        if stripped == ">":
            continue
        if stripped.startswith("> "):
            flush_paragraphs()
            caption = clean_text(stripped[2:])
            if not caption:
                continue
            if caption.lower().startswith("drafting note"):
                continue
            caption = re.sub(r"^Fig\.\s*\d+\.\s*", "", caption, flags=re.IGNORECASE)
            add_paragraph_before(doc, anchor, caption, "figure caption")
            continue
        if re.match(r"^[-*]\s+", stripped):
            flush_paragraphs()
            text = re.sub(r"^[-*]\s+", "", stripped)
            try:
                add_paragraph_before(doc, anchor, clean_text(text), "bullet list")
            except Exception:
                add_paragraph_before(doc, anchor, clean_text(text), "Body Text")
            continue
        if re.match(r"^\d+\.\s+", stripped):
            flush_paragraphs()
            add_paragraph_before(doc, anchor, clean_text(stripped), "Body Text")
            continue
        if stripped.startswith("["):
            flush_paragraphs()
            add_paragraph_before(doc, anchor, clean_text(stripped), "references")
            continue
        buffer.append(stripped)

    flush_paragraphs()
    if in_table:
        flush_table()

    # Keep the template's two-column body. The template carries the column
    # definition in the section that ends at the final paragraph; ensure the
    # last section is two columns after the body replacement.
    last_section = doc.sections[-1]
    cols = last_section._sectPr.xpath("./w:cols")
    if not cols:
        cols = [OxmlElement("w:cols")]
        last_section._sectPr.append(cols[0])
    cols[0].set(qn("w:num"), "2")
    cols[0].set(qn("w:space"), "360")

    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    doc.save(OUTPUT)

    # Remove the template's conference-specific header/footer text while
    # preserving the package structure. python-docx exposes the header/footer
    # parts but the original template uses text boxes that are easier to clear
    # at the XML level.
    temp = OUTPUT.with_name(OUTPUT.stem + ".tmp.docx")
    with zipfile.ZipFile(OUTPUT, "r") as zin, zipfile.ZipFile(temp, "w", zipfile.ZIP_DEFLATED) as zout:
        for item in zin.infolist():
            data = zin.read(item.filename)
            if item.filename in ("word/header1.xml", "word/footer1.xml"):
                text = data.decode("utf-8", errors="ignore")
                text = _re.sub(r"<w:t[^>]*>.*?</w:t>", "<w:t></w:t>", text, flags=_re.S)
                data = text.encode("utf-8")
            zout.writestr(item, data)
    shutil.move(str(temp), str(OUTPUT))
    print(f"Wrote {OUTPUT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
