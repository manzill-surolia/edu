"""Render the CCAF workbooks to PDF.

Each sheet is a markdown-ish document pasted one line per row, so the converter
segments rows back into prose, headings, code runs and embedded tables, then
draws code runs as monospace text on a black background: code in white,
comments in blue, and (for sheets the site knows) the explanation lines from
content/annotations in the same blue above the code they explain. Those
sheets also open with their explainer: problem, how it's solved, and the flow.

It doubles as the project's test: every drawn source fragment is turned back
into plain text and compared with its cell, and the script exits 1 on any
difference. Explanations and explainers are not source text, so they are
left out of that check.

A third PDF holds the practice assessments from content/assessments: each
form's questions, then its answer key with the reason under every option.
It is built from the same data as the site's assessment pages and, not being
workbook text, is not audited.
"""

from __future__ import annotations

import html
import re
import shutil
import sys
import tempfile
from pathlib import Path

from fontTools.ttLib import TTFont as FTFont
from openpyxl import load_workbook
from PIL import Image, ImageDraw, ImageFont
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont as RLFont
from ccaf_content import attach_notes, load_workflows, slugify, workflows_for
from ccaf_parse import PARSE_STATS, Block, comment_spans, lead_lines, mine_meta, parse_sheet
from reportlab.platypus import (
    KeepTogether,
    PageBreak,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

HERE = Path(__file__).parent  # paths resolve from this file, not the working directory
BOOKS = ["CCAF Cases.xlsx", "CCAF Tasks.xlsx"]  # same list as build_site.py; keep both in sync

PAGE = A4
MARGIN = 12 * mm
AVAIL = PAGE[0] - 2 * MARGIN  # usable width for code blocks and tables

# Colours match the site's --code-* variables in site/assets/app.css.
CODE_BG = colors.HexColor("#000000")
CODE_FG = colors.HexColor("#FFFFFF")
COMMENT_FG = "#79B8FF"  # comments inside code blocks
NOTE_FG = "#79B8FF"  # explanation lines from content/annotations: the same blue, as on the site
NOTE_STATS: dict = {}  # explanation coverage, filled by attach_notes()
WORKFLOWS = load_workflows()  # explainers: problem, solution and flow per sheet

# ---------------------------------------------------------------- fonts

# Windows fonts, first existing file wins. reportlab needs TrueType files, and
# the run stops if one of these roles has no font at all. The DejaVu files are
# a fallback for a Linux check run only; the committed PDFs use the Windows fonts.
_DEJAVU = "/usr/share/fonts/truetype/dejavu/"
FONT_CANDIDATES = {
    "Mono": [r"C:\Windows\Fonts\consola.ttf", _DEJAVU + "DejaVuSansMono.ttf"],
    "Mono-Bold": [r"C:\Windows\Fonts\consolab.ttf", _DEJAVU + "DejaVuSansMono-Bold.ttf"],
    "Body": [r"C:\Windows\Fonts\segoeui.ttf", r"C:\Windows\Fonts\arial.ttf", _DEJAVU + "DejaVuSans.ttf"],
    "Body-Bold": [r"C:\Windows\Fonts\segoeuib.ttf", r"C:\Windows\Fonts\arialbd.ttf",
                  _DEJAVU + "DejaVuSans-Bold.ttf"],
    # Covers the checkmarks, warning signs and emoji that Consolas/Segoe UI lack.
    "Sym": [r"C:\Windows\Fonts\seguisym.ttf", _DEJAVU + "DejaVuSans.ttf"],
}
FONT_FILES: dict[str, str] = {}  # role -> the file actually registered

# Font role -> set of codepoints that font can draw (read from its cmap table).
COVERAGE: dict[str, set[int]] = {}


def register_fonts() -> None:
    """Register each font role with reportlab and record which characters it covers."""
    for name, paths in FONT_CANDIDATES.items():
        for p in paths:
            f = Path(p)
            if not f.exists():
                continue
            pdfmetrics.registerFont(RLFont(name, str(f)))
            FONT_FILES[name] = str(f)
            # fontTools reads the character map so _char() can pick a fallback
            # font before reportlab would silently draw an empty box.
            tt = FTFont(str(f), fontNumber=0)
            cov: set[int] = set()
            for table in tt["cmap"].tables:
                cov.update(table.cmap.keys())
            COVERAGE[name] = cov
            tt.close()
            break
        else:  # no candidate existed (for/else runs only when the loop didn't break)
            raise SystemExit(f"No font file found for {name}: tried {paths}")
    # Families let <b> inside a Paragraph switch to the bold face.
    pdfmetrics.registerFontFamily("Mono", normal="Mono", bold="Mono-Bold")
    pdfmetrics.registerFontFamily("Body", normal="Body", bold="Body-Bold")


# ---------------------------------------------------------------- markup

# Emoji presentation selector: invisible, and reportlab would draw it as a box.
VARIATION_SELECTOR = "\ufe0f"

# Counters printed at the end of a run.
STATS = {"fallback": 0, "unrenderable": set(), "cells": 0, "astral": 0}

# reportlab truncates every codepoint to 16 bits, which silently corrupts
# astral-plane emoji, so those glyphs are drawn from the font as inline images.
GLYPH_DIR = Path(tempfile.mkdtemp(prefix="ccaf-glyphs-"))
IMG_CHAR: dict[str, str] = {}
_GLYPH_CACHE: dict[tuple[str, bool], tuple[str, float]] = {}


def astral_image(ch: str, light: bool) -> str:
    """Markup for an emoji outside the 16-bit range, drawn once to a PNG.

    `light` draws it pale for use on the black code background; otherwise dark
    for body text. Each (char, shade) PNG is cached for the whole run.
    """
    key = (ch, light)
    if key not in _GLYPH_CACHE:
        box = 64
        font = ImageFont.truetype(FONT_FILES["Sym"], 48)
        img = Image.new("RGBA", (box, box), (0, 0, 0, 0))  # transparent canvas
        fill = (230, 230, 230, 255) if light else (26, 26, 26, 255)
        ImageDraw.Draw(img).text((box * 0.08, box * 0.08), ch, font=font, fill=fill)
        path = GLYPH_DIR / f"{ord(ch):X}{'L' if light else 'D'}.png"
        img.save(path)
        IMG_CHAR[path.name] = ch  # lets unmarkup() turn the image back into the character
        _GLYPH_CACHE[key] = (str(path), 7.4 if light else 8.4)  # point size matching each font
    path, size = _GLYPH_CACHE[key]
    STATS["astral"] += 1
    return f'<img src="{path}" width="{size}" height="{size}" valign="-1"/>'


def _char(ch: str, primary: str) -> str:
    """reportlab markup for one character, choosing a font that can draw it."""
    o = ord(ch)
    if o < 128:
        return html.escape(ch, quote=False)  # ASCII: only <, > and & need escaping
    if o > 0xFFFF:
        return astral_image(ch, light=primary == "Mono")
    if o in COVERAGE.get(primary, ()):
        return ch  # the main font has it
    if o in COVERAGE.get("Sym", ()):
        STATS["fallback"] += 1
        return f'<font name="Sym">{ch}</font>'  # e.g. ✓ and ⚠ from Segoe UI Symbol
    STATS["unrenderable"].add(ch)  # reported at the end; nothing can draw it
    return ch


def prose_markup(text: str, primary: str = "Body") -> str:
    """Escape a line of prose, heading or table cell for a reportlab Paragraph."""
    text = text.replace(VARIATION_SELECTOR, "")
    return "".join(_char(c, primary) for c in text)


def clean_code(line: str) -> str:
    """The code line as it is drawn: no variation selectors, tabs expanded."""
    return line.replace(VARIATION_SELECTOR, "").expandtabs(4)


def _code_text(text: str, leading: bool) -> tuple[str, bool]:
    """Escape one stretch of a code line; `leading` is True while still in the indent."""
    out: list[str] = []
    i, n = 0, len(text)
    while i < n:
        if text[i] == " ":
            j = i
            while j < n and text[j] == " ":
                j += 1
            run = j - i
            if leading:
                out.append("&nbsp;" * run)
            elif run >= 2:
                # Keep a real space so long lines still have a wrap opportunity.
                out.append("&nbsp;" * (run - 1) + " ")
            else:
                out.append(" ")
            i = j
            continue
        leading = False
        out.append(_char(text[i], "Mono"))
        i += 1
    return "".join(out), leading


def code_markup(segs: list[tuple[str, bool]]) -> str:
    """Escape a cleaned code line for reportlab, preserving indentation and
    ASCII-art alignment, with comment segments (from comment_spans) in blue."""
    out: list[str] = []
    leading = True  # carried across segments: indentation only exists before the first non-space
    for text, is_comment in segs:
        markup, leading = _code_text(text, leading)
        out.append(f'<font color="{COMMENT_FG}">{markup}</font>' if is_comment and markup else markup)
    return "".join(out) or "&nbsp;"  # a blank line still takes up one line of height


def note_markup(text: str, indent: int = 0) -> str:
    """An explanation line: blue, indented like the code it explains.
    Not source text, so it is never added to the round-trip audit."""
    body, _ = _code_text(text.replace(VARIATION_SELECTOR, ""), False)
    return "&nbsp;" * indent + f'<font color="{NOTE_FG}">{body}</font>'


def code_with_notes(lines: list[str], notes: dict | None) -> tuple[list[str], list[str]]:
    """Markup for a code block: (all lines to draw, markup of the source lines only).

    With notes, the block opens with its summary and each explanation sits
    above the line(s) it covers.
    """
    clean = [clean_code(ln) for ln in lines]
    # Comment detection runs on the whole block, so /* … */ spanning lines works.
    source = [code_markup(segs) for segs in comment_spans(clean)]
    if not notes:
        return source, source
    marker = notes["marker"]  # "#" or "//"
    before: dict[int, list[str]] = {}  # source line number -> notes drawn above it
    for it in notes["items"]:
        first = clean[it["from"] - 1]
        indent = len(first) - len(first.lstrip())  # align the note with its code
        before.setdefault(it["from"], []).append(note_markup(f"{marker} {it['text']}", indent))
    drawn = [note_markup(f"{marker} {notes['summary']}")] if notes["summary"] else []
    for n, markup in enumerate(source, 1):
        drawn += before.get(n, [])
        drawn.append(markup)
    return drawn, source


# Markup this script itself emits: font switches/colours and inline glyph images.
TAG_RE = re.compile(r"</?font[^>]*>")
IMG_RE = re.compile(r'<img src="[^"]*[\\/]([^"\\/]+)"[^>]*/>')


def unmarkup(s: str) -> str:
    """Invert the markup so rendered text can be diffed against the source."""
    s = IMG_RE.sub(lambda m: IMG_CHAR.get(m.group(1), "\ufffd"), s)  # image -> its character
    return html.unescape(TAG_RE.sub("", s).replace("&nbsp;", " "))  # drop tags, decode entities


# ---------------------------------------------------------------- styles

register_fonts()  # must run before any ParagraphStyle names these fonts

# Paragraph styles: sheet title, heading, prose, code, explainer, table cells.

S_SHEET = ParagraphStyle(
    "SheetTitle", fontName="Body-Bold", fontSize=12, leading=15,
    textColor=colors.HexColor("#1a1a1a"), spaceBefore=0, spaceAfter=5,
)
S_HEAD = ParagraphStyle(
    "Head", fontName="Body-Bold", fontSize=9.4, leading=11.6,
    textColor=colors.HexColor("#111111"), spaceBefore=7, spaceAfter=2,
)
S_PROSE = ParagraphStyle(
    "Prose", fontName="Body", fontSize=8.3, leading=10.4,
    textColor=colors.HexColor("#1a1a1a"), spaceBefore=0, spaceAfter=3.5,
)
S_CODE = ParagraphStyle(
    "Code", fontName="Mono", fontSize=7.1, leading=8.7,
    textColor=CODE_FG, spaceBefore=0, spaceAfter=0, splitLongWords=1,
)
S_FLOW = ParagraphStyle(
    "Flow", fontName="Body", fontSize=8.1, leading=10.2, leftIndent=12,
    textColor=colors.HexColor("#1f2a44"), spaceBefore=0, spaceAfter=2.5,
)
S_FLOW_LANE = ParagraphStyle("FlowLane", parent=S_FLOW, leftIndent=24, spaceAfter=1.5)
S_SECTION = ParagraphStyle(  # a bookmarked section inside a sheet (assessment scenarios, answer key)
    "Section", parent=S_SHEET, fontSize=10.6, leading=13.2, spaceBefore=8, spaceAfter=3,
)
S_SRC = ParagraphStyle(
    "Source", parent=S_PROSE, fontSize=7.2, leading=9.0, textColor=colors.HexColor("#6b6b6b"),
)
S_OPTION = ParagraphStyle("Option", parent=S_PROSE, leftIndent=14, firstLineIndent=-10, spaceAfter=2)
S_REASON = ParagraphStyle(
    "Reason", parent=S_PROSE, fontSize=7.8, leading=9.8, leftIndent=24,
    textColor=colors.HexColor("#333333"), spaceAfter=2,
)
S_TD = ParagraphStyle("TD", fontName="Body", fontSize=7.4, leading=9.0)
S_TH = ParagraphStyle("TH", fontName="Body-Bold", fontSize=7.4, leading=9.0)


def code_flowable(markups: list[str]) -> Table:
    """A code block: one Paragraph of <br/>-joined lines in a black, full-width cell.

    splitInRow lets a long block continue onto the next page instead of being
    pushed whole to a new page (or overflowing it).
    """
    body = "<br/>".join(markups)
    para = Paragraph(body, S_CODE)
    t = Table([[para]], colWidths=[AVAIL], splitByRow=1, splitInRow=1)
    t.setStyle(
        TableStyle([
            ("BACKGROUND", (0, 0), (-1, -1), CODE_BG),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("LEFTPADDING", (0, 0), (-1, -1), 5),
            ("RIGHTPADDING", (0, 0), (-1, -1), 5),
            ("TOPPADDING", (0, 0), (-1, -1), 4),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ])
    )
    return t


def table_flowable(rows: list[list[str]]) -> Table:
    """A sheet table: header row shaded, columns sized by their longest cell."""
    # Pad ragged rows and drop columns empty in every row (same as build_site.py).
    width = max(len(r) for r in rows)
    rows = [r + [""] * (width - len(r)) for r in rows]
    keep = [c for c in range(width) if any(r[c].strip() for r in rows)]
    rows = [[r[c] for c in keep] for r in rows]
    width = len(keep)

    # Weight each column by its longest cell, damped (** 0.65) so one very long
    # cell can't starve the other columns; every column gets at least 34pt.
    weights = []
    for c in range(width):
        longest = max(len(r[c]) for r in rows)
        weights.append(max(longest, 6) ** 0.65)
    total = sum(weights)
    widths = [max(AVAIL * w / total, 34) for w in weights]
    if sum(widths) > AVAIL:  # the 34pt minimums can overshoot; scale back to fit
        scale = AVAIL / sum(widths)
        widths = [w * scale for w in widths]

    # Every cell is a Paragraph so long text wraps inside its column.
    data = [
        [Paragraph(prose_markup(cell), S_TH if ri == 0 else S_TD) for cell in row]
        for ri, row in enumerate(rows)
    ]
    t = Table(data, colWidths=widths, repeatRows=1, splitByRow=1)
    t.setStyle(
        TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#E8E8E8")),
            ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#9a9a9a")),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("LEFTPADDING", (0, 0), (-1, -1), 3),
            ("RIGHTPADDING", (0, 0), (-1, -1), 3),
            ("TOPPADDING", (0, 0), (-1, -1), 2),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 2),
        ])
    )
    return t


# ---------------------------------------------------------------- document


class Doc(SimpleDocTemplate):
    """A document that adds one PDF outline (bookmark) entry per sheet."""

    def afterFlowable(self, flowable) -> None:
        # Called after each flowable is placed; sheet titles become bookmarks
        # pointing at the page where they landed.
        level = {"SheetTitle": 0, "Section": 1}.get(getattr(flowable, "style", None) and flowable.style.name)
        if isinstance(flowable, Paragraph) and level is not None:
            text = flowable.getPlainText()
            key = f"s{self.page}-{len(text)}-{abs(hash(text)) % 99999}"  # unique destination name
            self.canv.bookmarkPage(key)
            self.canv.addOutlineEntry(text, key, level=level, closed=level > 0)


def footer(canvas, doc) -> None:
    """Page number, bottom right, on every page."""
    canvas.saveState()
    canvas.setFont("Body", 7)
    canvas.setFillColor(colors.HexColor("#777777"))
    canvas.drawRightString(PAGE[0] - MARGIN, MARGIN * 0.55, str(canvas.getPageNumber()))
    canvas.restoreState()


def build(book: str, audit: list[tuple]) -> Path:
    """Write <book>.pdf next to the workbook; append every source fragment to `audit`.

    Each audit entry is (book, sheet, kind, source text, text recovered from the
    drawn markup); main() compares the last two.
    """
    src = HERE / book
    wb = load_workbook(src, data_only=True)
    story = []  # the ordered flowables reportlab lays out into pages

    for si, name in enumerate(wb.sheetnames):
        ws = wb[name]
        blocks = parse_sheet(ws)
        if not blocks:
            continue  # empty sheet
        if si:
            story.append(PageBreak())  # every sheet starts on a new page
        story.append(Paragraph(prose_markup(f"{src.stem} — {name}"), S_SHEET))

        # Sheets the site knows get their explanations and explainer too: the
        # site's Problem / How it's solved cards and its flow, one lane per line.
        meta = mine_meta(lead_lines(ws))
        slug = slugify(meta["serial"]) if meta else None
        dicts = [{"kind": b.kind, "lines": b.lines} for b in blocks]
        if slug:
            attach_notes(slug, dicts, NOTE_STATS)
            for w in workflows_for(slug, WORKFLOWS):
                story.append(Paragraph(prose_markup(f"How it works: {w['title']}"), S_HEAD))
                story.append(Paragraph(prose_markup(f"Problem: {w['problem']}"), S_FLOW))
                story.append(Paragraph(prose_markup(f"How it's solved: {w['solution']}"), S_FLOW))
                story.append(Paragraph(prose_markup("Flow:"), S_FLOW))
                for lane in w["lanes"]:
                    steps = " → ".join(f"{s['n']}. {s['text']}" for s in lane["steps"])
                    if lane["loop"]:
                        steps += f" (back to {lane['steps'][0]['n']})"
                    head = f"{lane['label']}: " if lane["label"] else ""
                    story.append(Paragraph(prose_markup(head + steps), S_FLOW_LANE))

        for b, bd in zip(blocks, dicts):
            if b.kind == "code":
                drawn, source = code_with_notes(b.lines, bd.get("notes"))
                story.append(Spacer(1, 3))
                story.append(code_flowable(drawn))
                story.append(Spacer(1, 4))
                # Audit the source lines only; explanation lines are not in the sheet.
                for ln, markup in zip(b.lines, source):
                    audit.append((book, name, "code", ln, unmarkup(markup)))
            elif b.kind == "table":
                story.append(Spacer(1, 3))
                story.append(table_flowable(b.rows))
                story.append(Spacer(1, 4))
                for row in b.rows:
                    for cell in row:
                        if cell.strip():
                            audit.append((book, name, "table", cell, unmarkup(prose_markup(cell))))
            else:
                style = S_HEAD if b.kind == "heading" else S_PROSE
                # PDF paragraph spacing is already tight, so grouped lines stay one per paragraph.
                for text in b.lines:
                    story.append(Paragraph(prose_markup(text), style))
                    audit.append((book, name, b.kind, text, unmarkup(prose_markup(text))))

    out = HERE / f"{src.stem}.pdf"
    doc = Doc(
        str(out), pagesize=PAGE,
        leftMargin=MARGIN, rightMargin=MARGIN, topMargin=MARGIN, bottomMargin=MARGIN,
        title=src.stem, author="CCAF", subject="Converted from " + book,
    )
    doc.build(story, onFirstPage=footer, onLaterPages=footer)
    return out


# ---------------------------------------------------------------- practice assessments

ASSESS_PDF = "CCAF Practice Assessments.pdf"
CODE_SPAN = re.compile(r"(`[^`]+`)")
EMPHASIS = re.compile(r"\*\*|(?<!\w)\*(?=\S)|(?<=\S)\*(?!\w)")


def md_markup(text: str) -> str:
    """Prose from a markdown listing (MCQs found inside code): `code` spans in
    the mono font, ** / * emphasis markers dropped, as build_site.inline_md does."""
    out = []
    for part in CODE_SPAN.split(text):
        if len(part) > 1 and part.startswith("`") and part.endswith("`"):
            out.append(f'<font name="Mono">{prose_markup(part[1:-1], "Mono")}</font>')
        else:
            out.append(prose_markup(EMPHASIS.sub("", part)))
    return "".join(out)


def block_flowables(b: dict, lines: list[str] | None = None) -> list:
    """A setup or Why block of an assessment question: code without its
    explanation lines (they could give the answer away), a table, or prose."""
    if b["kind"] == "code":
        drawn, _ = code_with_notes(lines if lines is not None else b["lines"], None)
        return [Spacer(1, 3), code_flowable(drawn), Spacer(1, 4)]
    if b["kind"] == "table":
        return [Spacer(1, 3), table_flowable(b["rows"]), Spacer(1, 4)]
    style = S_HEAD if b["kind"] == "heading" else S_PROSE
    return [Paragraph(prose_markup(t.replace("**", "") if b["kind"] == "heading" else t), style)
            for t in (lines if lines is not None else b["lines"])]


def build_assessments() -> tuple[Path | None, int, int]:
    """Write the practice assessments PDF: per form, its questions in exam order,
    each naming its scenario (no answers marked), then its answer key with every option's reasons and
    the Why panel. Same data as the site (build_site.collect, load_assessments);
    forms still being written are left out. Returns (path, forms, questions)."""
    import build_site  # imported here: it parses both workbooks again
    from ccaf_content import ASSESS_QUOTA, find_mcqs, load_assessments

    cells = PARSE_STATS["cells"]  # collect() parses the sheets again; keep the audit count honest
    pages = build_site.collect()
    PARSE_STATS["cells"] = cells
    forms, _, _ = load_assessments(pages, {p["slug"]: find_mcqs(p["blocks"]) for p in pages})
    forms = [f for f in forms if not f["pending"]]
    if not forms:
        return None, 0, 0

    story: list = []
    total = 0
    blueprint = " · ".join(f"D{d} {n}" for d, n in ASSESS_QUOTA.items())
    for fi, f in enumerate(forms):
        if fi:
            story.append(PageBreak())
        items = f["items"]
        story.append(Paragraph(prose_markup(f'Practice Assessment {f["n"]}'), S_SHEET))
        story.append(Paragraph(prose_markup(
            f"{len(items)} questions · 120 minutes · all {len({it['task'] for it in items})} task statements and "
            f"{len(f['scenarios'])} scenarios · domains {blueprint}. Questions that ask for "
            "several answers say how many to select. The answer key follows the last question."), S_PROSE))
        for n, it in enumerate(items, 1):
            it["k"] = n  # numbered 1..60 within the form, as on the site
        total += len(items)
        story.append(Paragraph(prose_markup("The scenarios"), S_SECTION))
        for sc in f["scenarios"].values():
            story.append(Paragraph(prose_markup(f'Scenario {sc["id"]}: {sc["title"]}. {sc["intro"]}'), S_PROSE))
        story.append(Paragraph(prose_markup("Questions"), S_SECTION))
        for it in items:
            story.extend(question_flowables(it))
        story.append(PageBreak())
        story.append(Paragraph(prose_markup(f'Answer key: Practice Assessment {f["n"]}'), S_SECTION))
        for it in items:
            story.extend(answer_flowables(it))

    out = HERE / ASSESS_PDF
    doc = Doc(
        str(out), pagesize=PAGE,
        leftMargin=MARGIN, rightMargin=MARGIN, topMargin=MARGIN, bottomMargin=MARGIN,
        title="CCAF Practice Assessments", author="CCAF", subject="Built from content/assessments",
    )
    doc.build(story, onFirstPage=footer, onLaterPages=footer)
    return out, len(forms), total


def _source_line(it: dict) -> str:
    where = f'Official sample · Exam Guide Q {it["guide"]}' if it["kind"] == "guide" else it["label"]
    return f'Scenario {it["scenario"]} · Domain {it["domain"]} · Task {it["task"]} · {where}'


def question_flowables(it: dict) -> list:
    """One question as the reader meets it: title, source, setup, stem, options."""
    m, blocks = it["m"], it["blocks"]
    text = md_markup if m["style"] == "code" else prose_markup
    title = m["title"].replace("**", "").strip()
    head = [Paragraph(prose_markup(f'Question {it["k"]}: {title}' if title else f'Question {it["k"]}'), S_HEAD),
            Paragraph(prose_markup(_source_line(it)), S_SRC)]
    body: list = []
    for ci in m["setup"] + m["context"]:
        lines = m["setup_lines"].get(ci, blocks[ci]["lines"])
        if ci in m["context_cut"]:
            lines = lines[:m["context_cut"][ci]]
        body.extend(block_flowables(blocks[ci], list(lines)))
    stem = list(m["stem"])
    if len(m["answers"]) > 1 and stem and not re.search(r"select|choose", stem[-1], re.I):
        stem[-1] += f' (Select {len(m["answers"])}.)'
    body.extend(Paragraph(text(t), S_PROSE) for t in stem)
    body.extend(Paragraph(text(f'{o["letter"]}) {o["text"]}'), S_OPTION) for o in m["options"])
    body.append(Spacer(1, 4))
    return [KeepTogether(head + body[:2]), *body[2:]] if len(body) > 2 else [KeepTogether(head + body)]


def answer_flowables(it: dict) -> list:
    """A question's entry in the answer key: answer, each option's reasons, Why."""
    m, blocks = it["m"], it["blocks"]
    text = md_markup if m["style"] == "code" else prose_markup
    out = [Paragraph(prose_markup(f'{it["k"]}. {", ".join(m["answers"])}') + "  " +
                     f'<font size="7.2" color="#6b6b6b">{prose_markup(_source_line(it))}</font>', S_HEAD)]
    for o in m["options"]:
        mark = "✓" if o["letter"] in m["answers"] else "✗"
        out.append(Paragraph(prose_markup(f"{mark} ") + text(f'{o["letter"]}) {o["text"]}'), S_OPTION))
        out.extend(Paragraph(text(r), S_REASON) for r in o["why"])
    for kind, v in m["why"]:
        if kind == "text":
            out.append(Paragraph(text(v), S_PROSE))
        else:
            out.extend(block_flowables(blocks[v]))
    out.append(Spacer(1, 3))
    return out


def main() -> int:
    """Build both PDFs, then report the round-trip audit; exit code 1 on mismatches."""
    audit: list[tuple] = []
    try:
        for book in BOOKS:
            out = build(book, audit)
            print(f"wrote {out.name}  ({out.stat().st_size:,} bytes)")
        out, n_forms, n_items = build_assessments()  # not workbook text, so not audited
        if out:
            print(f"wrote {out.name}  ({out.stat().st_size:,} bytes)")
        print(f"assessments: {n_forms} forms, {n_items} questions")
    finally:
        shutil.rmtree(GLYPH_DIR, ignore_errors=True)  # the emoji PNGs are only needed while building

    # Compare each fragment's source with what the drawn markup decodes back to.
    mismatches = []
    for book, sheet, kind, src_text, out_text in audit:
        expected = src_text.replace(VARIATION_SELECTOR, "").expandtabs(4)
        # Blank code lines are emitted as a non-breaking space to keep the gap visible.
        if not expected.strip() and not out_text.strip():
            continue
        if expected != out_text:
            mismatches.append((book, sheet, kind, expected, out_text))

    print(f"\naudited fragments: {len(audit):,}")
    print(f"populated source cells: {PARSE_STATS['cells']:,}")
    print(f"glyph fallbacks to Segoe UI Symbol: {STATS['fallback']:,}")
    print(f"astral-plane glyphs drawn as images: {STATS['astral']:,}")
    print(f"unrenderable characters: {sorted(STATS['unrenderable']) or 'none'}")
    s = NOTE_STATS
    print(f"code blocks with explanations: {s.get('annotated', 0)}/{s.get('blocks', 0)}")
    print(f"round-trip mismatches: {len(mismatches)}")
    for m in mismatches[:10]:
        print(f"  {m[0]}/{m[1]} {m[2]}\n    src={m[3]!r}\n    out={m[4]!r}")
    return 1 if mismatches else 0


if __name__ == "__main__":
    sys.exit(main())
