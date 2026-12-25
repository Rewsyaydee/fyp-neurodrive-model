"""Build the NeuroDrive FYP2 10-slide presentation (Canva-importable PPTX).

Every number on the slides is derived from the verified study artefacts:
- reports/study_readiness_sessions.csv  (session counts, valid-epoch rates)
- reports/study_readiness_report.md     (descriptive STAI-6 table, N=4)

Run from the repository root:
    .venv\\Scripts\\python.exe tools\\build_fyp_presentation.py
"""

from __future__ import annotations

import csv
import re
from pathlib import Path
from typing import Dict, Iterable, List, Sequence, Tuple

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
from PIL import Image  # noqa: E402
from pptx import Presentation  # noqa: E402
from pptx.dml.color import RGBColor  # noqa: E402
from pptx.enum.shapes import MSO_SHAPE  # noqa: E402
from pptx.enum.text import MSO_ANCHOR, MSO_AUTO_SIZE, PP_ALIGN  # noqa: E402
from pptx.oxml.ns import qn  # noqa: E402
from pptx.util import Inches, Pt  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
ASSET_DIR = ROOT / "artifacts" / "fyp_presentation"
SHOT_DIR = ASSET_DIR / "screenshots"
CHART_DIR = ASSET_DIR / "charts"
OUT_PATH = ROOT / "NeuroDrive_FYP2_10Slide_Canva.pptx"

# ---------------------------------------------------------------------------
# Theme
# ---------------------------------------------------------------------------
BG = RGBColor(0x0B, 0x12, 0x20)
PANEL = RGBColor(0x13, 0x1C, 0x2E)
PANEL_2 = RGBColor(0x1B, 0x27, 0x40)
TEXT = RGBColor(0xF8, 0xFA, 0xFC)
SOFT = RGBColor(0xCB, 0xD5, 0xE1)
MUTED = RGBColor(0x9F, 0xB3, 0xC8)
TEAL = RGBColor(0x2D, 0xD4, 0xBF)
ROSE = RGBColor(0xFB, 0x71, 0x85)
AMBER = RGBColor(0xFB, 0xBF, 0x24)
BLUE = RGBColor(0x60, 0xA5, 0xFA)
INK = RGBColor(0x08, 0x0F, 0x1C)
EDGE = RGBColor(0x47, 0x55, 0x69)

BG_HEX = "#0B1220"
PANEL_HEX = "#131C2E"
TEXT_HEX = "#F8FAFC"
SOFT_HEX = "#CBD5E1"
MUTED_HEX = "#9FB3C8"
TEAL_HEX = "#2DD4BF"
ROSE_HEX = "#FB7185"
AMBER_HEX = "#FBBF24"
BLUE_HEX = "#60A5FA"

FONT = "Arial"
SLIDE_W = 13.333
SLIDE_H = 7.5
SLIDE_COUNT = 10


# ---------------------------------------------------------------------------
# Data (derived from reports, no invented values)
# ---------------------------------------------------------------------------
def load_study_data() -> Dict[str, object]:
    csv_path = ROOT / "reports" / "study_readiness_sessions.csv"
    md_path = ROOT / "reports" / "study_readiness_report.md"

    with csv_path.open(encoding="utf-8-sig", newline="") as handle:
        rows = list(csv.DictReader(handle))

    raw_sessions = len(rows)
    complete_sessions = [
        row for row in rows if row.get("questionnaire_schedule_complete", "").strip() == "True"
    ]
    complete_names = [row["session_id"] for row in complete_sessions]

    # Offline valid-epoch percentages from the regenerated summary column.
    pattern = re.compile(r"(STRESS|CALM)\s+(\d+)/(\d+)\s+\(([\d.]+)%\)")
    valid_epochs: Dict[str, Dict[str, Tuple[int, int, float]]] = {}
    eligible = 0
    for row in rows:
        parsed = {m.group(1): (int(m.group(2)), int(m.group(3)), float(m.group(4)))
                  for m in pattern.finditer(row.get("offline_summary", ""))}
        if "STRESS" in parsed and "CALM" in parsed:
            valid_epochs[row["session_id"]] = parsed
            stress = parsed["STRESS"]
            calm = parsed["CALM"]
            if stress[2] >= 70.0 and calm[2] >= 70.0 and stress[0] >= 300 and calm[0] >= 300:
                eligible += 1

    # Descriptive STAI-6 table from the readiness report (N = 4 complete sessions).
    stai: Dict[str, Dict[str, int]] = {}
    in_table = False
    for line in md_path.read_text(encoding="utf-8").splitlines():
        if line.startswith("| Session | Baseline STAI |"):
            in_table = True
            continue
        if in_table:
            if not line.startswith("|"):
                break
            parts = [cell.strip() for cell in line.strip().strip("|").split("|")]
            if not parts or parts[0] in {"Session", ""} or set(parts[0]) <= {"-", ":"}:
                continue
            if parts[0] in complete_names:
                stai[parts[0]] = {
                    "baseline": int(parts[1]),
                    "stress": int(parts[2]),
                    "calm": int(parts[3]),
                }

    if len(stai) != len(complete_names):
        raise RuntimeError("Could not parse the descriptive STAI-6 table from the readiness report.")

    stai_means = {
        "baseline": float(np.mean([v["baseline"] for v in stai.values()])),
        "stress": float(np.mean([v["stress"] for v in stai.values()])),
        "calm": float(np.mean([v["calm"] for v in stai.values()])),
    }
    stress_gt_calm = sum(1 for v in stai.values() if v["stress"] > v["calm"])

    return {
        "raw_sessions": raw_sessions,
        "complete_sessions": complete_sessions,
        "complete_names": complete_names,
        "valid_epochs": valid_epochs,
        "eligible": eligible,
        "stai": stai,
        "stai_means": stai_means,
        "stress_gt_calm": stress_gt_calm,
        "n_complete": len(complete_sessions),
    }


# ---------------------------------------------------------------------------
# Charts (matplotlib images sized exactly as placed, so 24 pt = 24 pt)
# ---------------------------------------------------------------------------
def _fmt_score(value: float) -> str:
    return f"{value:.2f}".rstrip("0").rstrip(".")


def _apply_chart_style() -> None:
    plt.rcParams.update(
        {
            "font.family": "Arial",
            "font.size": 24,
            "text.color": TEXT_HEX,
            "axes.labelcolor": TEXT_HEX,
            "xtick.color": TEXT_HEX,
            "ytick.color": TEXT_HEX,
            "axes.edgecolor": "#475569",
        }
    )


def make_funnel_chart(data: Dict[str, object], path: Path) -> None:
    _apply_chart_style()
    fig = plt.figure(figsize=(7.1, 3.72), dpi=220, facecolor=BG_HEX)
    ax = fig.add_axes([0.425, 0.155, 0.53, 0.80])
    ax.set_facecolor(BG_HEX)

    labels = ["Sessions recorded", "All 5 timed gates", "Eligible for model"]
    values = [int(data["raw_sessions"]), int(data["n_complete"]), int(data["eligible"])]
    colors = [TEAL_HEX, AMBER_HEX, ROSE_HEX]
    y = np.arange(3)

    ax.barh(y, values, height=0.5, color=colors, zorder=3)
    ax.set_xlim(0, 26)
    ax.set_ylim(2.62, -0.62)
    ax.set_yticks(y)
    ax.set_yticklabels(labels, fontsize=24)
    ax.set_xticks([0, 10, 20])
    ax.tick_params(axis="x", labelsize=24, length=0, pad=8)
    ax.tick_params(axis="y", length=0, pad=12)
    ax.xaxis.grid(True, color="#1E293B", linewidth=1.2, zorder=0)
    ax.set_axisbelow(True)
    for spine in ("top", "right", "left"):
        ax.spines[spine].set_visible(False)
    ax.spines["bottom"].set_color("#475569")

    for idx, value in enumerate(values):
        x_pos = value + 0.45 if value > 0 else 0.45
        ax.text(
            x_pos,
            idx,
            str(value),
            va="center",
            ha="left",
            fontsize=30,
            fontweight="bold",
            color=TEXT_HEX,
            zorder=5,
        )
    fig.savefig(path, dpi=220, facecolor=BG_HEX)
    plt.close(fig)


def make_stai_chart(data: Dict[str, object], path: Path) -> None:
    _apply_chart_style()
    means = data["stai_means"]
    fig = plt.figure(figsize=(7.0, 3.85), dpi=220, facecolor=BG_HEX)
    ax = fig.add_axes([0.175, 0.205, 0.79, 0.71])
    ax.set_facecolor(BG_HEX)

    categories = ["Baseline", "Calm", "Stress"]
    values = [means["baseline"], means["calm"], means["stress"]]
    colors = [BLUE_HEX, TEAL_HEX, ROSE_HEX]
    x = np.arange(3)

    ax.bar(x, values, width=0.56, color=colors, zorder=3)
    ax.set_ylim(0, 25)
    ax.set_yticks([0, 6, 12, 18, 24])
    ax.set_xticks(x)
    ax.set_xticklabels(categories, fontsize=24)
    ax.tick_params(axis="both", labelsize=24, length=0, pad=7)
    ax.set_ylabel("STAI-6 score", fontsize=24, labelpad=10)
    ax.yaxis.grid(True, color="#1E293B", linewidth=1.2, zorder=0)
    ax.set_axisbelow(True)
    for spine in ("top", "right"):
        ax.spines[spine].set_visible(False)
    for spine in ("left", "bottom"):
        ax.spines[spine].set_color("#475569")

    labels = [_fmt_score(v) for v in values]
    for xi, value, label in zip(x, values, labels):
        ax.text(xi, value + 0.55, label, ha="center", va="bottom",
                fontsize=24, fontweight="bold", color=TEXT_HEX, zorder=5)

    fig.savefig(path, dpi=220, facecolor=BG_HEX)
    plt.close(fig)


def make_valid_epochs_chart(data: Dict[str, object], path: Path) -> None:
    _apply_chart_style()
    valid = data["valid_epochs"]
    order = [name for name in ("Mansur", "syahmiwajdi_2", "jemansyahmadi", "aiman") if name in valid]
    if len(order) != 4:
        order = list(valid.keys())[:4]

    fig = plt.figure(figsize=(8.0, 3.9), dpi=220, facecolor=BG_HEX)
    ax = fig.add_axes([0.335, 0.15, 0.61, 0.70])
    ax.set_facecolor(BG_HEX)

    y = np.arange(len(order))
    stress = [valid[name]["STRESS"][2] for name in order]
    calm = [valid[name]["CALM"][2] for name in order]
    height = 0.30

    ax.barh(y - 0.17, stress, height=height, color=ROSE_HEX, zorder=3)
    ax.barh(y + 0.17, calm, height=height, color=TEAL_HEX, zorder=3)

    ax.set_xlim(0, 100)
    ax.set_xticks([0, 25, 50, 75, 100])
    ax.set_ylim(3.55, -0.95)
    ax.set_yticks(y)
    ax.set_yticklabels(order, fontsize=24)
    ax.tick_params(axis="both", labelsize=24, length=0, pad=8)
    ax.xaxis.grid(True, color="#1E293B", linewidth=1.2, zorder=0)
    ax.set_axisbelow(True)
    for spine in ("top", "right", "left"):
        ax.spines[spine].set_visible(False)
    ax.spines["bottom"].set_color("#475569")

    ax.axvline(70, color=TEXT_HEX, linewidth=2.4, linestyle=(0, (4, 3)), zorder=4)
    ax.text(69, -0.60, "70% threshold", ha="right", va="center",
            fontsize=24, fontweight="bold", color=TEXT_HEX, zorder=6)

    for idx, (s_val, c_val) in enumerate(zip(stress, calm)):
        if s_val == 0 and c_val == 0:
            ax.text(1.5, idx, "0% valid in both", ha="left", va="center",
                    fontsize=24, color=MUTED_HEX, zorder=5)

    from matplotlib.patches import Patch

    legend = fig.legend(
        handles=[Patch(facecolor=ROSE_HEX, label="Stress"), Patch(facecolor=TEAL_HEX, label="Calm")],
        loc="upper left",
        bbox_to_anchor=(0.335, 1.0),
        ncol=2,
        frameon=False,
        fontsize=24,
        labelcolor=TEXT_HEX,
        handlelength=1.0,
        handleheight=1.0,
        columnspacing=1.2,
        borderaxespad=0.0,
    )
    for text in legend.get_texts():
        text.set_color(TEXT_HEX)

    fig.savefig(path, dpi=220, facecolor=BG_HEX)
    plt.close(fig)


def make_title_wave(path: Path) -> None:
    """Decorative EEG-style waveform for the title slide (not data)."""
    rng = np.random.default_rng(7)
    fig = plt.figure(figsize=(13.333, 1.15), dpi=200)
    fig.patch.set_alpha(0.0)
    ax = fig.add_axes([0, 0, 1, 1])
    ax.set_facecolor("none")
    ax.axis("off")

    x = np.linspace(0, 13.333, 1600)
    base = (
        0.20 * np.sin(2 * np.pi * 1.15 * x + 0.3)
        + 0.11 * np.sin(2 * np.pi * 2.9 * x + 1.4)
        + 0.07 * np.sin(2 * np.pi * 6.2 * x + 0.9)
    )
    envelope = 0.35 + 0.65 * (0.5 + 0.5 * np.sin(2 * np.pi * 0.22 * x - 0.8)) ** 2
    noise = rng.normal(0, 0.035, size=x.size)
    y = (base + noise) * envelope
    ax.plot(x, y, color=TEAL_HEX, linewidth=2.2, alpha=0.55)
    ax.plot(x, -y * 0.72 + 0.08, color=ROSE_HEX, linewidth=1.6, alpha=0.35)
    ax.set_xlim(0, 13.333)
    ax.set_ylim(-0.75, 0.75)
    fig.savefig(path, transparent=True, dpi=200)
    plt.close(fig)


# ---------------------------------------------------------------------------
# python-pptx helpers
# ---------------------------------------------------------------------------
def set_bg(slide) -> None:
    fill = slide.background.fill
    fill.solid()
    fill.fore_color.rgb = BG


def no_shadow(shape) -> None:
    try:
        shape.shadow.inherit = False
    except Exception:
        pass


def add_text(
    slide,
    x: float,
    y: float,
    w: float,
    h: float,
    content,
    *,
    size: int = 24,
    bold: bool = False,
    color: RGBColor = TEXT,
    align=PP_ALIGN.LEFT,
    anchor=MSO_ANCHOR.TOP,
    line_spacing: float = 1.0,
    space_after: float = 0,
    font: str = FONT,
    margins: Tuple[float, float, float, float] = (0, 0, 0, 0),
):
    box = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tf = box.text_frame
    tf.word_wrap = True
    tf.auto_size = MSO_AUTO_SIZE.NONE
    tf.margin_left = Inches(margins[0])
    tf.margin_right = Inches(margins[1])
    tf.margin_top = Inches(margins[2])
    tf.margin_bottom = Inches(margins[3])
    tf.vertical_anchor = anchor

    runs: Sequence = content if isinstance(content, (list, tuple)) else [(content, {})]
    lines: List[List[Tuple[str, Dict]]] = [[]]
    for text, opts in runs:
        parts = text.split("\n")
        for idx, part in enumerate(parts):
            if idx > 0:
                lines.append([])
            lines[-1].append((part, opts))

    for line_idx, line_runs in enumerate(lines):
        p = tf.paragraphs[0] if line_idx == 0 else tf.add_paragraph()
        p.alignment = align
        p.line_spacing = line_spacing
        p.space_after = Pt(space_after)
        for text, opts in line_runs:
            r = p.add_run()
            r.text = text
            r.font.name = font
            r.font.size = Pt(opts.get("size", size))
            r.font.bold = opts.get("bold", bold)
            r.font.color.rgb = opts.get("color", color)
    return box


def add_paragraphs(
    slide,
    x: float,
    y: float,
    w: float,
    h: float,
    paragraphs: Iterable[Dict],
    *,
    anchor=MSO_ANCHOR.TOP,
):
    box = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tf = box.text_frame
    tf.word_wrap = True
    tf.auto_size = MSO_AUTO_SIZE.NONE
    tf.margin_left = Inches(0)
    tf.margin_right = Inches(0)
    tf.margin_top = Inches(0)
    tf.margin_bottom = Inches(0)
    tf.vertical_anchor = anchor

    for idx, spec in enumerate(paragraphs):
        p = tf.paragraphs[0] if idx == 0 else tf.add_paragraph()
        p.alignment = spec.get("align", PP_ALIGN.LEFT)
        p.line_spacing = spec.get("line_spacing", 1.0)
        p.space_before = Pt(spec.get("space_before", 0))
        p.space_after = Pt(spec.get("space_after", 0))
        for run_spec in spec["runs"]:
            if isinstance(run_spec, str):
                text, opts = run_spec, {}
            else:
                text, opts = run_spec
            r = p.add_run()
            r.text = text
            r.font.name = FONT
            r.font.size = Pt(opts.get("size", spec.get("size", 24)))
            r.font.bold = opts.get("bold", spec.get("bold", False))
            r.font.color.rgb = opts.get("color", spec.get("color", TEXT))
    return box


def add_rect(
    slide,
    x: float,
    y: float,
    w: float,
    h: float,
    fill: RGBColor,
    *,
    line: RGBColor | None = None,
    line_width: float = 1.25,
    shape=MSO_SHAPE.ROUNDED_RECTANGLE,
    radius: float = 0.06,
):
    shp = slide.shapes.add_shape(shape, Inches(x), Inches(y), Inches(w), Inches(h))
    shp.fill.solid()
    shp.fill.fore_color.rgb = fill
    if line is None:
        shp.line.fill.background()
    else:
        shp.line.color.rgb = line
        shp.line.width = Pt(line_width)
    if shape == MSO_SHAPE.ROUNDED_RECTANGLE:
        try:
            shp.adjustments[0] = radius
        except Exception:
            pass
    no_shadow(shp)
    return shp


def add_badge(slide, x: float, y: float, diameter: float, label: str, fill: RGBColor, size: int = 24):
    circle = slide.shapes.add_shape(MSO_SHAPE.OVAL, Inches(x), Inches(y), Inches(diameter), Inches(diameter))
    circle.fill.solid()
    circle.fill.fore_color.rgb = fill
    circle.line.fill.background()
    no_shadow(circle)
    tf = circle.text_frame
    tf.word_wrap = False
    tf.margin_left = 0
    tf.margin_right = 0
    tf.margin_top = 0
    tf.margin_bottom = 0
    tf.vertical_anchor = MSO_ANCHOR.MIDDLE
    p = tf.paragraphs[0]
    p.alignment = PP_ALIGN.CENTER
    r = p.add_run()
    r.text = label
    r.font.name = FONT
    r.font.size = Pt(size)
    r.font.bold = True
    r.font.color.rgb = INK
    return circle


def add_title(slide, text: str, size: int = 28) -> None:
    add_rect(slide, 0.48, 0.41, 0.07, 0.50, TEAL, shape=MSO_SHAPE.RECTANGLE)
    add_text(slide, 0.68, 0.30, 12.10, 0.72, text, size=size, bold=True, color=TEXT,
             anchor=MSO_ANCHOR.MIDDLE)


def add_slide_number(slide, number: int) -> None:
    add_text(slide, 11.35, 7.02, 1.48, 0.40, f"{number} / {SLIDE_COUNT}", size=24, color=MUTED,
             align=PP_ALIGN.RIGHT, anchor=MSO_ANCHOR.MIDDLE)


def add_notes(slide, text: str) -> None:
    slide.notes_slide.notes_text_frame.text = text


def add_picture(slide, path: Path, x: float, y: float, w: float, h: float, *, border: RGBColor | None = None):
    pic = slide.shapes.add_picture(str(path), Inches(x), Inches(y), Inches(w), Inches(h))
    if border is not None:
        pic.line.color.rgb = border
        pic.line.width = Pt(1.25)
    return pic


def new_slide(prs: Presentation):
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    set_bg(slide)
    return slide


# ---------------------------------------------------------------------------
# Slides
# ---------------------------------------------------------------------------
TITLE = "NEURODRIVE: REAL-TIME DRIVING ANXIETY DETECTION USING EEG BIOSIGNALS"
OBJ_1 = "To design a consumer-EEG driving-anxiety collection protocol."
OBJ_2 = "To develop a real-time monitoring and questionnaire platform."
OBJ_3 = "To evaluate signal quality and classification feasibility."


def slide_1(prs, data, wave_path):
    slide = new_slide(prs)
    add_picture(slide, wave_path, 0.0, 6.18, SLIDE_W, 1.15)

    add_rect(slide, 0.78, 1.26, 0.95, 0.075, TEAL, shape=MSO_SHAPE.RECTANGLE)
    add_text(slide, 0.75, 1.46, 12.05, 1.35, TITLE, size=36, bold=True, color=TEXT,
             line_spacing=0.95)
    add_rect(slide, 0.78, 3.00, 2.2, 0.055, TEAL, shape=MSO_SHAPE.RECTANGLE)

    paragraphs = [
        {"runs": [("Project ID: 17068D", {"bold": True, "color": TEAL})], "space_after": 8},
        {"runs": [("Rusyaidi Bin Mohd Husni (2310491)", {"color": TEXT})]},
        {"runs": [("Muhamad Imran Husaini Bin Munshi (2314889)", {"color": TEXT})]},
        {"runs": [("Supervisor: Asst. Prof. Ts. Dr. Dini Oktarina Dwi Handayani", {"color": SOFT})]},
        {"runs": [("Programme: IIUM Computer Science (Data Science)  ·  Semester: Sem 1 26/27",
                   {"color": SOFT})]},
    ]
    add_paragraphs(slide, 0.78, 3.28, 12.2, 2.35, paragraphs)

    add_notes(slide, (
        "SLIDE 1 | TITLE | 20 s | Presenter: Rusyaidi\n\n"
        "Good morning. We are Rusyaidi and Imran, presenting NeuroDrive, Project ID 17068D, "
        "supervised by Asst. Prof. Ts. Dr. Dini Oktarina Dwi Handayani. I will cover the overview, "
        "objectives and methodology. Imran will present the results, conclusion and working prototype."
    ))
    return slide


def slide_2(prs, data):
    slide = new_slide(prs)
    add_title(slide, "Overview: Problem and Proposed Solution")

    cards = [
        ("PROBLEM", ROSE, [("Driver anxiety impairs attention and road safety.", {})]),
        ("WHO IT AFFECTS", AMBER,
         [("Drivers and researchers need affordable, objective monitoring.", {})]),
        ("PROPOSED SOLUTION", TEAL,
         [("NeuroDrive: consumer-EEG platform for real-time anxiety monitoring.", {})]),
    ]
    tops = [1.45, 3.27, 5.09]
    for (label, color, runs), top in zip(cards, tops):
        add_rect(slide, 0.55, top, 12.23, 1.60, PANEL, line=None, radius=0.07)
        add_rect(slide, 0.72, top + 0.22, 0.065, 1.16, color, shape=MSO_SHAPE.RECTANGLE)
        add_text(slide, 0.98, top + 0.18, 11.5, 0.40, label, size=24, bold=True, color=color)
        add_text(slide, 0.98, top + 0.69, 11.6, 0.55, runs, size=26, color=TEXT)

    add_slide_number(slide, 2)
    add_notes(slide, (
        "SLIDE 2 | OVERVIEW / INTRODUCTION | 40 s | Presenter: Rusyaidi\n\n"
        "Driver anxiety can reduce attention and decision-making and compromise road safety. Yet "
        "continuous anxiety assessment is usually tied to expensive clinical equipment, so it is "
        "difficult to study in realistic driving conditions. This affects drivers and researchers "
        "who need affordable, objective monitoring. NeuroDrive addresses this gap with a low-cost "
        "consumer-EEG platform. It records brain signals from a Muse headset, guides a structured "
        "driving-simulator session, collects timed self-reports, and provides review and analysis tools."
    ))
    return slide


def slide_3(prs, data):
    slide = new_slide(prs)
    add_title(slide, "Objectives")

    objectives = [
        ("1", TEAL, "To design", " a consumer-EEG driving-anxiety collection protocol."),
        ("2", BLUE, "To develop", " a real-time monitoring and questionnaire platform."),
        ("3", AMBER, "To evaluate", " signal quality and classification feasibility."),
    ]
    tops = [1.45, 3.10, 4.75]
    for (num, color, verb, rest), top in zip(objectives, tops):
        add_rect(slide, 0.55, top, 12.23, 1.40, PANEL, line=None, radius=0.08)
        add_badge(slide, 0.82, top + 0.36, 0.68, num, color, size=26)
        add_text(
            slide, 1.72, top + 0.16, 10.95, 1.08,
            [(verb, {"bold": True, "color": color}), (rest, {"color": TEXT})],
            size=26, anchor=MSO_ANCHOR.MIDDLE,
        )

    add_text(slide, 0.55, 6.42, 12.23, 0.5,
             "Each objective returns as a results slide title (Slides 6–8).",
             size=24, color=MUTED, align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE)

    add_slide_number(slide, 3)
    add_notes(slide, (
        "SLIDE 3 | OBJECTIVES | 60 s | Presenter: Rusyaidi\n\n"
        "This project has exactly three objectives. First, to design a consumer-EEG driving-anxiety "
        "collection protocol. The protocol covers eye baselines, emotion tasks, calm and stress "
        "driving in the simulator, and questionnaires at fixed times. Second, to develop a real-time "
        "monitoring and questionnaire platform. This includes the live dashboard, the in-game HUD, "
        "timed questionnaire gates, and the Review application with export and analysis tools. Third, "
        "to evaluate signal quality and classification feasibility. Using pre-registered quality "
        "rules, we assess whether the collected EEG can support a valid calm-versus-stress classifier. "
        "Each objective returns as the title of one of our three results slides."
    ))
    return slide


def slide_4(prs, data):
    slide = new_slide(prs)
    add_title(slide, "Methodology: System Development Flow")

    labels = ["Requirements", "Design", "Build", "Test"]
    colors = [TEAL, BLUE, AMBER, ROSE]
    box_w = 2.68
    gap = 0.50
    x0 = 0.55
    top = 2.80
    height = 2.0
    for i, (label, color) in enumerate(zip(labels, colors)):
        x = x0 + i * (box_w + gap)
        add_rect(slide, x, top, box_w, height, PANEL, line=color, line_width=1.5, radius=0.08)
        add_badge(slide, x + box_w / 2 - 0.26, top + 0.28, 0.52, str(i + 1), color, size=24)
        add_text(slide, x + 0.05, top + 0.98, box_w - 0.10, 0.62, label,
                 size=26, bold=True, color=TEXT, align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE)
        if i < len(labels) - 1:
            arrow_x = x + box_w + (gap - 0.44) / 2
            add_rect(slide, arrow_x, top + height / 2 - 0.22, 0.44, 0.44, TEAL,
                     shape=MSO_SHAPE.RIGHT_ARROW)

    add_slide_number(slide, 4)
    add_notes(slide, (
        "SLIDE 4 | METHODOLOGY: SYSTEM DEVELOPMENT FLOW | 60 s | Presenter: Rusyaidi\n\n"
        "The system methodology followed four phases. Requirements defined the hardware and research "
        "needs: four-channel Muse S Athena EEG at 256 hertz, City Car Driving 2.0 with a Logitech G29 "
        "wheel, and timed self-report questionnaires. Design specified the twenty-three-stage "
        "protocol, the signal-quality gates, and the questionnaire gates. Build delivered the "
        "signal-processing pipeline, live dashboard, HUD overlay, Review application, and study "
        "analysis pipeline. Test verified the platform with one hundred and twenty-seven automated "
        "tests covering protocol timing, questionnaire scoring, audio cues, signal checks, artifact "
        "rejection, exports, and the study model; all tests pass. We also ran hardware and diagnostic "
        "checks during setup."
    ))
    return slide


def slide_5(prs, data):
    slide = new_slide(prs)
    add_title(slide, "Methodology: Study and Evaluation Flow")

    labels = ["Setup", "23-Stage\nProtocol", "EEG\nEpoching", "Timed\nQuestionnaire", "Export &\nLOSO"]
    colors = [TEAL, BLUE, AMBER, ROSE, TEAL]
    box_w = 2.325
    gap = 0.15
    x0 = 0.55
    top = 2.80
    height = 2.0
    arrow_w = 0.30
    for i, (label, color) in enumerate(zip(labels, colors)):
        x = x0 + i * (box_w + gap)
        add_rect(slide, x, top, box_w, height, PANEL, line=color, line_width=1.5, radius=0.08)
        add_badge(slide, x + box_w / 2 - 0.25, top + 0.25, 0.50, str(i + 1), color, size=24)
        add_text(slide, x + 0.03, top + 0.88, box_w - 0.06, 0.98, label,
                 size=24, color=TEXT, align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE,
                 line_spacing=0.95)
        if i < len(labels) - 1:
            gap_center = x + box_w + gap / 2
            add_rect(slide, gap_center - arrow_w / 2, top + height / 2 - 0.19, arrow_w, 0.38,
                     TEAL, shape=MSO_SHAPE.RIGHT_ARROW)

    add_text(slide, 0.55, 5.42, 12.23, 0.5,
             "Platform: Muse S Athena · City Car Driving 2.0 · Logitech G29",
             size=24, color=MUTED, align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE)

    add_slide_number(slide, 5)
    add_notes(slide, (
        "SLIDE 5 | METHODOLOGY: STUDY AND EVALUATION FLOW | 60 s | Presenter: Rusyaidi\n\n"
        "The study methodology follows the participant and data flow shown here. In Setup, the "
        "participant is briefed, consented, and the headset is checked. The 23-Stage Protocol then "
        "runs eye baselines, emotion videos, and calm and stress driving scenarios in City Car "
        "Driving 2.0, with spoken buffers between stages. EEG Epoching converts raw recordings into "
        "two-second epochs with one-second steps and rejects artifacts. Timed Questionnaires prompt "
        "Form A before setup, STAI-6 and SAM at baseline, immediately after each drive, and at session "
        "end. Finally, Export and the LOSO Plan freeze eligible sessions into a participant-level "
        "dataset for leave-one-participant-out validation, requiring at least twelve participants."
    ))
    return slide


def slide_6(prs, data, funnel_path, library_shot):
    slide = new_slide(prs)
    add_title(slide, OBJ_1)

    add_picture(slide, funnel_path, 0.45, 1.36, 7.1, 3.72)
    shot_w = 4.55
    shot_h = shot_w * 900 / 1600
    add_picture(slide, library_shot, 7.95, 1.92, shot_w, shot_h, border=EDGE)
    add_text(slide, 7.95, 4.58, shot_w, 0.44, "Actual Review Library screen",
             size=24, color=MUTED, align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE)

    raw = data["raw_sessions"]
    complete = data["n_complete"]
    eligible = data["eligible"]
    lines = [
        {"runs": [(str(raw), {"bold": True, "color": TEAL}),
                  (" sessions recorded — collection workflow operational.", {"color": TEXT})]},
        {"runs": [(str(complete), {"bold": True, "color": AMBER}),
                  (" completed all 5 timed questionnaire gates — live flow works.", {"color": TEXT})]},
        {"runs": [(str(eligible), {"bold": True, "color": ROSE}),
                  (" eligible — signal quality blocks model training.", {"color": TEXT})]},
        {"runs": [("Meaning:", {"bold": True, "color": TEXT}),
                  (" protocol delivered; usable labelled data still limited.", {"color": SOFT})]},
    ]
    for spec in lines:
        spec["size"] = 24
        spec["space_after"] = 3
    add_paragraphs(slide, 0.55, 5.28, 12.23, 1.62, lines)

    add_slide_number(slide, 6)
    add_notes(slide, (
        "SLIDE 6 | RESULTS: OBJECTIVE 1 | 60 s | Presenter: Rusyaidi\n\n"
        "For Objective 1, the collection protocol was implemented and used across twenty-one recorded "
        "sessions, including pilot and test runs. The Review Library on the right shows the current "
        "audit: zero sessions are Ready. Four sessions completed all five timed questionnaire gates: "
        "pre-session, baseline, post-stress, post-calm, and post-session. Their segment labels were "
        "recovered from the actual protocol markers, not re-entered by hand. However, zero sessions "
        "reached Ready status because none passed the pre-registered data-quality rules. The meaning "
        "is clear: the protocol is delivered and the collection workflow operates, but usable labelled "
        "data is still limited by signal quality. The next slides show the questionnaire trend and "
        "the quality measurements behind this result."
    ))
    return slide


def slide_7(prs, data, stai_path, q_panel_shot):
    slide = new_slide(prs)
    add_title(slide, OBJ_2)

    add_picture(slide, stai_path, 0.50, 1.30, 7.0, 3.85)
    crop_w, crop_h = Image.open(q_panel_shot).size
    shot_w = 4.50
    shot_h = shot_w * crop_h / crop_w
    add_picture(slide, q_panel_shot, 8.25, 1.28, shot_w, shot_h, border=EDGE)

    means = data["stai_means"]
    stress_val = _fmt_score(means["stress"])
    calm_val = _fmt_score(means["calm"])
    lines = [
        {"runs": [("Delivered:", {"bold": True, "color": TEAL}),
                  (" live dashboard, HUD, Review wizard and timed gates.", {"color": TEXT})]},
        {"runs": [("Verified:", {"bold": True, "color": TEAL}),
                  (" 127 automated tests pass.", {"color": TEXT})]},
        {"runs": [("STAI-6 (N=4):", {"bold": True, "color": AMBER}),
                  (f" stress {stress_val} vs calm {calm_val}; higher in 4/4.", {"color": TEXT})]},
        {"runs": [("Meaning:", {"bold": True, "color": TEXT}),
                  (" platform works; questionnaire trend is descriptive only.", {"color": SOFT})]},
    ]
    for spec in lines:
        spec["size"] = 24
        spec["space_after"] = 3
    add_paragraphs(slide, 0.55, 5.30, 12.23, 1.62, lines)

    add_slide_number(slide, 7)
    add_notes(slide, (
        "SLIDE 7 | RESULTS: OBJECTIVE 2 | 60 s | Presenter: Imran\n\n"
        "For Objective 2, the platform was delivered with a live dashboard, HUD, Review wizard, and "
        "timed questionnaire gates. Timing metadata confirms when each form was completed live, and "
        "the Review view marks timing as verified. One hundred and twenty-seven automated tests pass, "
        "covering protocol timing, scoring, audio, signal checks, and exports. The chart shows mean "
        "STAI-6 scores for the four complete sessions: baseline fourteen point five, calm eleven point "
        "five, and stress seventeen point two five. Post-stress anxiety was higher than post-calm in "
        "all four sessions. This is descriptive only at N equals four; we make no significance claim. "
        "The meaning: the platform works, and the questionnaire trend is encouraging but preliminary."
    ))
    return slide


def slide_8(prs, data, valid_path):
    slide = new_slide(prs)
    add_title(slide, OBJ_3)

    add_picture(slide, valid_path, 0.45, 1.30, 8.0, 3.90)
    add_rect(slide, 8.72, 1.30, 4.06, 3.90, PANEL, line=ROSE, line_width=1.5, radius=0.06)
    add_paragraphs(
        slide, 8.82, 1.45, 3.86, 3.60,
        [
            {"runs": [("0 / 4", {"size": 60, "bold": True, "color": ROSE})], "align": PP_ALIGN.CENTER,
             "line_spacing": 0.95},
            {"runs": [("eligible", {"size": 32, "bold": True, "color": TEXT})], "align": PP_ALIGN.CENTER,
             "space_before": 4, "space_after": 10},
            {"runs": [("12 participants minimum", {"size": 24, "color": SOFT})],
             "align": PP_ALIGN.CENTER},
        ],
        anchor=MSO_ANCHOR.MIDDLE,
    )

    lines = [
        {"runs": [("Rule:", {"bold": True, "color": TEAL}),
                  (" ≥70% valid epochs and ≥300 s valid per condition.", {"color": TEXT})]},
        {"runs": [("Best:", {"bold": True, "color": AMBER}),
                  (" Mansur 60.2% stress / 46.7% calm; AF7/TP10 noisy in all 4.", {"color": TEXT})]},
        {"runs": [("Meaning:", {"bold": True, "color": TEXT}),
                  (" no valid classifier can be trained; no accuracy reported.", {"color": SOFT})]},
    ]
    for spec in lines:
        spec["size"] = 24
        spec["space_after"] = 3
    add_paragraphs(slide, 0.55, 5.40, 12.23, 1.50, lines)

    add_slide_number(slide, 8)
    add_notes(slide, (
        "SLIDE 8 | RESULTS: OBJECTIVE 3 | 60 s | Presenter: Imran\n\n"
        "For Objective 3, we evaluated signal quality against the pre-registered rule: at least "
        "seventy percent valid epochs and at least three hundred seconds of valid data in each "
        "condition. The chart shows valid-epoch percentages for the four complete sessions. Two "
        "sessions had zero valid epochs. The best session reached sixty point two percent in stress "
        "and forty-six point seven percent in calm. AF7 and TP10 were noisy, and all four new sessions "
        "were started using the signal-quality override. Zero of four sessions were eligible, and the "
        "minimum sample is twelve participants. The meaning: a valid primary classifier cannot be "
        "trained on this dataset, so no accuracy is reported."
    ))
    return slide


def slide_9(prs, data):
    slide = new_slide(prs)
    add_title(slide, "Conclusion")

    cards = [
        ("ACHIEVED", TEAL,
         "End-to-end EEG protocol, dashboard, HUD, and review pipeline."),
        ("CONTRIBUTION", BLUE,
         "A quality-controlled platform and transparent feasibility audit."),
        ("NEXT", AMBER,
         "Fix electrode contact; collect 12–15 eligible participants; train LOSO."),
    ]
    tops = [1.45, 3.28, 5.11]
    for (label, color, statement), top in zip(cards, tops):
        add_rect(slide, 0.55, top, 12.23, 1.65, PANEL, line=None, radius=0.07)
        add_rect(slide, 0.72, top + 0.22, 0.07, 1.21, color, shape=MSO_SHAPE.RECTANGLE)
        add_text(slide, 1.0, top + 0.18, 11.5, 0.40, label, size=24, bold=True, color=color)
        add_text(slide, 1.0, top + 0.66, 11.6, 0.62, statement, size=26, color=TEXT)

    add_slide_number(slide, 9)
    add_notes(slide, (
        "SLIDE 9 | CONCLUSION | 60 s | Presenter: Imran\n\n"
        "In conclusion, the project achieved a complete end-to-end EEG collection and monitoring "
        "platform: the protocol, dashboard, HUD, timed questionnaires, review, export, and analysis "
        "pipeline. The contribution is a quality-controlled research platform and a transparent "
        "feasibility audit that shows exactly where the data-quality barrier occurs. Next, electrode "
        "contact must be improved, and the signal gate should be enforced without overrides. Then "
        "twelve to fifteen eligible participants can be collected before training and validating the "
        "pre-registered leave-one-participant-out classifier. The original primary objective remains "
        "open, but it is now properly instrumented and honestly evaluated, and the system is ready to "
        "collect a valid dataset."
    ))
    return slide


def slide_10(prs, data, session_shot):
    slide = new_slide(prs)
    add_picture(slide, session_shot, 0.0, 0.0, SLIDE_W, SLIDE_H)
    add_rect(slide, 0.0, 6.55, SLIDE_W, 0.95, BG, shape=MSO_SHAPE.RECTANGLE)
    add_text(slide, 0.45, 6.70, 11.2, 0.62,
             "Working Prototype — NeuroDrive Review timeline and labels",
             size=26, bold=True, color=TEXT, anchor=MSO_ANCHOR.MIDDLE)
    add_text(slide, 11.80, 6.74, 1.08, 0.50, f"10 / {SLIDE_COUNT}", size=24, color=MUTED,
             align=PP_ALIGN.RIGHT, anchor=MSO_ANCHOR.MIDDLE)

    add_notes(slide, (
        "SLIDE 10 | WORKING PROTOTYPE | 90 s | Presenter: Imran\n\n"
        "This is the working prototype: the NeuroDrive Review interface for a real recorded session. "
        "The timeline on the left shows the anxiety estimate, band-power features, G29 steering and "
        "brake traces, and protocol markers, including questionnaire gates and the signal-quality "
        "override. The right panel shows the two labelled driving segments, stress and calm, recovered "
        "from the protocol markers. [Live demo: switch to the live dashboard and show the session "
        "controls, protocol view, channel-quality panel, and a questionnaire gate; then return to "
        "Review and show the readiness view.] In a live session, the dashboard waits at the "
        "signal-quality gate and at each timed questionnaire, and saves every response with a "
        "timestamp. The Review app then verifies timing and supports export. This demonstrates a "
        "complete working workflow, even though the primary classifier is blocked by current signal "
        "quality. If the live demo is unavailable, this full-screen capture is the fallback. Thank you."
    ))
    return slide


# ---------------------------------------------------------------------------
# Build + validation
# ---------------------------------------------------------------------------
def build() -> Path:
    data = load_study_data()
    SHOT_DIR.mkdir(parents=True, exist_ok=True)
    CHART_DIR.mkdir(parents=True, exist_ok=True)

    library_shot = SHOT_DIR / "review_library.png"
    session_shot = SHOT_DIR / "review_session.png"
    q_panel_shot = SHOT_DIR / "review_questionnaires_panel.png"
    for path in (library_shot, session_shot, q_panel_shot):
        if not path.exists():
            raise FileNotFoundError(f"Missing screenshot asset: {path}")

    funnel_path = CHART_DIR / "funnel_21_4_0.png"
    stai_path = CHART_DIR / "stai6_means.png"
    valid_path = CHART_DIR / "valid_epochs_vs_70.png"
    wave_path = CHART_DIR / "title_wave.png"

    make_funnel_chart(data, funnel_path)
    make_stai_chart(data, stai_path)
    make_valid_epochs_chart(data, valid_path)
    make_title_wave(wave_path)

    prs = Presentation()
    prs.slide_width = Inches(SLIDE_W)
    prs.slide_height = Inches(SLIDE_H)

    slide_1(prs, data, wave_path)
    slide_2(prs, data)
    slide_3(prs, data)
    slide_4(prs, data)
    slide_5(prs, data)
    slide_6(prs, data, funnel_path, library_shot)
    slide_7(prs, data, stai_path, q_panel_shot)
    slide_8(prs, data, valid_path)
    slide_9(prs, data)
    slide_10(prs, data, session_shot)

    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    prs.save(OUT_PATH)
    return OUT_PATH


def validate(path: Path) -> None:
    prs = Presentation(path)
    assert len(prs.slides) == SLIDE_COUNT, f"Expected {SLIDE_COUNT} slides, got {len(prs.slides)}"
    assert abs(prs.slide_width.inches - SLIDE_W) < 0.01
    assert abs(prs.slide_height.inches - SLIDE_H) < 0.01

    min_size = 24
    problems: List[str] = []
    for n, slide in enumerate(prs.slides, start=1):
        for shape in slide.shapes:
            if not shape.has_text_frame:
                continue
            for p in shape.text_frame.paragraphs:
                for run in p.runs:
                    if run.font.size is None or run.font.size.pt < min_size:
                        problems.append(f"Slide {n}: run below {min_size}pt: {run.text!r}")
            if shape.left < 0 or shape.top < 0 or shape.left + shape.width > prs.slide_width + 5000 \
                    or shape.top + shape.height > prs.slide_height + 5000:
                problems.append(f"Slide {n}: text box out of bounds: {shape.text_frame.text[:40]!r}")
        if not slide.has_notes_slide or not slide.notes_slide.notes_text_frame.text.strip():
            problems.append(f"Slide {n}: missing speaker notes")
    if problems:
        raise AssertionError("\n".join(problems))

    def safe(text: str) -> str:
        return text.encode("ascii", errors="replace").decode("ascii")

    print(f"Wrote {path}")
    print(f"Slides: {len(prs.slides)}  size: {prs.slide_width.inches:.3f} x {prs.slide_height.inches:.3f} in")
    print(f"Size: {path.stat().st_size / 1024:.0f} KB")
    for n, slide in enumerate(prs.slides, start=1):
        note = slide.notes_slide.notes_text_frame.text.splitlines()[0]
        texts = [s.text_frame.text.replace("\n", " | ") for s in slide.shapes if s.has_text_frame and s.text_frame.text.strip()]
        print(f"  Slide {n}: {safe(note)}")
        for t in texts:
            print(f"      - {safe(t)}")


if __name__ == "__main__":
    validate(build())
