"""Parse the CCA-F Course Content Guide (.docx) into site pages.

The Word document is the only source of truth. Its structure is carried by
bookmarks rather than guessed from text:

    OVERVIEW            Course & Exam Overview          -> one page
    P0 .. P6            parts (Introduction, Domain N)  -> nav groups
    M_<code>            modules (M_0, M_1A .. M_PX)     -> one page each
    L_<code>_<nn>       lectures (Heading 3)            -> sections of a module page
    SYLLABUS, S_D1..5   exam syllabus and its domains   -> one page
    INDEX               A-Z lecture index table         -> one page

Only the standard library is used, so the build has no dependencies.
"""

from __future__ import annotations

import re
import zipfile
import xml.etree.ElementTree as ET
from pathlib import Path

W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"

DOC = "CCA-F_Course_Content_Guide.docx"

# Quiz and practice-exam lines are shaded paragraphs with a label prefix.
ASSESSMENT_FILL = "FBEFEA"
ASSESSMENT = re.compile(r"^(QUIZ|PRACTICE EXAM):\s*(.+)$")
PART_TITLE = re.compile(r"^\d+\.\s+(.+)$")
# "1A — Agentic Systems Fundamentals" or "2.1  Getting Started".
MODULE_TITLE = re.compile(r"^(?:\d+\.\d+\s+|[0-9A-Z]+\s+—\s+)(.+)$")
LECTURE_REF = re.compile(r"^([0-9A-Z]+\.\d+)\s+(.+)$")
NO_DESCRIPTION = "No description provided in the course outline."

# Bookmark M_0 is the module the "Course at a Glance" table calls "Intro".
MODULE_SERIAL = {"0": "Intro"}

# Sentences that only make sense inside Word (TOC field, bookmarks, page numbers).
WORD_ONLY = re.compile(
    r"\b(Table of Contents|bookmark|Navigation Pane|page numbers?|Update Field)\b", re.I
)
WORD_ONLY_COLUMNS = {"Page"}

REFERENCE = "Reference"


def slugify(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")


def tidy(s: str) -> str:
    """Collapse the padded separators Word uses ("7 lectures  •  42m")."""
    return re.sub(r"[  ]{2,}", " ", s).strip()


def drop_word_only(text: str) -> str:
    sentences = re.split(r"(?<=\.)\s+", text)
    return " ".join(s for s in sentences if not WORD_ONLY.search(s)).strip()


# ---------------------------------------------------------------- docx reading


def _styles(z: zipfile.ZipFile) -> dict[str, str]:
    root = ET.fromstring(z.read("word/styles.xml"))
    out = {}
    for s in root.iter(W + "style"):
        name = s.find(W + "name")
        sid = s.get(W + "styleId")
        out[sid] = (name.get(W + "val") if name is not None else sid).lower()
    return out


def _run_text(r: ET.Element) -> str:
    out = []
    for n in r:
        if n.tag == W + "t":
            out.append(n.text or "")
        elif n.tag == W + "tab":
            out.append("\t")
        elif n.tag in (W + "br", W + "cr"):
            out.append("\n")
    return "".join(out)


def _flag(r: ET.Element, name: str) -> bool:
    rpr = r.find(W + "rPr")
    el = rpr.find(W + name) if rpr is not None else None
    return el is not None and el.get(W + "val") not in ("0", "false")


def _para(p: ET.Element, styles: dict[str, str]) -> dict:
    ppr = p.find(W + "pPr")
    style = fill = ""
    listed = False
    if ppr is not None:
        ps = ppr.find(W + "pStyle")
        if ps is not None:
            style = styles.get(ps.get(W + "val"), ps.get(W + "val").lower())
        shd = ppr.find(W + "shd")
        if shd is not None:
            fill = (shd.get(W + "fill") or "").upper()
        listed = ppr.find(W + "numPr") is not None
    # Runs inside hyperlinks are w:r too; tab stops in pPr are not runs.
    runs = [r for r in p.iter(W + "r") if _run_text(r).strip()]
    return {
        "text": "".join(_run_text(r) for r in p.iter(W + "r")),
        "style": style,
        "fill": fill,
        "listed": listed,
        "bold": bool(runs) and all(_flag(r, "b") for r in runs),
        "italic": bool(runs) and all(_flag(r, "i") for r in runs),
        "bookmarks": [b.get(W + "name") for b in p.iter(W + "bookmarkStart")],
    }


def _table(tbl: ET.Element) -> tuple[list[list[str]], list[list[str | None]]]:
    rows: list[list[str]] = []
    links: list[list[str | None]] = []
    for tr in tbl.findall(W + "tr"):
        cells, anchors = [], []
        for tc in tr.findall(W + "tc"):
            text = " ".join(
                "".join(_run_text(r) for r in p.iter(W + "r")) for p in tc.findall(W + "p")
            )
            cells.append(tidy(text))
            link = tc.find(".//" + W + "hyperlink")
            anchors.append(link.get(W + "anchor") if link is not None else None)
        rows.append(cells)
        links.append(anchors)
    # Word page-number columns mean nothing on the web.
    drop = {i for i, h in enumerate(rows[0]) if h in WORD_ONLY_COLUMNS} if rows else set()
    rows = [[c for i, c in enumerate(r) if i not in drop] for r in rows]
    links = [[a for i, a in enumerate(r) if i not in drop] for r in links]
    return rows, links


# ---------------------------------------------------------------- structure


def lecture_id(bookmark: str) -> str:
    """L_1A_01 -> l-1a-01, stable so lectures can be deep-linked."""
    return "l-" + slugify(bookmark[2:])


def parse(path: Path) -> dict:
    """Return {"cover": [...], "pages": [...], "anchors": {bookmark: [slug, id]}}."""
    with zipfile.ZipFile(path) as z:
        styles = _styles(z)
        body = ET.fromstring(z.read("word/document.xml")).find(W + "body")

    cover: list[str] = []
    pages: list[dict] = []
    anchors: dict[str, list[str | None]] = {}
    part: dict | None = None      # current nav group
    page: dict | None = None      # current page receiving blocks
    meta_for: dict | None = None  # part or page whose stats line comes next
    first_in_part: list[str] = []  # part bookmarks waiting for their first page

    def new_page(serial: str, title: str, group: str, section: str, bookmark: str,
                 slug: str = "") -> dict:
        p = {
            "serial": serial,
            "title": title,
            "group": group,
            "slug": slug or slugify(serial),
            "meta": "",
            "part_meta": part["meta"] if part else "",
            "source": {"doc": DOC, "section": section, "bookmark": bookmark},
            "blocks": [],
        }
        pages.append(p)
        anchors[bookmark] = [p["slug"], None]
        while first_in_part:
            anchors[first_in_part.pop()] = [p["slug"], None]
        return p

    for el in body:
        if el.tag == W + "tbl":
            if page is not None:
                rows, links = _table(el)
                block = {"kind": "table", "rows": rows}
                if any(a for r in links for a in r):
                    block["links"] = links
                page["blocks"].append(block)
            continue
        if el.tag != W + "p":
            continue

        para = _para(el, styles)
        raw = para["text"].strip()
        if not raw:
            continue
        marks = para["bookmarks"]
        mark = marks[0] if marks else ""
        style = para["style"]

        if style == "heading 1":
            heading = tidy(raw)
            m = PART_TITLE.match(heading)
            title = m.group(1) if m else heading
            meta_for = None
            if mark == "OVERVIEW":
                part = None
                page = new_page("Overview", title, title, heading, mark)
            elif mark == "SYLLABUS":
                part = None
                page = new_page("Syllabus", title, REFERENCE, heading, mark)
            elif mark == "INDEX":
                part = None
                page = new_page("Index", title, REFERENCE, heading, mark, "lecture-index")
            elif mark.startswith("P"):
                part = {"title": title, "heading": heading, "meta": ""}
                page = None
                meta_for = part
                first_in_part.append(mark)
            else:
                raise ValueError(f"Heading 1 without a known bookmark: {heading!r}")
            continue

        if style == "heading 2":
            heading = tidy(raw)
            if mark.startswith("M_"):
                code = mark[2:]
                m = MODULE_TITLE.match(heading)
                page = new_page(
                    MODULE_SERIAL.get(code, code),
                    m.group(1) if m else heading,
                    part["title"],
                    part["heading"],
                    mark,
                )
                meta_for = page
            elif page is not None:
                hid = "s-" + slugify(mark[2:]) if mark.startswith("S_") else "h-" + slugify(heading)
                page["blocks"].append({"kind": "heading", "lines": [heading], "id": hid})
                if mark:
                    anchors[mark] = [page["slug"], hid]
            continue

        if style == "heading 3" and mark.startswith("L_"):
            left, _, duration = raw.partition("\t")
            m = LECTURE_REF.match(tidy(left))
            if not m:
                raise ValueError(f"Lecture heading without a ref: {raw!r}")
            ref, title = m.group(1), m.group(2)
            lid = lecture_id(mark)
            page["blocks"].append({
                "kind": "lecture",
                "lines": [f"{ref} {title} ({duration.strip()})"],
                "ref": ref,
                "title": title,
                "duration": duration.strip(),
                "id": lid,
            })
            anchors[mark] = [page["slug"], lid]
            meta_for = None
            continue

        text = tidy(raw)

        if page is None and part is None:
            # Cover page, before the first section.
            text = drop_word_only(text)
            if text:
                cover.append(text)
            continue

        if meta_for is not None:
            # "Exam weight: 27% • 4 modules ..." or "7 lectures • 42m 42s ...".
            meta_for["meta"] = text
            meta_for = None
            continue

        if page is None:
            continue

        blocks = page["blocks"]
        m = ASSESSMENT.match(text)
        if para["fill"] == ASSESSMENT_FILL and m:
            kind = "Quiz" if m.group(1) == "QUIZ" else "Practice exam"
            blocks.append({
                "kind": "assessment",
                "lines": [f"{kind}: {m.group(2)}"],
                "label": kind,
                "title": m.group(2),
                "id": "q-" + slugify(m.group(2)),
            })
        elif text == NO_DESCRIPTION:
            # Italic in Word like a note, but it stands in for a lecture description.
            blocks.append({"kind": "prose", "lines": [text], "empty": True})
        elif para["listed"]:
            if blocks and blocks[-1]["kind"] == "list":
                blocks[-1]["lines"].append(text)
            else:
                blocks.append({"kind": "list", "lines": [text]})
        elif para["bold"]:
            blocks.append({"kind": "heading", "lines": [text], "id": "h-" + slugify(text)})
        elif para["italic"]:
            blocks.append({"kind": "note", "lines": [text]})
        else:
            text = drop_word_only(text)
            if text:
                blocks.append({"kind": "prose", "lines": [text]})

    bookmarked = sum(1 for b in body.iter(W + "bookmarkStart") if (b.get(W + "name") or "").startswith("L_"))
    parsed = sum(1 for p in pages for b in p["blocks"] if b["kind"] == "lecture")
    if parsed != bookmarked:
        raise ValueError(f"parsed {parsed} lectures but the document bookmarks {bookmarked}")

    return {"cover": cover, "pages": pages, "anchors": anchors}
