"""Generate the CCAF static site from the workbooks.

Pipeline: read every sheet of both workbooks -> parse it into blocks
(ccaf_parse) -> attach the hand-written explanations and explainers
(ccaf_content) -> write site/data/*.json and render one HTML page per sheet.

JSON under site/data is the source of truth; the HTML pages are rendered from
it at build time so the site also works when opened straight off disk, where
browsers refuse to fetch() local JSON.
"""

from __future__ import annotations

import hashlib
import html
import json
import re
import shutil
import statistics
import sys
from collections import Counter
from pathlib import Path

from openpyxl import load_workbook

from ccaf_content import (
    ASSESS_QUOTA, DOMAINS, STEP_MARK, attach_notes, code_label, concept_warnings, find_mcqs, journey_warnings,
    load_assessments, load_concepts, load_journeys, load_workflows, mcq_balance, mcq_warnings, note_steps, slugify, workflow_warnings, workflows_for,
)
from ccaf_parse import BOX_DRAWING, Block, comment_spans, lead_lines, mine_meta, parse_sheet

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))  # src/, for the shared URL rules
from sitekit import Site, name_slug, published  # noqa: E402
import course_merge  # noqa: E402  (the course guide, merged into the task pages)
import final_sheet  # noqa: E402  (the Final Cheat Sheet, last in the menu)

# Paths are resolved from this file, so the script works from any directory.
HERE = Path(__file__).parent
SITE = HERE / "site"
# The two source workbooks, in the order their pages are read (xlsx_to_pdf.py keeps a copy).
BOOKS = ["CCAF Cases.xlsx", "CCAF Tasks.xlsx"]
NOTE_STATS: dict = {}  # annotation coverage, filled by collect() and printed by main()
WORKFLOWS = load_workflows()  # every explainer spec in content/workflows.json
JOURNEYS, CHOICES = load_journeys()  # the site-wide workflows and their decision cards (content/journeys.json)
CONCEPTS = load_concepts()  # concepts, anti-patterns and exact names per task (content/concepts.json)
LINKED_STEPS: dict[str, set[int]] = {}  # per content page, the flow steps its code marks (filled by page_html)
STEP_STATS: dict = {"linked": 0, "steps": 0, "bad": []}  # flow steps linked to code, filled while rendering
# MCQ cards rendered, by style (and how many are multiple response), plus
# detector warnings and answer-tell counts (mcq_balance) (filled while rendering).
MCQ_STATS: dict = {"standard": 0, "code": 0, "verdict": 0, "multi": 0, "notes_dropped": 0, "reasons": 0,
                   "why_lines": 0, "dropped": 0, "setup": 0, "setup_ref": 0, "all_reasons": 0,
                   "correct_see_why": 0, "warnings": [], "balance": {}}
# The same counters for the practice assessments, kept apart so the site's own
# "mcq cards" line still counts each card once.
ASSESS_STATS: dict = {k: ([] if k == "warnings" else {} if k == "balance" else 0) for k in MCQ_STATS}


def asset_version() -> str:
    """Content hash so a rebuild never serves stale CSS/JS from browser cache."""
    h = hashlib.sha256()
    # Both hand-written assets feed one hash; changing either changes every ?v= URL.
    for name in ("app.css", "app.js"):
        h.update((SITE / "assets" / name).read_bytes())
    return h.hexdigest()[:10]  # ten hex digits is plenty to bust a cache


def load_env() -> dict[str, str]:
    """Read KEY=value pairs from an optional .env file next to this script."""
    env: dict[str, str] = {}
    f = HERE / ".env"
    if not f.exists():
        return env  # no .env (always the case in CI): the site is built keyless
    for line in f.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        # Skip blank lines, comments and anything that isn't an assignment.
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)  # split on the first "=" only; values may contain "="
        env[k.strip()] = v.strip().strip("\"'")  # tolerate quoted values
    return env


def ai_config(env: dict[str, str]) -> dict:
    """The AI panel config to bake into pages, or {} when no key is set.

    A baked key is readable by anyone who can open the page, so a site built
    with one must stay private (CI refuses to publish such a build).
    """
    key = env.get("GEMINI_API_KEY", "").strip()
    if not key:
        return {}
    return {
        "provider": "gemini",
        # GEMINI_MODEL overrides the default model the panel connects with.
        "model": env.get("GEMINI_MODEL", "").strip() or "gemini-2.5-flash",
        "key": key,
    }


def collect() -> list[dict]:
    """Every identifiable sheet as a page dict, in site order.

    Sheets whose first lines don't name a Scenario or Task are skipped here
    (they still appear in the PDFs). Each page carries its parsed blocks, with
    explanations attached to code blocks, and its concept workflows.
    """
    pages: list[dict] = []
    for book in BOOKS:
        # data_only=True returns cached formula results, i.e. what Excel shows.
        wb = load_workbook(HERE / book, data_only=True)
        for name in wb.sheetnames:
            ws = wb[name]
            meta = mine_meta(lead_lines(ws))  # serial, title, group, sort key
            if meta is None:
                continue  # unidentifiable sheet: PDF only
            if meta["group"] == "Task Statements":  # group tasks by domain, as AZ-305 and AZ-700 do
                d = meta["sort"][1]
                meta["group"] = f"Domain {d} · {DOMAINS[d]}"
            blocks = parse_sheet(ws)
            if not blocks:
                continue  # empty sheet
            slug = slugify(meta["serial"])  # "Task 1.1" -> "task-1-1"
            block_dicts = [{"kind": b.kind, "lines": b.lines, "rows": b.rows} for b in blocks]
            # Adds a "notes" key to each code block that has a matching annotation.
            attach_notes(slug, block_dicts, NOTE_STATS)
            pages.append({
                **meta,
                "slug": slug,
                "source": {"book": book, "sheet": name},
                "blocks": block_dicts,
                "workflows": workflows_for(slug, WORKFLOWS),
            })
    # Scenarios first (sort key starts with 0), then Tasks by major.minor.
    pages.sort(key=lambda p: p["sort"])
    for i, p in enumerate(pages, 1):
        p["index"] = i  # 1-based position, used by the pager and "N of M"
    return pages


# ---------------------------------------------------------------- rendering

E = lambda s: html.escape(s, quote=False)  # noqa: E731
A = lambda s: html.escape(s, quote=True)  # noqa: E731  (attribute values)

# Answer reveals, explanation labels and the page title restated as a heading
# are useful in the text but noise as navigation bookmarks.
TOC_SKIP = re.compile(
    r"^(correct\s+answer|answer|inline\s+explanations?|why\b|CCAF\b|"
    r"Claude\s+Certified|Task\s+Statement\s+\d)",
    re.I,
)
# Case studies are the top level of the index; inside one, only its numbered
# questions and steps are listed beneath it.
TOC_SECTION = re.compile(r"^((MCQ\s+)?Case\s+Study\s*#?\s*\d+|Scenario\s+[A-Z]\s*:)", re.I)
TOC_ITEM = re.compile(r"^((MCQ\s+)?Question\s*#?\s*\d|Step\s+\d+)", re.I)


def heading_id(n: int) -> str:
    """Anchor id of the n-th heading on a page (h1, h2, ...), used by the TOC links."""
    return f"h{n}"


def heading_text(line: str) -> str:
    """Drop the markdown bold markers some headings were pasted with."""
    return line.replace("**", "").strip()


def render_blocks(
    blocks: list[dict], steps: dict | None = None, mcqs: list[dict] | None = None
) -> tuple[str, list[dict]]:
    """Render a page's blocks to HTML and collect its "On this page" entries.

    Returns (html, toc) where each toc entry is {id, text, level}: level 1 for
    sections (and for headings outside any section), level 2 for the numbered
    questions/steps inside a section. `steps` ({"count", "linked": set}) tracks
    which flow steps already have an anchor in the code (see render_code).
    `mcqs` (from find_mcqs) names the runs of blocks drawn as MCQ cards instead.
    """
    steps = steps if steps is not None else {"count": 0, "linked": set(), "bad": []}
    # Each MCQ card replaces blocks range_start..range_end; k / total number them.
    cards = {}
    for k, m in enumerate(mcqs or [], 1):
        cards[m["range_start"]] = {**m, "k": k, "total": len(mcqs)}
    out: list[str] = []
    toc: list[dict] = []
    # A label repeated verbatim on one page can't tell its bookmarks apart.
    repeated = {
        t for t, n in Counter(
            heading_text(b["lines"][0]) for b in blocks if b["kind"] == "heading"
        ).items() if n > 1
    }
    in_section = False  # True once the first Case Study / Scenario X: heading is seen
    hn = 0  # running heading number, so every heading gets a unique anchor

    def heading(text: str, cls: str = "doc-h") -> str:
        """An <h2> with the next anchor id, bookmarked in the TOC when it qualifies."""
        nonlocal hn, in_section
        hn += 1
        hid = heading_id(hn)
        if TOC_SKIP.match(text) or text in repeated:
            pass  # still rendered, just not bookmarked
        elif TOC_SECTION.match(text):
            in_section = True
            toc.append({"id": hid, "text": text, "level": 1})
        elif not in_section:
            toc.append({"id": hid, "text": text, "level": 1})  # pages without sections: flat list
        elif TOC_ITEM.match(text):
            toc.append({"id": hid, "text": text, "level": 2})  # Question N / Step N inside a section
        return f'<h2 id="{hid}" class="{cls}">{E(text)}</h2>'

    i = 0
    while i < len(blocks):
        b = blocks[i]
        m = cards.get(i)
        if m:
            if m["style"] == "code":
                # The code above the MCQ stays a code block; the card follows it.
                head = mcq_code_head(blocks[m["code"]], m["cut"])
                if head:
                    out.append(render_code(head, steps))
            out.append(render_mcq(m, blocks, steps, heading))
            MCQ_STATS[m["style"]] += 1
            i = m["range_end"] + 1
            continue
        i += 1
        if b["kind"] == "heading":
            out.append(heading(heading_text(b["lines"][0])))
        else:
            out.append(render_block(b, steps))
    return "\n".join(out), toc


def render_block(b: dict, steps: dict) -> str:
    """One prose, code or table block (headings are rendered by render_blocks,
    which numbers them for the TOC)."""
    kind = b["kind"]
    if kind == "prose":
        # Rows that sat together in the sheet stay one paragraph, one line each.
        return "<p>" + "<br>".join(E(ln) for ln in b["lines"]) + "</p>"
    if kind == "code":
        return render_code(b, steps)
    if kind == "table":
        rows = b["rows"]
        # Pad ragged rows, then drop columns that are empty in every row
        # (the same pruning as table_flowable in xlsx_to_pdf.py).
        width = max(len(r) for r in rows)
        rows = [r + [""] * (width - len(r)) for r in rows]
        keep = [c for c in range(width) if any(r[c].strip() for r in rows)]
        head, *body = [[r[c] for c in keep] for r in rows]  # first row is the header
        th = "".join(f"<th>{E(c)}</th>" for c in head)
        trs = "".join(
            "<tr>" + "".join(f"<td>{E(c)}</td>" for c in r) + "</tr>" for r in body
        )
        return (
            f'<div class="table-wrap"><table><thead><tr>{th}</tr></thead>'
            f"<tbody>{trs}</tbody></table></div>"
        )
    return f'<h3 class="mcq-sub">{E(heading_text(b["lines"][0]))}</h3>'  # a heading inside a card


def note_html(marker: str, text: str) -> str:
    """An explanation's text after its comment marker, with a "Step n:" prefix in bold."""
    m = STEP_MARK.match(text)
    if not m:
        return f"{E(marker)} {E(text)}"
    return f'{E(marker)} <b class="note-step">{E(m.group(0).rstrip())}</b> {E(text[m.end():])}'


def render_code(b: dict, steps: dict) -> str:
    """One code block, styled like CCAF-2's samples: a strip with the file name,
    language and buttons on top; code white, comments and explanations blue.

    Every source line is a `.ln` span numbered by `data-n`; an explanation is a
    `.note` span placed above the line(s) it covers (`data-from`/`data-to`),
    indented like its first line. The block summary opens the block. The first
    note on the page that marks flow step n ("Step n: …") gets an empty
    `.step-at#step-n` anchor before it, which the flow's step n links to.
    """
    lines = b["lines"]
    notes = b.get("notes")  # {"summary", "marker", "items"} or None if not annotated
    # Nothing alignment-critical here, so let it wrap instead of scroll.
    soft = not any(ln.startswith(("  ", "\t")) or BOX_DRAWING.search(ln) for ln in lines)
    cls = "code code--soft" if soft else "code"

    # Explanation spans grouped by the source line they sit above.
    before: dict[int, list[str]] = {}
    marker = notes["marker"] if notes else "#"  # "#" or "//", whichever suits the block
    if notes:
        for it in notes["items"]:
            first = lines[it["from"] - 1]
            # Indent the note like the line it explains (CSS turns --ind into ch).
            indent = len(first.expandtabs(4)) - len(first.expandtabs(4).lstrip())
            span = f'{it["from"]}' if it["from"] == it["to"] else f'{it["from"]}–{it["to"]}'
            anchors = ""
            for k in note_steps(it["text"]):
                if not 1 <= k <= steps["count"]:
                    steps["bad"].append(f'step {k} of {steps["count"]}: {it["text"][:40]!r}')
                elif k not in steps["linked"]:
                    steps["linked"].add(k)
                    anchors += f'<span class="step-at" id="step-{k}"></span>'
            before.setdefault(it["from"], []).append(
                f'{anchors}<span class="note" data-from="{it["from"]}" data-to="{it["to"]}" '
                f'style="--ind:{indent}" title="Explains line {span}">{note_html(marker, it["text"])}</span>'
            )

    parts: list[str] = []
    if notes and notes["summary"]:
        parts.append(f'<span class="note note--sum">{E(marker)} {E(notes["summary"])}</span>')
    # comment_spans splits each line into (text, is_comment) runs: comments get
    # class "c" (blue), everything else inherits the white code colour.
    for n, segs in enumerate(comment_spans(lines), 1):
        parts.extend(before.get(n, []))
        parts.append(
            f'<span class="ln" data-n="{n}">'
            + "".join(f'<span class="c">{E(t)}</span>' if c else E(t) for t, c in segs)
            + "</span>"
        )

    # Copy is always offered; Notes and Walk through only when explanations exist.
    tools = ['<button class="copy" type="button" aria-label="Copy code">Copy</button>']
    if notes:
        cls += " has-notes"
        tools.insert(0, '<button class="notes-toggle" type="button" aria-pressed="true">Notes</button>')
        if notes["items"]:
            tools.insert(0, '<button class="walk" type="button">▶ Walk through</button>')
    # The strip: file name and language when certain (code_label), then the buttons.
    file, lang = code_label(lines)
    label = (f'<span class="code-file">{E(file)}</span>' if file else "") + (
        f'<span class="code-lang">{E(lang)}</span>' if lang else ""
    )
    return (
        f'<figure class="{cls}"><figcaption class="code-label">{label}'
        f'<span class="code-tools">{"".join(tools)}</span></figcaption>'
        f'<pre><code>{"".join(parts)}</code></pre></figure>'
    )


def mcq_code_head(b: dict, cut: int, stats: dict | None = None) -> dict | None:
    """Code block `b` without its MCQ tail (lines from `cut` on), or None if
    nothing is left. Trailing blank lines and "---" go too. Explanations of the
    removed lines are dropped (the card shows those options) and counted. The
    block's hash and annotation entry are unaffected: blocks stay as parsed."""
    lines = b["lines"][:cut]
    while lines and (not lines[-1].strip() or lines[-1].strip() == "---"):
        lines.pop()
    notes = b.get("notes")
    if notes:
        keep = [it for it in notes["items"] if it["to"] <= len(lines)]
        (MCQ_STATS if stats is None else stats)["notes_dropped"] += len(notes["items"]) - len(keep)
        notes = {**notes, "items": keep}
    if not lines:
        return None
    return {**b, "lines": lines, "notes": notes} if notes else {**b, "lines": lines}


def inline_md(s: str) -> str:
    """Escape text taken from a markdown code listing, keeping `code` spans and
    dropping ** / * emphasis markers (used only for MCQs found inside code)."""
    parts = re.split(r"(`[^`]+`)", s)
    out = []
    for part in parts:
        if len(part) > 1 and part.startswith("`") and part.endswith("`"):
            out.append(f"<code>{E(part[1:-1])}</code>")
        else:
            out.append(E(re.sub(r"\*\*|(?<!\w)\*(?=\S)|(?<=\S)\*(?!\w)", "", part)))
    return "".join(out)


MCQ_STEPS = (("scenario", "Scenario"), ("question", "Question"), ("answer", "Your answer"), ("why", "Why"))


def and_list(items: list[str]) -> str:
    """"B", "B and D", "A, B and D"."""
    return items[0] if len(items) == 1 else ", ".join(items[:-1]) + " and " + items[-1]


def render_mcq(m: dict, blocks: list[dict], steps: dict, heading, *,
               stats: dict | None = None, extra: dict | None = None) -> str:
    """One multiple-choice question as a self-contained card, the same layout
    for every MCQ: title, a 4-step tracker (Scenario → Question → Your answer →
    Why), then one panel per step.

    A multiple-response item (several correct letters) is the same card with
    toggle buttons: the reader picks as many options as there are answers and
    presses Check (app.js), and every correct option is marked.

    The Scenario panel holds the question's own setup blocks (prose, code and
    tables render as everywhere else); the options are buttons; each option's
    reason ("Why A fails: …") sits under it and the rest of the explanation
    fills the Why panel. app.js hides the answer, the reasons and the Why panel
    until a pick or Reveal, and drives the tracker. Without JS, and in print,
    everything is shown with the answer marked. `heading` is render_blocks'
    helper, so the card title gets the page's next anchor and TOC entry.

    `stats` is the counter dict to add to (MCQ_STATS by default). `extra`, used
    by the practice assessments, adds a `badge` (HTML) to the top bar, a `tag`
    (HTML, the scenario the question belongs to) above the title, a `src` line
    (HTML) to the result line and `attrs` ({name: value}) to the card.
    """
    stats = MCQ_STATS if stats is None else stats
    extra = extra or {}
    fmt = inline_md if m["style"] == "code" else E
    k, total = m["k"], m["total"]
    answers = m["answers"]
    multi = len(answers) > 1
    # Page headings that sat inside the absorbed setup ("MCQ Case Studies", a
    # case-study heading above a page-top scenario) stay page headings, before the card.
    before = "".join(heading(heading_text(blocks[i]["lines"][0])) for i in m["setup_out"])
    title = m["title"]
    head = heading(f"Question {k}: {title}" if title else f"Question {k}", "doc-h mcq-title")

    # Scenario: the case-study setup (or a link to the card that shows it), the
    # marker's extra lines, then the question's own setup blocks.
    scenario = []
    if m["setup_ref"]:
        scenario.append(f'<p class="mcq-same"><a href="#mcq-{m["setup_ref"]}-scenario">'
                        f'Same scenario as Question {m["setup_ref"]} ↑</a></p>')
    scenario += [f"<p>{E(ln)}</p>" for ln in m.get("marker_extra", [])]
    for ci in m["setup"] + m["context"]:
        b = blocks[ci]
        if ci in m["setup_lines"]:
            b = {**b, "lines": m["setup_lines"][ci]}  # scenario labels dropped (the panel is labelled)
        if ci in m["context_cut"]:
            b = mcq_code_head(b, m["context_cut"][ci], stats)  # the question sentence moved to the Question panel
            if b is None:
                continue
        scenario.append(render_block(b, steps))

    items = []
    for n, o in enumerate(m["options"]):
        ok = o["letter"] in answers
        why = "".join(f'<span class="mcq-why">{fmt(w)}</span>' for w in o["why"])
        if ok and not o["why"] and m["why"]:
            why = '<span class="mcq-why mcq-why--see">Explained under Why, below.</span>'
            stats["correct_see_why"] += 1
        items.append(
            f'<li class="mcq-opt{" is-correct" if ok else ""}" data-letter="{o["letter"]}" style="--i:{n}">'
            f'<button class="mcq-pick" type="button">'
            f'<b class="mcq-letter">{o["letter"]}</b>'
            f'<span class="mcq-text">{fmt(o["text"])}</span>'
            f'<span class="mcq-mark" aria-hidden="true"></span></button>{why}</li>'
        )
    hedge = f' <span class="mcq-hedge">{E(m["hedge"])}</span>' if m["hedge"] else ""

    # Why: explanation lines (a "Key principle:" line stands out) and any table or code it introduces.
    why = []
    for kind, v in m["why"]:
        if kind == "block":
            why.append(render_block(blocks[v], steps))
        else:
            cls = ' class="mcq-key"' if re.match(r"^\W*Key\s+(?:Principle|Takeaway|Insight)", v, re.I) else ""
            why.append(f"<p{cls}>{fmt(v)}</p>")
    if not why:
        why.append('<p class="mcq-why-note">The reason for each option is shown under it.</p>')

    your = "Your answers" if multi else "Your answer"
    track = "".join(
        f'<li class="mcq-step" data-step="{key}" style="--s:{n}">'
        f'<button type="button" class="mcq-go" data-go="{key}"><b class="mcq-step-n">{n + 1}</b>'
        f'<span class="mcq-step-label">{your if key == "answer" else label}</span></button></li>'
        for n, (key, label) in enumerate(MCQ_STEPS)
    )
    correct = ("Correct answers: " if multi else "Correct answer: ") + and_list([f"<b>{a}</b>" for a in answers])
    # Multiple response: the reader toggles options and presses Check once the count is right.
    submit = (f'<p class="mcq-submit"><button class="mcq-check" type="button" disabled>Check answers</button>'
              f'<span class="mcq-picked" aria-live="polite">0 of {len(answers)} picked</span></p>') if multi else ""

    def panel(key: str, label: str, body: str) -> str:
        return (f'<div class="mcq-panel mcq-panel--{key}" id="mcq-{k}-{key}" data-panel="{key}">'
                f'<p class="mcq-label">{label}</p>{body}</div>')

    stem = "<br>".join(fmt(ln) for ln in m["stem"])
    stats["reasons"] += sum(len(o["why"]) for o in m["options"])
    stats["why_lines"] += len(m["why"])
    stats["dropped"] += len(m["dropped"])
    stats["setup"] += bool(m["setup"])
    stats["setup_ref"] += bool(m["setup_ref"])
    stats["all_reasons"] += all(o["why"] for o in m["options"])
    stats["multi"] += multi
    cls = "mcq" + (" mcq--multi" if multi else "") + ("" if scenario else " no-scenario")
    select = f' data-select="{len(answers)}"' if multi else ""
    select += "".join(f' data-{k}="{A(str(v))}"' for k, v in extra.get("attrs", {}).items())
    src = f'<span class="mcq-src">{extra["src"]}</span>' if extra.get("src") else ""
    opts_label = f' aria-label="Select {len(answers)}"' if multi else ""
    return before + (
        f'<section class="{cls}" aria-label="Question {k} of {total}" '
        f'data-answer="{",".join(answers)}"{select} style="--n:{len(m["options"])}">'
        '<div class="mcq-top">'
        f'<span class="mcq-kicker">{"Multiple response" if multi else "Multiple choice"} '
        f'<span class="mcq-count">{k} of {total}</span></span>'
        + extra.get("badge", "") +
        f'<span class="mcq-hint">{f"Pick {len(answers)} answers" if multi else "Pick an answer"}</span>'
        '<button class="mcq-reveal" type="button">Reveal answer</button>'
        '<button class="mcq-again" type="button">Try again ↺</button></div>'
        + extra.get("tag", "") +
        f'{head}<ol class="mcq-track" aria-label="Steps">{track}</ol>'
        + (panel("scenario", "Scenario", "".join(scenario)) if scenario else "")
        + panel("question", "Question", f'<p class="mcq-q">{stem}</p>')
        + panel(
            "answer", your,
            f'<ol class="mcq-opts"{opts_label}>{"".join(items)}</ol>{submit}'
            # One line: "Correct answer: B" without JS; app.js prefixes ✓/✗ and the pick.
            f'<p class="mcq-result" role="status" aria-live="polite"><span class="mcq-verdict"></span>'
            f'<span class="mcq-correct">{correct}</span>{hedge}{src}</p>',
        )
        + panel("why", "Why", "".join(why))
        + "</section>"
    )


def page_ref(slug: str) -> str:
    """The short chip for a page a workflow step opens: task-3-1 -> "3.1", scenario-2 -> "S2"."""
    kind, _, num = slug.partition("-")
    return ("S" + num) if kind == "scenario" else num.replace("-", ".")


def render_lanes(raw_lanes: list[dict], linked: set[int] | None = None, titles: dict[str, str] | None = None,
                 *, page: str = "", anti: re.Pattern | None = None) -> list[str]:
    """The lanes of a flow, as `.flow-lane` divs (render_flow wraps them).

    A step with `to` opens that page; a step in `linked` opens its marked note:
    `#step-n` on its own page, or `<page>.html#step-n` when `page` is given (the
    Mindmap draws every page's lanes). A lane whose label matches `anti` is a
    mistake the page teaches ("Before"), styled as such.
    """
    linked = linked or set()
    titles = titles or {}
    labelled = any(lane["label"] for lane in raw_lanes)
    lanes = []
    for lane in raw_lanes:
        last_k = len(lane["steps"]) - 1
        items = []
        for k, s in enumerate(lane["steps"]):
            if s.get("to"):
                name = titles.get(s["to"], s["to"])
                go = (
                    f'<span class="flow-ref" aria-hidden="true">{E(page_ref(s["to"]))}</span>'
                    f'<a class="flow-go" href="{s["to"]}.html" title="Open {A(name)}" '
                    f'aria-label="Step {s["n"]}: {A(s["text"])}. Open {A(name)}"></a>'
                )
            elif s["n"] in linked:
                go = (
                    f'<a class="flow-go" href="{page + ".html" if page else ""}#step-{s["n"]}" '
                    f'title="Show step {s["n"]} in the code" '
                    f'aria-label="Step {s["n"]}: {A(s["text"])}. Show it in the code"></a>'
                )
            else:
                go = ""
            sid = f' id="wf-{s["n"]}"' if s.get("to") else ""
            items.append(
                f'<li class="flow-step{" is-linked" if go else ""}"{sid} style="--i:{s["n"] - 1}">'
                f'<b class="flow-n">{s["n"]}</b><span class="flow-text">{E(s["text"])}</span>{go}'
                + ('<span class="flow-arrow" aria-hidden="true"></span>' if k < last_k else "")
                + "</li>"
            )
        first, last = lane["steps"][0]["n"], lane["steps"][-1]["n"]
        loop = (
            f'<span class="flow-loop" style="--i:{last}"><span>↺ back to {first}</span></span>'
            if lane["loop"] else ""
        )
        label = f'<span class="flow-label">{E(lane["label"])}</span>' if labelled else ""
        bad = " flow-lane--anti" if anti and anti.search(lane["label"]) else ""
        lanes.append(
            f'<div class="flow-lane{" is-loop" if lane["loop"] else ""}{bad}">{label}'
            f'<div class="flow-track" style="--n:{len(lane["steps"])}">'
            f'<ol class="flow-steps" start="{first}">{"".join(items)}</ol>{loop}</div></div>'
        )
    return lanes


def render_flow(w: dict, linked: set[int] | None = None, *, kicker: str = "How it works",
                title_cls: str = "", titles: dict[str, str] | None = None) -> str:
    """An explainer, as in CCAF-2: Problem and "How it's solved" cards, then the
    flow as lanes of numbered steps.

    app.js adds .is-playing when the flow scrolls into view; app.css then lights
    the steps up in order (--i is each step's 0-based position across all lanes).
    The arrow to the next step belongs to the step it leaves, so its moving dot is
    never dimmed. A step in `linked` has a marked note in the code and links to it.
    Without JS (or with reduced motion) everything is static and fully visible.

    On the site-wide workflows every step has a `to` page instead: the step
    (id wf-n, so a page can link to it) opens that page, and a chip names it.
    `titles` maps those slugs to the page names shown in the link's tooltip.
    """
    linked = linked or set()
    labelled = any(lane["label"] for lane in w["lanes"])
    pages = any(s.get("to") for lane in w["lanes"] for s in lane["steps"])
    lanes = render_lanes(w["lanes"], linked, titles)
    cls = "flow has-labels" if labelled else "flow"
    if pages:
        cls += " flow--pages"
        hint = '<span class="flow-hint">Click a step to open the page that teaches it</span>'
    else:
        hint = '<span class="flow-hint">Click a step to see it in the code</span>' if linked else ""
    tcls = f"explainer-title {title_cls}".strip()
    tid = f' id="{w["title_id"]}"' if w.get("title_id") else ""
    return (
        f'<section class="explainer" aria-label="{A(kicker)}: {A(w["title"])}">'
        f'<h2{tid} class="{tcls}"><span class="explainer-kicker">{E(kicker)}</span>{E(w["title"])}</h2>'
        '<div class="ps">'
        f'<div class="ps-cell ps-problem"><h3>Problem</h3><p>{E(w["problem"])}</p></div>'
        f'<div class="ps-cell ps-solution"><h3>How it\'s solved</h3><p>{E(w["solution"])}</p></div>'
        "</div>"
        f'<figure class="{cls}" aria-label="Flow">'
        f'<figcaption class="flow-head"><span>Flow</span>{hint}'
        '<button class="flow-replay" type="button">Replay ▶</button></figcaption>'
        f'<div class="flow-lanes">{"".join(lanes)}</div></figure></section>'
    )


def render_toc(toc: list[dict]) -> str:
    """Nest the flat toc list into the two-level "On this page" index."""
    groups: list[tuple[dict, list[dict]]] = []
    for t in toc:
        if t["level"] == 1 or not groups:
            groups.append((t, []))  # a new top-level entry
        else:
            groups[-1][1].append(t)  # a question/step under the latest section

    def link(t: dict) -> str:
        return f'<a href="#{t["id"]}" class="toc-link">{E(t["text"])}</a>'

    items = []
    for top, subs in groups:
        sub = "".join(f"<li>{link(s)}</li>" for s in subs)
        items.append(
            f"<li>{link(top)}" + (f'<ul class="toc-sub">{sub}</ul>' if sub else "") + "</li>"
        )
    return f"<ul>{''.join(items)}</ul>"


def render_nav(pages: list[dict], current: str | None) -> str:
    """The left-rail index of all pages, grouped (Scenarios, one section per domain, …).

    `current` is the slug of the page being rendered (highlighted), or None for
    the index page, whose links point into pages/ instead of beside it. A scenario
    or a task statement opens its code page (code_href), whose back link names the
    entry here (#nav-task-5-1).
    """
    parts: list[str] = []
    last_group = None
    for p in listed(pages):
        if p["group"] != last_group:
            # Pages arrive sorted, so a group change closes the previous section.
            if last_group is not None:
                parts.append("</ul></section>")
                parts.append(group_after(last_group, guides_nav, live_nav))
            parts.append(
                f'<section class="nav-group"><h3 class="nav-group-title">'
                f'{E(p["group"])}</h3><ul class="nav-list">'
            )
            last_group = p["group"]
        cls = " is-current" if p["slug"] == current else ""
        href = code_href(p["slug"]) or (f'{p["slug"]}.html' if current else f'pages/{p["slug"]}.html')
        parts.append(
            f'<li><a class="nav-link{cls}"{" id=" + chr(34) + "nav-" + p["slug"] + chr(34) if code_href(p["slug"]) else ""} href="{href}" '
            f'data-search="{E((p["serial"] + " " + p["title"] + " " + p.get("search", "")).lower())}">'
            f'<span class="nav-serial">{E(p["serial"])}</span>'
            f'<span class="nav-title">{E(p["title"])}</span></a></li>'
        )
    parts.append("</ul></section>")
    parts.append(group_after(last_group, guides_nav, live_nav))
    return "".join(parts)


# The page skeleton shared by every page and the index. It is a str.format
# template: {title}, {root}, {nav}, {main}, {data}... are filled in, so literal
# braces (the inline theme script) are doubled. The inline script sets the theme
# before first paint so a dark-mode reader never sees a white flash.
SHELL = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title}</title>
<meta name="description" content="{desc}">
<link rel="icon" href="data:image/svg+xml,<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 32 32'><rect width='32' height='32' rx='7' fill='%234f46e5'/><text x='16' y='23' font-size='19' font-weight='700' fill='white' text-anchor='middle' font-family='system-ui,sans-serif'>C</text></svg>">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Inter:wght@400..700&family=JetBrains+Mono:wght@400..600&display=swap">
<link rel="stylesheet" href="{root}assets/app.css?v={ver}">
<script>document.documentElement.classList.add('js');try{{document.documentElement.dataset.theme=localStorage.getItem('ccaf-theme')||'dark'}}catch(e){{}}</script>
</head>
<body>
<header class="topbar">
  <button class="icon-btn nav-toggle" id="navToggle" aria-label="Toggle index" aria-expanded="false">
    <span class="bars"></span>
  </button>
  <a class="brand" href="{root}index.html">
    <span class="brand-mark">CCAF</span>
    <span class="brand-sub">Task &amp; Course Library</span>
  </a>
  <a class="home-link" href="/" title="Back to the AI Education home page">\u2190 <span class="home-long">AI Education</span><span class="home-short">Home</span></a>
  <div class="spacer"></div>
  <label class="search-wrap">
    <input id="navFilter" type="search" placeholder="Filter {count} pages\u2026" autocomplete="off">
  </label>
  {ai_toggle}
  <button class="icon-btn" id="themeToggle" aria-label="Toggle theme">
    <span class="sun">\u2600</span><span class="moon">\u25d1</span>
  </button>
</header>
<div class="progress"><span id="progressBar"></span></div>
<div class="layout">
  <nav class="rail rail-left" id="railLeft" aria-label="Index">
    <div class="rail-inner">{nav}</div>
  </nav>
  <main class="content" id="content">{main}</main>
  <aside class="rail rail-right" id="railRight" aria-label="Assistant">
    <div class="rail-inner">{aside}</div>
  </aside>
</div>
<div class="scrim" id="scrim"></div>
{data}
<script src="{root}assets/app.js?v={ver}"></script>
</body>
</html>
"""

# Opens the assistant rail where it is collapsed into a drawer (narrow screens).
AI_TOGGLE = (
    '<button class="icon-btn ai-toggle" id="aiToggle" aria-label="Ask about this page" '
    'aria-expanded="false">Ask</button>'
)

# The "Ask about this page" panel in the right rail. A plain string (not a
# template) passed into SHELL; app.js wires it up and sends the page text to the
# chosen provider straight from the browser. Its <option> list must match the
# PROVIDERS table in app.js.
AI_PANEL = """<div class="ai-card">
  <div class="ai-head">
    <span class="ai-dot" id="aiDot"></span>
    <h3>Ask about this page</h3>
  </div>

  <div id="aiSetup">
    <p class="ai-note">Connect a model to ask questions about this page. The full
    page is already embedded as JSON and will be sent as context.</p>
    <button type="button" class="ai-btn primary" id="aiConnect">Add your API key</button>
  </div>

  <form id="aiForm" class="ai-form" hidden>
    <label class="ai-label">Provider
      <select id="aiProvider">
        <option value="openai">OpenAI</option>
        <option value="claude">Claude</option>
        <option value="groq">Groq</option>
        <option value="gemini">Gemini</option>
        <option value="grok">Grok</option>
      </select>
    </label>
    <label class="ai-label">Model
      <input id="aiModel" type="text" autocomplete="off" spellcheck="false">
    </label>
    <label class="ai-label">API key
      <input id="aiKey" type="password" autocomplete="off" spellcheck="false" placeholder="Paste key">
    </label>
    <label class="ai-check"><input type="checkbox" id="aiRemember"> Remember on this device</label>
    <p class="ai-warn">Unchecked, the key is kept in memory for this tab only.
    Remembering stores it in this browser's localStorage, where any script on
    this origin could read it — avoid on shared machines.</p>
    <div class="ai-row">
      <button type="submit" class="ai-btn primary">Connect</button>
      <button type="button" class="ai-btn" id="aiCancel">Cancel</button>
    </div>
  </form>

  <div id="aiChat" hidden>
    <div class="ai-conn">
      <span id="aiConn"></span>
      <button type="button" class="ai-link" id="aiForget">Forget</button>
    </div>
    <div class="ai-log" id="aiLog"></div>
    <form class="ai-ask" id="aiAsk">
      <textarea id="aiInput" rows="3" placeholder="Ask a question about this case study…"></textarea>
      <button type="submit" class="ai-btn primary" id="aiSend">Ask</button>
    </form>
  </div>

  <p class="ai-status" id="aiStatus"></p>
</div>"""


# The fields of a page dict written to site/data/pages/<slug>.json and embedded
# in its HTML (the meta-only "sort" key stays internal).
PAGE_KEYS = ("index", "serial", "title", "group", "slug", "source", "blocks", "workflows")


def render_pager(p: dict, pages: list[dict]) -> str:
    """Previous/next links at the foot of a page (also driven by ←/→ in app.js);
    an empty <span> keeps the grid columns in place at either end."""
    total = len(listed(pages))  # the unlisted pages come last and have no neighbours
    # p["index"] is 1-based, so pages[index - 2] is the previous page and pages[index] the next one.
    prev_p = pages[p["index"] - 2] if 1 < p["index"] <= total else None
    next_p = pages[p["index"]] if p["index"] < total else None
    pager = []
    for q, cls, label in ((prev_p, "prev", "Previous"), (next_p, "next", "Next")):
        if q:
            pager.append(
                f'<a class="pager-link {cls}" href="{q["slug"]}.html">'
                f'<span class="pager-dir">{label}</span>'
                f'<span class="pager-name">{E(q["serial"])} \u00b7 {E(q["title"])}</span></a>'
            )
        else:
            pager.append("<span></span>")
    return f'<nav class="pager">{"".join(pager)}</nav>'


def page_payload(p: dict) -> dict:
    """What site/data/pages/<slug>.json and the embedded #ccaf-page hold."""
    out = {k: p[k] for k in PAGE_KEYS}
    if p.get("course"):
        # The "From the course" lectures, as plain blocks, so "Ask about this page" reads them too.
        out["blocks"] = out["blocks"] + [b for lec in p["course"] for b in lec["shown"]]
    if "items" in p:
        out["items"] = p["items"]  # practice assessments: the questions, answers and reasons
    return out


def page_data(p: dict, config: dict) -> str:
    """The page's own data, embedded for app.js (AI context, walk-throughs).
    "</" is escaped so text like "</script>" inside a cell can't end the tag."""
    payload = json.dumps(page_payload(p), ensure_ascii=False).replace("</", "<\\/")
    data = f'<script type="application/json" id="ccaf-page">{payload}</script>'
    # Only present when .env set a key; CI fails the deploy if it ever appears.
    if config:
        cfg = json.dumps(config, ensure_ascii=False).replace("</", "<\\/")
        data += f'\n<script type="application/json" id="ccaf-config">{cfg}</script>'
    return data


def render_fits(slug: str) -> str:
    """"Where this fits": links from a content page to the site-wide workflow
    steps and decisions that point at it (empty when there are none)."""
    parts = []
    for j in JOURNEYS:
        if not j["lanes"]:
            continue
        steps = [s for lane in j["lanes"] for s in lane["steps"] if s.get("to") == slug]
        if not steps and slug not in j["scenarios"]:
            continue
        nums = ", ".join(
            f'<a href="{j["slug"]}.html#wf-{s["n"]}" title="{A(s["text"])}">{s["n"]}</a>' for s in steps
        )
        word = "step" if len(steps) == 1 else "steps"
        parts.append(
            f'<span class="fits-item"><a href="{j["slug"]}.html" title="{A(j["title"])}">Workflow {j["n"]}</a>'
            + (f' <span class="fits-steps">{word} {nums}</span>' if steps else "") + "</span>"
        )
    every = next((j for j in JOURNEYS if j["all_choices"]), None)
    decisions = [c for c in CHOICES.values() if any(o["to"] == slug for o in c["options"])]
    if every and decisions:
        links = " · ".join(
            f'<a href="{every["slug"]}.html#d-{c["id"]}">{E(c["question"])}</a>' for c in decisions
        )
        parts.append(f'<span class="fits-item fits-decide">Decide: {links}</span>')
    if CONCEPTS and slug in CONCEPTS["tasks"]:
        d = slug.split("-")[1]
        parts.append(f'<span class="fits-item"><a href="cheatsheet-{d}.html#t-{slug[5:]}">Cheat sheet</a></span>')
    if CONCEPTS and (slug in CONCEPTS["tasks"] or slug.startswith("scenario-")):
        anchor = slug[5:] if slug.startswith("task-") else slug
        parts.append(f'<span class="fits-item"><a href="mindmap.html#m-{anchor}">Mindmap</a></span>')
    if not parts:
        return ""
    return f'<p class="fits"><span class="fits-label">Where this fits</span>{"".join(parts)}</p>'


def course_explainer(b: dict) -> str:
    """A course lecture's Problem / How it's solved / Flow, drawn like the page explainers."""
    w = {"title": f'{b["ref"]} sample', "problem": b["problem"], "solution": b["solution"], "lanes": b["lanes"]}
    return render_flow(w, kicker="How the sample works", title_cls="course-flow-title")


def page_html(p: dict, pages: list[dict], nav: str, config: dict, ver: str) -> str:
    """The full HTML of one content page."""
    # The body is rendered first so the explainer knows which steps the code marks.
    steps = {"count": sum(w["step_count"] for w in p["workflows"]), "linked": set(), "bad": []}
    mcqs = find_mcqs(p["blocks"])  # runs of blocks drawn as MCQ cards
    MCQ_STATS["warnings"].extend(mcq_warnings(p["slug"], p["blocks"], mcqs))
    MCQ_STATS["warnings"].extend(mcq_balance(p["slug"], mcqs, MCQ_STATS["balance"]))
    if p.get("html"):  # a course reference page, drawn by course_merge
        body, toc = p["html"], list(p["toc"])
    else:
        body, toc = render_blocks(p["blocks"], steps, mcqs)
    course_html, course_toc = course_merge.render_course(
        p.get("course", []), comment_spans, course_explainer, standalone=p["slug"] == course_merge.EXTRAS)
    toc += course_toc
    flows = "".join(render_flow(w, steps["linked"]) for w in p["workflows"])
    STEP_STATS["steps"] += steps["count"]
    STEP_STATS["linked"] += len(steps["linked"])
    LINKED_STEPS[p["slug"]] = set(steps["linked"])
    STEP_STATS["bad"].extend(f'{p["slug"]}: {b}' for b in steps["bad"])
    total = len(listed(pages))
    place = f' <span class="sep">/</span> {p["index"]} of {total}' if p["index"] <= total else ""

    toc_html = ""
    if toc:
        toc_html = (
            '<details class="toc" open><summary>On this page</summary>'
            f"{render_toc(toc)}</details>"
        )

    main = f"""<article class="doc">
  <p class="eyebrow">{E(p["group"])}{place}</p>
  <h1 class="doc-title"><span class="serial-chip">{E(p["serial"])}</span>{E(p["title"])}</h1>
  <p class="source">Source: {E(p["source"]["book"])} <span class="sep">/</span> {E(p["source"]["sheet"])}</p>
  {render_fits(p["slug"])}
  {toc_html}
  {flows}
  <div class="prose">{body}</div>
  {course_html}
  {render_pager(p, pages)}
</article>"""
    data = page_data(p, config)

    return SHELL.format(
        title=E(f'{p["serial"]}: {p["title"]} \u2014 CCAF'),
        desc=E(f'{p["group"]} {p["serial"]}: {p["title"]}'),
        root="",
        ver=ver,
        count=total,
        ai_toggle=AI_TOGGLE,
        nav=nav,
        main=main,
        aside=AI_PANEL,
        data=data,
    )


def index_html(pages: list[dict], nav: str, ver: str) -> str:
    """The home page: one card per page, grouped, plus the pipeline explainer."""
    cards = []
    last_group = None
    for p in listed(pages):
        if p["group"] != last_group:
            if last_group is not None:
                cards.append("</div></section>")
                cards.append(group_after(last_group, guides_cards, live_cards))
            cards.append(
                f'<section class="group"><h2 class="group-title">{E(p["group"])}'
                f'<span class="group-count">{sum(1 for q in pages if q["group"] == p["group"])}</span>'
                f'</h2><div class="card-grid">'
            )
            last_group = p["group"]
        # The card's footer counts what the page holds, e.g. "4 code blocks · 2 tables".
        blocks = p["blocks"]
        n_code = sum(1 for b in blocks if b["kind"] == "code")
        n_table = sum(1 for b in blocks if b["kind"] == "table")
        bits = []
        if p["group"] == ASSESS_GROUP:
            n_tasks = len({it["task"] for it in p["items"]})
            bits.append(f'{len(p["items"])} questions \u00b7 {n_tasks} tasks \u00b7 {len(p["form"]["scenarios"])} scenarios')
        elif p["group"] == JOURNEY_GROUP:
            j = p["journey"]
            if j["step_count"]:
                bits.append(f'{j["step_count"]} steps')
            bits.append(f'{len(j["choices"])} decisions')
            if j["all_choices"]:
                bits.append(f'{len(DOMAINS)} domains')
        elif p["group"] == CHEAT_GROUP:
            ts = [t for sl, t in CONCEPTS["tasks"].items() if sl.startswith(f'task-{p["domain"]}-')]
            bits.append(f'{len(ts)} tasks \u00b7 {sum(len(t["concepts"]) for t in ts)} concepts \u00b7 '
                        f'{sum(len(t["antipatterns"]) for t in ts)} anti-patterns')
        elif p["group"] == MINDMAP_GROUP:
            bits.append(f"{len(DOMAINS)} domains \u00b7 every task, flow and case study")
        elif p["group"] == final_sheet.GROUP:
            bits.append(p["meta"])
        else:
            if n_code:
                bits.append(f"{n_code} code block" + ("" if n_code == 1 else "s"))
            if n_table:
                bits.append(f"{n_table} table" + ("" if n_table == 1 else "s"))
        if code_href(p["slug"]):
            bits = ["runs in the browser", "download the code"]
        cards.append(
            f'<a class="card" href="{code_href(p["slug"]) or "pages/" + p["slug"] + ".html"}">'
            f'<span class="card-serial">{E(p["serial"])}</span>'
            f'<span class="card-title">{E(p["title"])}</span>'
            f'<span class="card-meta">{" \u00b7 ".join(bits) or "text only"}</span></a>'
        )
    cards.append("</div></section>")

    explainer = ""  # the home page lists the exam guide's parts and the practice exams only (24 Dec 2026)

    n_content = sum(1 for p in pages if is_content(p))
    n_assess = sum(1 for p in pages if p["group"] == ASSESS_GROUP)
    # Laid out as the exam guide is: its scenarios, its task statements by domain, its exercises; then the practice exams.
    n_scen = sum(1 for p in pages if p["group"] == SCENARIO_GROUP)
    n_task = sum(1 for p in pages if is_content(p) and p["group"] != SCENARIO_GROUP)
    practice = (f" Its {n_scen} scenarios, its {n_task} task statements by domain and its {len(EXERCISES)} hands-on "
                "exercises, each with the guide's own words beside the code.")
    if n_assess:
        practice += (f" Then test yourself with {n_assess} practice assessment{'s' if n_assess != 1 else ''} "
                     "built like the real exam.")
    mm_btn = ""
    main = f"""<div class="home">
  <header class="hero">
    <p class="eyebrow">Claude Certified Architect \u2014 Foundations</p>
    <h1>Scenarios, task statements &amp; exercises</h1>
    <p class="lede">The whole syllabus as code you can run, laid out like the exam guide.{practice}</p>
    <div class="hero-actions">
      <a class="btn primary" href="pages/{pages[0]["slug"]}.html">Start at {E(pages[0]["serial"])}</a>
      {mm_btn}
    </div>
    {COURSE_BOX}
  </header>
  {"".join(cards)}
  {explainer}
</div>"""

    return SHELL.format(
        title="CCAF \u2014 Task &amp; Course Library",
        desc=f"All {n_content} CCAF case studies and task statements.",
        root="",
        ver=ver,
        count=len(listed(pages)),
        ai_toggle="",
        nav=nav,
        main=main,
        aside=AI_PANEL,
        data="",
    )


# ---------------------------------------------------------------- practice assessments

ASSESS_GROUP = "Practice Assessments"
JOURNEY_GROUP = "Workflows"  # the site-wide workflows, listed after the assessments
COURSE_GROUP = "Course Guide"  # course pages: extra lectures, topic checklist, lecture finder (course_merge)
COURSE_BOX = ""  # "Exam at a glance" for the home page, set by main() from the course guide


def is_content(p: dict) -> bool:
    """A page parsed from a workbook sheet (not an assessment, a site-wide
    workflow, a cheat sheet or the Mindmap)."""
    return p["group"] not in (ASSESS_GROUP, JOURNEY_GROUP, CHEAT_GROUP, MINDMAP_GROUP, COURSE_GROUP, final_sheet.GROUP)

# The menu follows the exam guide's three parts, then the practice exams (owner's choice, 24 Dec 2026): Scenarios,
# the task statements by domain, Exercises, Practice Assessments, then the Final Cheat Sheet (25 Dec 2026).
# Nothing else is listed.
UNLISTED = (JOURNEY_GROUP, "Cheat Sheets", "Mindmap", COURSE_GROUP)


def listed(pages: list[dict]) -> list[dict]:
    """The pages the left menu, the home page cards and the pager show. The workflows, cheat sheets, Mindmap and
    Course Guide pages are left out (owner's choices, 23-24 Dec 2026): they keep their addresses, and old links still
    open them. They come after every listed page (main() puts the course pages last), so a listed page's index is
    its place among the listed ones."""
    return [p for p in pages if p["group"] not in UNLISTED]


ASSESS_TITLE = "Practice exam: full syllabus"  # also the address: /CCAF/full-syllabus/assessment<N>
# Before 23 Dec 2026 each assessment covered four scenarios and was named after them.
ASSESS_EARLIER = {
    "assessment-1": ["customer-support-code-generation-multi-agent-research-data-extraction/assessment1"],
    "assessment-2": ["customer-support-developer-productivity-ci-cd-data-extraction/assessment2"],
    "assessment-3": ["code-generation-multi-agent-research-developer-productivity-ci-cd/assessment3"],
    "assessment-4": ["customer-support-multi-agent-research-ci-cd-data-extraction/assessment4"],
    "assessment-5": ["code-generation-multi-agent-research-developer-productivity-data-extraction/assessment5"],
}
EXAM_PAGE = "https://anthropic-partners.skilljar.com/claude-certified-architect-foundations-certification"


def _item_blocks(it: dict, sc: dict) -> list[dict]:
    """One assessment question as plain blocks, for the page JSON and the AI
    context. `sc` is its scenario."""
    m, blocks = it["m"], it["blocks"]
    out = [{"kind": "heading", "lines": [f'Question {it["k"]}: {m["title"]}' if m["title"] else f'Question {it["k"]}'], "rows": []},
           {"kind": "prose", "lines": [f'Scenario {sc["id"]}: {sc["title"]}'], "rows": []}]
    for ci in m["setup"] + m["context"]:
        b = blocks[ci]
        lines = m["setup_lines"].get(ci, b["lines"])
        if ci in m["context_cut"]:
            lines = lines[:m["context_cut"][ci]]
        out.append({"kind": b["kind"], "lines": list(lines), "rows": b["rows"]})
    out.append({"kind": "prose", "lines": list(m["stem"]), "rows": []})
    out.append({"kind": "prose", "lines": [f'{o["letter"]}) {o["text"]}' for o in m["options"]], "rows": []})
    out.append({"kind": "prose", "lines": [("Correct answers: " if len(m["answers"]) > 1 else "Correct answer: ")
                                           + ", ".join(m["answers"])], "rows": []})
    return out


def assessment_pages(forms: list[dict], first_index: int) -> list[dict]:
    """A page dict per finished assessment, numbered on from the content pages."""
    out = []
    for f in forms:
        if f["pending"]:
            continue
        blocks: list[dict] = []
        items: list[dict] = []
        for k, it in enumerate(f["items"], 1):
            it["k"] = k
            m = it["m"]
            blocks.extend(_item_blocks(it, f["scenarios"][it["scenario"]]))
            items.append({
                "n": k, "scenario": it["scenario"], "domain": it["domain"], "task": it["task"],
                "kind": it["kind"], "ref": it["ref"], "source": source_label(it), "title": m["title"],
                "stem": m["stem"], "select": len(m["answers"]) if len(m["answers"]) > 1 else 1,
                "options": [{"letter": o["letter"], "text": o["text"], "why": o["why"]} for o in m["options"]],
                "answers": m["answers"],
            })
        out.append({
            "index": first_index + len(out), "serial": f'Assessment {f["n"]}', "title": ASSESS_TITLE,
            "group": ASSESS_GROUP, "slug": f["slug"],
            "source": {"book": "content/assessments", "sheet": f'{f["slug"]}.json'},
            "blocks": blocks, "workflows": [], "items": items, "form": f, "sort": (9, f["n"]),
        })
    return out


def source_label(it: dict) -> str:
    """Where an assessment item comes from. A question about a file of a live project names the project and the
    file: "Domain 1 in code: hooks/normalize.py"."""
    m = re.fullmatch(r"live-(case-studies|domain)(\d+)#/(.+)", it.get("source") or "")
    return f'{"Case studies" if m[1] == "case-studies" else "Domain"} {m[2]} in code: {m[3]}' if m else it["label"]


def assessment_html(p: dict, pages: list[dict], nav: str, config: dict, ver: str) -> str:
    """A practice assessment: the title, the score bar, then straight to Question 1.
    Each question has a tag naming its scenario; a results panel closes the page
    (app.js keeps the score)."""
    f = p["form"]
    items, scenarios = f["items"], f["scenarios"]
    total = len(items)
    steps = {"count": 0, "linked": set(), "bad": []}
    hn = 0

    def heading(text: str, cls: str = "doc-h") -> str:
        nonlocal hn
        hn += 1
        return f'<h2 id="{heading_id(hn)}" class="{cls}">{E(text)}</h2>'

    body = []
    ms = []
    exempt = set()
    for it in items:
        sc = scenarios[it["scenario"]]
        m = {**it["m"], "k": it["k"], "total": total}
        ms.append(m)
        badge = ""
        if it["kind"] == "guide":
            exempt.add(it["k"])
            badge = f'<span class="mcq-badge" title="{A(it["label"])}">Official sample · Exam Guide Q{it["guide"]}</span>'
        link = f' <a href="{sc["page"]}.html">Scenario {sc["id"]} in code ↗</a>' if sc["page"] else ""
        tag = (f'<details class="mcq-scn"><summary>Scenario {sc["id"]} · {E(sc["title"])}</summary>'
               f'<p>{E(sc["intro"])}{link}</p></details>')
        where = f'<a href="{it["href"]}">{E(it["label"].split(", Question")[0])} in code ↗</a>' if it["href"] else E(it["label"])
        if it.get("source"):  # a question about code: its file in the live project
            where = f'<a href="{href_of(it["source"])}">{E(source_label(it))} ↗</a>'
        src = f'Domain {it["domain"]} · Task {E(it["task"])} · {where}'
        attrs = {"q": it["k"], "domain": it["domain"], "task": it["task"], "scenario": sc["id"], "kind": it["kind"]}
        body.append(render_mcq(m, it["blocks"], steps, heading,
                               stats=ASSESS_STATS, extra={"badge": badge, "tag": tag, "src": src, "attrs": attrs}))
        ASSESS_STATS[m["style"]] += 1
    bal: dict = {}
    ASSESS_STATS["warnings"].extend(mcq_balance(p["slug"], ms, bal, exempt))
    p["balance"] = bal

    # Results: filled in by app.js as questions are answered (rows keyed by data-row).
    dom_n = Counter(it["domain"] for it in items)
    scn_n = Counter(it["scenario"] for it in items)
    rows_d = "".join(
        f'<tr data-row="d{d}"><th scope="row">{d}. {E(name)}</th><td>{dom_n[d]}</td>'
        f'<td data-v="answered">0</td><td data-v="correct">0</td><td data-v="pct">–</td></tr>'
        for d, name in DOMAINS.items()
    )
    rows_s = "".join(
        f'<tr data-row="s{sc["id"]}"><th scope="row">{sc["id"]}. {E(sc["title"])}</th><td>{scn_n[sc["id"]]}</td>'
        f'<td data-v="answered">0</td><td data-v="correct">0</td><td data-v="pct">–</td></tr>'
        for sc in scenarios.values()
    )
    head = "<thead><tr><th>{}</th><th>Items</th><th>Answered</th><th>Correct</th><th>Score</th></tr></thead>"
    result = (
        f'<section class="assess-result" id="assess-result">'
        + heading("Your results")
        + '<p class="assess-summary" data-v="summary">Answer a question to start your score.</p>'
        f'<div class="table-wrap"><table class="assess-table">{head.format("Domain")}<tbody>{rows_d}</tbody></table></div>'
        f'<div class="table-wrap"><table class="assess-table">{head.format("Scenario")}<tbody>{rows_s}</tbody></table></div>'
        '<p class="assess-missed" data-v="missed"></p>'
        '<p class="assess-note">The real exam reports a scaled score from 100 to 1,000 and passes at 720. '
        'This page shows the raw share of questions you got right on the first try. '
        f'<a href="{EXAM_PAGE}">Official exam page ↗</a></p>'
        '</section>'
    )
    bar = (
        f'<div class="assess-bar" id="assessBar" data-total="{total}" role="status" aria-live="polite">'
        f'<span class="assess-stat"><b data-v="answered">0</b> of {total} answered</span>'
        '<span class="assess-stat"><b data-v="correct">0</b> correct <span class="assess-pct" data-v="pct"></span></span>'
        '<span class="assess-stat assess-time" title="Time since your first answer"><b data-v="time">0:00</b> of 120:00</span>'
        '<a class="assess-jump" href="#assess-result">Results ↓</a>'
        '<button class="assess-reset" type="button">Reset</button>'
        '</div>'
    )
    # Saved answers are kept by question number, so they belong to this exact list of questions.
    form_id = hashlib.sha1("|".join(it["ref"] for it in items).encode()).hexdigest()[:8]
    main = f"""<article class="doc assess" data-assess="{p["slug"]}" data-form="{form_id}">
  <p class="eyebrow">{E(p["group"])} <span class="sep">/</span> {p["index"]} of {len(listed(pages))}</p>
  <h1 class="doc-title"><span class="serial-chip">{E(p["serial"])}</span>{E(p["title"])}</h1>
  {bar}
  <div class="prose">{"".join(body)}</div>
  {result}
  {render_pager(p, pages)}
</article>"""
    return SHELL.format(
        title=E(f'{p["serial"]}: Practice exam — CCAF'),
        desc=E(f'CCAF practice assessment {f["n"]}: {total} questions on the full syllabus'),
        root="", ver=ver, count=len(listed(pages)), ai_toggle=AI_TOGGLE, nav=nav, main=main,
        aside=AI_PANEL, data=page_data(p, config),
    )


# ---------------------------------------------------------------- site-wide workflows

JOURNEY_STATS: dict = {"steps": 0, "linked": 0}  # filled while rendering, printed by main()


def render_choice(c: dict, titles: dict[str, str], heading) -> str:
    """A decision card: the question, a branch to 2-4 options (each with when it
    fits and a link to the page that teaches it), then the common trap.

    Like the flows, app.js arms it (.is-armed) and plays it once in view
    (.is-playing): the question lights up, the branch draws, the options light
    in turn (--i) and the trap appears last. Static without JS, under reduced
    motion and in print. `heading` returns the question as a TOC heading.
    """
    if c.get("tree"):
        return render_tree(c, titles, heading)
    n = len(c["options"])
    opts = "".join(
        f'<li class="choice-opt" style="--i:{k + 1}"><a class="choice-link" href="{o["to"]}.html" '
        f'title="Open {A(titles.get(o["to"], o["to"]))}">'
        f'<b class="choice-name">{E(o["name"])}</b><span class="choice-when">{E(o["when"])}</span>'
        f'<span class="choice-ref">{E(titles.get(o["to"], o["to"]).split(":")[0])} ↗</span></a></li>'
        for k, o in enumerate(c["options"])
    )
    note = f'<p class="choice-note">{E(c["note"])}</p>' if c["note"] else ""
    return (
        f'<figure class="choice" id="d-{c["id"]}" style="--n:{n}" aria-label="Decision: {A(c["question"])}">'
        f'<div class="choice-top" style="--i:0"><span class="choice-kicker">Decide</span>'
        f'<span class="choice-dom">Domain {c["domain"]}</span>'
        '<button class="flow-replay" type="button">Replay ▶</button></div>'
        + heading(c["question"])
        + f'<ol class="choice-opts">{opts}</ol>'
        f'<p class="choice-trap" style="--i:{n + 1}"><b>Common trap</b> {E(c["trap"])}</p>{note}</figure>'
    )


LANG_NAME = {"python": "Python", "json": "JSON", "yaml": "YAML", "bash": "Shell", "markdown": "Markdown",
             "text": "Prompt"}


def render_snippet(lines: list[str], lang: str, cls: str = "") -> str:
    """A short code example in the site's code style (white code, blue comments,
    a language strip and Copy), without explanations."""
    body = "".join(
        f'<span class="ln" data-n="{n}">'
        + "".join(f'<span class="c">{E(t)}</span>' if c else E(t) for t, c in segs) + "</span>"
        for n, segs in enumerate(comment_spans(lines), 1)
    )
    return (
        f'<figure class="{f"code code--soft {cls}".strip()}"><figcaption class="code-label">'
        f'<span class="code-lang">{E(LANG_NAME.get(lang, lang))}</span><span class="code-tools">'
        '<button class="copy" type="button" aria-label="Copy code">Copy</button></span></figcaption>'
        f'<pre><code>{body}</code></pre></figure>'
    )


def render_tree(c: dict, titles: dict[str, str], heading, *, mini: bool = False, here: str = "",
                full: str = "") -> str:
    """A decision as a yes/no ladder: the question, then checks asked in order.
    Yes on a check goes right to its answer (when it fits, a code example and the
    page that teaches it); No goes down to the next check; the last answer is
    the fallback when every check says No. The trap closes it.

    app.js plays it once in view like the flows (.is-armed, then .is-playing:
    each check, its Yes branch and answer light in turn, --i) and adds "Walk
    it": Yes/No buttons on each check light one path. Static without JS.

    `mini` is the cheat-sheet form: no code and no id (a decision can sit under
    several tasks), answers that open `here` marked .is-here, and a link to the
    full tree (`full`) in the top bar.
    """
    opts = c["options"]
    rungs = []
    for k, o in enumerate(opts):
        name = titles.get(o["to"], o["to"])
        ref = name.split(":")[0]
        href = f'{o["to"]}.html' + (f'#{o["at"]}' if o["at"] else "")
        fallback = not o["ask"]
        check = (
            '<div class="tree-check tree-check--else"><span class="tree-ask">Otherwise</span></div>'
            if fallback else
            f'<div class="tree-check"><b class="tree-k">{k + 1}</b><span class="tree-ask">{E(o["ask"])}</span>'
            '<span class="tree-walk" hidden><button type="button" data-go="yes">Yes</button>'
            '<button type="button" data-go="no">No</button></span></div>'
        )
        code = render_snippet(o["code"], o["lang"], "tree-code") if o["code"] and not mini else ""
        if code:
            code = code.replace("code code--soft tree-code", "code tree-code", 1)  # code keeps its lines
        answer = (
            f'<div class="tree-ans{" is-here" if here and o["to"] == here else ""}">'
            f'<a class="tree-name" href="{href}" title="Open {A(name)}">'
            f'{E(o["name"])}</a><p class="tree-when">{E(o["when"])}</p>{code}'
            f'<a class="tree-ref" href="{href}">{E(ref)}{" · step " + o["at"][5:] if o["at"] else ""} ↗</a></div>'
        )
        yes = '<span class="tree-yes" aria-hidden="true"></span>'
        # "No" runs down from the check to the next one; the last check has none.
        no = '<span class="tree-no" aria-hidden="true">No</span>' if k < len(opts) - 1 else ""
        rungs.append(
            f'<li class="tree-rung{" tree-rung--else" if fallback else ""}" style="--i:{k}">'
            f'<div class="tree-left">{check}{no}</div>{yes}{answer}</li>'
        )
    note = f'<p class="choice-note">{E(c["note"])}</p>' if c["note"] else ""
    n = len(opts)
    ident = "" if mini else f' id="d-{c["id"]}"'
    more = f'<a class="tree-full" href="{full}">Full tree with code ↗</a>' if full else ""
    return (
        f'<figure class="tree{" tree--mini" if mini else ""}"{ident} style="--n:{n}" '
        f'aria-label="Decision: {A(c["question"])}">'
        f'<div class="choice-top" style="--i:0"><span class="choice-kicker">Decide</span>'
        f'<span class="choice-dom">Domain {c["domain"]}</span>{more}'
        '<button class="tree-walk-btn" type="button" hidden aria-pressed="false">Walk it</button>'
        '<button class="flow-replay" type="button">Replay ▶</button></div>'
        + heading(c["question"])
        + f'<ol class="tree-rungs">{"".join(rungs)}</ol>'
        f'<p class="choice-trap tree-trap" style="--i:{n}"><b>Common trap</b> {E(c["trap"])}</p>{note}</figure>'
    )


def decision_blocks(c: dict) -> list[dict]:
    """A decision as plain blocks for the page JSON (the assistant reads it):
    each check and its answer, the answer's code, then the trap."""
    out: list[dict] = []
    for k, o in enumerate(c["options"]):
        if c["tree"]:
            lead = f'{k + 1}. {o["ask"]} Yes: ' if o["ask"] else "Otherwise: "
        else:
            lead = ""
        out.append({"kind": "prose", "rows": [], "lines": [f'{lead}{o["name"]}: {o["when"]} (see {o["to"]})']})
        if o["code"]:
            out.append({"kind": "code", "rows": [], "lines": list(o["code"])})
    out.append({"kind": "prose", "rows": [], "lines": [f'Common trap: {c["trap"]}'] + ([c["note"]] if c["note"] else [])})
    return out


def journey_pages(first_index: int, pages: list[dict]) -> list[dict]:
    """A page dict per site-wide workflow, numbered on from the assessments.

    `workflows` holds the flow (as an explainer, so the assistant's page text
    reads it the same way) and `blocks` the decisions as plain text.
    """
    out = []
    for j in JOURNEYS:
        blocks: list[dict] = [{"kind": "prose", "lines": [j["summary"]], "rows": []}]
        for cid in j["choices"]:
            c = CHOICES.get(cid)
            if not c:
                continue
            blocks.append({"kind": "heading", "lines": [f'Decision: {c["question"]}'], "rows": []})
            blocks.extend(decision_blocks(c))
        flows = []
        if j["lanes"]:
            flows.append({"id": j["slug"], "title": j["title"], "problem": j["problem"],
                          "solution": j["solution"], "lanes": j["lanes"], "step_count": j["step_count"]})
        out.append({
            "index": first_index + len(out), "serial": f'Workflow {j["n"]}', "title": j["title"],
            "group": JOURNEY_GROUP, "slug": j["slug"],
            "source": {"book": "content", "sheet": "journeys.json"},
            "blocks": blocks, "workflows": flows, "journey": j, "sort": (10, j["n"]),
        })
    return out


def journey_html(p: dict, pages: list[dict], nav: str, config: dict, ver: str) -> str:
    """A site-wide workflow: the animated flow (every step opens the page that
    teaches it), its decision cards and the pages it covers. The last workflow
    has no flow: it is every decision card, grouped by exam domain."""
    j = p["journey"]
    titles = {q["slug"]: f'{q["serial"]}: {q["title"]}' for q in pages if is_content(q)}
    toc: list[dict] = []
    hn = 0

    def next_id(text: str, level: int) -> str:
        nonlocal hn
        hn += 1
        hid = heading_id(hn)
        toc.append({"id": hid, "text": text, "level": level})
        return hid

    def heading(text: str, level: int = 1, cls: str = "doc-h") -> str:
        return f'<h2 id="{next_id(text, level)}" class="{cls}">{E(text)}</h2>'

    def question(text: str) -> str:
        return f'<h3 id="{next_id(text, 2)}" class="doc-h choice-q" style="--i:0">{E(text)}</h3>'

    body = []
    if j["lanes"]:
        stages = len(j["lanes"])
        w = {"title": f'{stages} stages, {j["step_count"]} steps', "problem": j["problem"],
             "solution": j["solution"], "lanes": j["lanes"], "title_id": next_id("The flow", 1)}
        body.append(render_flow(w, kicker="Workflow", title_cls="doc-h", titles=titles))
        JOURNEY_STATS["steps"] += j["step_count"]
        JOURNEY_STATS["linked"] += sum(1 for lane in j["lanes"] for s in lane["steps"] if s.get("to") in titles)

        body.append(heading("Decisions on this path"))
        body.append('<p class="journey-note">The choices you meet along this flow: when each option fits, '
                    'and the trap that looks right but isn\'t. Each option opens the page that teaches it.</p>')
        body.extend(render_choice(CHOICES[cid], titles, question) for cid in j["choices"] if cid in CHOICES)

        # Pages on this path, in site order, with the steps and decisions that open each.
        uses: dict[str, list[str]] = {}
        for lane in j["lanes"]:
            for s in lane["steps"]:
                uses.setdefault(s["to"], []).append(f'step {s["n"]}')
        for slug in j["scenarios"]:
            uses.setdefault(slug, [])
        for cid in j["choices"]:
            for o in CHOICES.get(cid, {}).get("options", []):
                lst = uses.setdefault(o["to"], [])
                if "decisions" not in lst:
                    lst.append("decisions")
        cards = []
        for q in pages:
            if q["slug"] not in uses:
                continue
            steps = [u for u in uses[q["slug"]] if u.startswith("step")]
            bits = []
            if steps:
                bits.append(("steps " if len(steps) > 1 else "step ") + ", ".join(u[5:] for u in steps))
            if "decisions" in uses[q["slug"]]:
                bits.append("decisions")
            cards.append(
                f'<a class="card" href="{q["slug"]}.html"><span class="card-serial">{E(q["serial"])}</span>'
                f'<span class="card-title">{E(q["title"])}</span>'
                f'<span class="card-meta">{" · ".join(bits) or "the worked case study"}</span></a>'
            )
        body.append(heading("Pages on this path"))
        body.append(f'<div class="card-grid journey-pages">{"".join(cards)}</div>')
    else:
        body.append('<p class="journey-note">Each card is one decision: the options, when each one fits, '
                    'and the common trap. Every option opens the page that teaches it. The other workflows '
                    'show the same cards where they come up along the flow.</p>')
        for d, name in DOMAINS.items():
            cs = [CHOICES[cid] for cid in j["choices"] if CHOICES.get(cid, {}).get("domain") == d]
            if not cs:
                continue
            body.append(heading(f"Domain {d}: {name}"))
            body.extend(render_choice(c, titles, question) for c in cs)

    toc_html = f'<details class="toc" open><summary>On this page</summary>{render_toc(toc)}</details>'
    src = "content/journeys.json"
    if j["lanes"]:
        src += f' · {j["step_count"]} steps, each linked to the page that teaches it · {len(j["choices"])} decisions'
    else:
        src += f' · {len(j["choices"])} decisions across the {len(DOMAINS)} exam domains'
    main = f"""<article class="doc journey" data-journey="{p["slug"]}">
  <p class="eyebrow">{E(p["group"])} <span class="sep">/</span> {p["index"]} of {len(listed(pages))}</p>
  <h1 class="doc-title"><span class="serial-chip">{E(p["serial"])}</span>{E(p["title"])}</h1>
  <p class="source">Source: {src}</p>
  <p class="journey-summary">{E(j["summary"])}</p>
  {toc_html}
  <div class="journey-body">{"".join(body)}</div>
  {render_pager(p, pages)}
</article>"""
    return SHELL.format(
        title=E(f'{p["serial"]}: {p["title"]} — CCAF'),
        desc=E(f'CCAF workflow {j["n"]}: {j["title"]}'),
        root="", ver=ver, count=len(listed(pages)), ai_toggle=AI_TOGGLE, nav=nav, main=main,
        aside=AI_PANEL, data=page_data(p, config),
    )


# ---------------------------------------------------------------- cheat sheets and the Mindmap

CHEAT_GROUP = "Cheat Sheets"  # one printable page per exam domain, after the workflows
MINDMAP_GROUP = "Mindmap"  # the whole site on one page, last
# Two site pages outside this library, listed after the cheat sheets (left menu and home page). Their links are
# absolute site paths, so sitekit leaves them as they are and the strict build checks they exist.
GUIDE_GROUP = "Guides"
GUIDE_LINKS = [
    {"href": "/project-kickoff/", "serial": "Guide", "title": "How to run a project with Claude",
     "meta": "Ten steps, one prompt \u00b7 decision flowcharts"},
    {"href": "/ccaf-code/", "serial": "Code", "title": "CCAF Code Explorer",
     "meta": "55 syllabus topics as a repository \u00b7 download the code"},
]


def guides_nav() -> str:
    """The Guides section of the left menu, in the same markup as the generated groups."""
    items = "".join(
        f'<li><a class="nav-link" href="{g["href"]}" '
        f'data-search="{E((g["serial"] + " " + g["title"] + " " + g["meta"] + " guide").lower())}">'
        f'<span class="nav-serial">{E(g["serial"])}</span><span class="nav-title">{E(g["title"])}</span></a></li>'
        for g in GUIDE_LINKS)
    return (f'<section class="nav-group"><h3 class="nav-group-title">{GUIDE_GROUP}</h3>'
            f'<ul class="nav-list">{items}</ul></section>')


def guides_cards() -> str:
    """The Guides card group on the home page."""
    cards = "".join(
        f'<a class="card" href="{g["href"]}"><span class="card-serial">{E(g["serial"])}</span>'
        f'<span class="card-title">{E(g["title"])}</span><span class="card-meta">{E(g["meta"])}</span></a>'
        for g in GUIDE_LINKS)
    return (f'<section class="group"><h2 class="group-title">{GUIDE_GROUP}'
            f'<span class="group-count">{len(GUIDE_LINKS)}</span></h2><div class="card-grid">{cards}</div></section>')


# ---------------------------------------------------------------- live examples and exercises

# Runnable code pages built by src/ccaf-live/build_live.py (which also names their addresses, the same way):
# one per scenario and one per hands-on exercise, together in the group "Live examples" after the scenarios; one for
# each scenario's case studies and one per domain, which the menu's Scenario and Task entries open (code_href).
SCENARIO_GROUP = "Scenarios"  # the group name ccaf_parse gives the scenario sheets
LIVE_GROUP = "Exercises"  # the exam guide's hands-on exercises, after the task statements
LIVE = Path(__file__).resolve().parent.parent / "ccaf-live"


def live_links(kind: str, label: str) -> dict[int, dict]:
    """{number: {href, title}} for every src/ccaf-live/<kind>/<number>/pages.json."""
    out = {}
    for f in sorted((LIVE / kind).glob("*/pages.json"), key=lambda f: int(f.parent.name)):
        d, n = json.loads(f.read_text(encoding="utf-8")), int(f.parent.name)
        out[n] = {"href": f"/CCAF/{name_slug(d['title'])}/{label}{n}", "title": d["title"],
                  "first": [(q.get("files") or [""])[0] for q in d.get("pages", [])]}  # each program's first file
    return out


LIVE_EXAMPLES = live_links("scenarios", "live-example")
EXERCISES = live_links("exercises", "exercise")
CASE_CODE = live_links("cases", "live-case-studies")  # a scenario's case studies, one project each
DOMAIN_CODE = live_links("domains", "live-domain")  # a domain, one program per task statement
LIVE_KINDS = {"live-example": LIVE_EXAMPLES, "exercise": EXERCISES, "live-case-studies": CASE_CODE, "live-domain": DOMAIN_CODE}
LIVE_NAMES = {f"{label}{n}" for label, pages in LIVE_KINDS.items() for n in pages}  # what a content link may name


def live_page(name: str) -> dict | None:
    """The live project a content link names: live-example5, exercise2, live-case-studies1 or live-domain3."""
    m = re.fullmatch(r"(live-example|exercise|live-case-studies|live-domain)(\d+)", name)
    return LIVE_KINDS[m[1]].get(int(m[2])) if m else None


TASK_TITLES: dict[str, str] = {}  # task slug -> its page title, filled by main() from the workbook (its address)


def code_href(slug: str) -> str | None:
    """The code page that the left menu and the home page open for a scenario or a task statement (owner's choices,
    24 Dec 2026): the scenario's live example, one project that covers the scenario's whole text; and the task's own
    page at its task address (task1a), which ../ccaf-live/build_live.py writes from its domain's project. None for
    every other page."""
    if m := re.fullmatch(r"scenario-(\d+)", slug):
        g = LIVE_EXAMPLES.get(int(m[1]))
        return g["href"] if g else None
    if m := re.fullmatch(r"task-(\d+)-(\d+)", slug):
        g = DOMAIN_CODE.get(int(m[1]))
        if g and int(m[2]) <= len(g["first"]) and slug in TASK_TITLES:
            return "/CCAF/" + published(slug, TASK_TITLES[slug], "task", "scenario", DOMAINS)
    return None


def live_items() -> list[tuple[str, dict]]:
    """The exam guide's hands-on exercises with their serials, Exercise 1-4. A scenario's live example has no entry:
    it is the scenario's own entry (owner's choice, 24 Dec 2026: one project per scenario, `code_href`)."""
    return [(f"Exercise {n}", g) for n, g in EXERCISES.items()]


def live_nav() -> str:
    """The Exercises section of the left menu."""
    items = "".join(
        f'<li><a class="nav-link" id="nav-{g["href"].rsplit("/", 1)[1]}" href="{g["href"]}" '
        f'data-search="{E((f"{serial} " + g["title"] + " hands-on exercise code run").lower())}">'
        f'<span class="nav-serial">{serial}</span><span class="nav-title">{E(g["title"])}</span></a></li>'
        for serial, g in live_items())
    return (f'<section class="nav-group"><h3 class="nav-group-title">{LIVE_GROUP}</h3>'
            f'<ul class="nav-list">{items}</ul></section>') if items else ""


def live_cards() -> str:
    """The Exercises card group on the home page."""
    cards = "".join(
        f'<a class="card" href="{g["href"]}"><span class="card-serial">{serial}</span>'
        f'<span class="card-title">{E(g["title"])}</span>'
        '<span class="card-meta">runs in the browser \u00b7 download the code</span></a>'
        for serial, g in live_items())
    return (f'<section class="group"><h2 class="group-title">{LIVE_GROUP}'
            f'<span class="group-count">{len(live_items())}</span></h2><div class="card-grid">{cards}</div></section>') if cards else ""


def group_after(group: str, guides, live) -> str:
    """The hand-made group that follows a generated one: the Exercises after the last domain's task statements.
    (The Guides are no longer listed; `guides` is kept for the callers' signature.)"""
    return live() if group.startswith("Domain 5") else ""


# Explainer lanes that show the mistake a page teaches; the Mindmap styles them as such.
ANTI_LANE = re.compile(r"^(Before|Single pass|Prose loop|Import trap)$")


def task_num(slug: str) -> str:
    """task-1-5 -> "1.5"."""
    return slug[5:].replace("-", ".")


def href_of(to: str) -> str:
    """A content link as a URL: "task-1-1" or "task-1-1#step-3" beside this page, or a file of a live project,
    "live-example5#/REVIEW.md" or "live-domain1#/hooks/normalize.py"."""
    page, _, frag = to.partition("#")
    if g := live_page(page):
        return f'{g["href"]}#{frag}'
    return f"{page}.html" + (f"#{frag}" if frag else "")


def decisions_for(slug: str) -> list[dict]:
    """The decision trees with an answer that opens this page."""
    return [c for c in CHOICES.values() if any(o["to"] == slug for o in c["options"])]


def extra_pages(first_index: int) -> list[dict]:
    """A cheat sheet per domain, then the Mindmap (empty without concepts.json).
    `blocks` hold their text, so the assistant can read them."""
    if not CONCEPTS:
        return []
    out = []
    for d, name in DOMAINS.items():
        dom = CONCEPTS["domains"].get(d, {"summary": "", "lastHour": []})
        blocks = [{"kind": "prose", "rows": [], "lines": [dom["summary"]]},
                  {"kind": "heading", "rows": [], "lines": ["Last-hour review"]},
                  {"kind": "prose", "rows": [], "lines": list(dom["lastHour"])}]
        for slug, t in CONCEPTS["tasks"].items():
            if not slug.startswith(f"task-{d}-"):
                continue
            blocks.append({"kind": "heading", "rows": [], "lines": [f"Task {task_num(slug)}"]})
            blocks.append({"kind": "prose", "rows": [], "lines": [c["text"] for c in t["concepts"]]})
            blocks.append({"kind": "table", "lines": [], "rows": [["Mistake", "Why it fails", "Fix"]] + [
                [a["mistake"], a["why"], a["fix"]] for a in t["antipatterns"]]})
            blocks.append({"kind": "prose", "rows": [], "lines": [f'{e["name"]}: {e["note"]}' for e in t["exact"]]})
            if t["versus"]:
                blocks.append({"kind": "table", "lines": [], "rows": [["The exam's answer", "Today"]] + [
                    [v["exam"], v["today"]] for v in t["versus"]]})
        out.append({
            "index": first_index + len(out), "serial": f"Cheat sheet {d}", "title": f"Domain {d}: {name}",
            "group": CHEAT_GROUP, "slug": f"cheatsheet-{d}", "domain": d,
            "source": {"book": "content", "sheet": "concepts.json"}, "blocks": blocks, "workflows": [],
            "sort": (11, d),
        })
    out.append({
        "index": first_index + len(out), "serial": "Mindmap", "title": "The whole exam on one map",
        "group": MINDMAP_GROUP, "slug": "mindmap", "sort": (12, 0),
        "source": {"book": "content", "sheet": "every page"},
        "blocks": [{"kind": "prose", "rows": [], "lines": [
            f"Domain {d}: {name}. {CONCEPTS['domains'].get(d, {}).get('summary', '')}" for d, name in DOMAINS.items()
        ]}] + [{"kind": "prose", "rows": [], "lines": [f"Task {task_num(slug)}:"] + [c["text"] for c in t["concepts"]]
                + [f'Anti-pattern: {a["mistake"]}. Fix: {a["fix"]}' for a in t["antipatterns"]]}
               for slug, t in CONCEPTS["tasks"].items()],
        "workflows": [],
    })
    return out


def _doc_shell(p: dict, pages: list[dict], config: dict, ver: str, nav: str, cls: str, src: str,
               lead: str, toc: list[dict], body: str, tools: str = "") -> str:
    """The frame the cheat sheets and the Mindmap share with the other pages."""
    toc_html = f'<details class="toc" open><summary>On this page</summary>{render_toc(toc)}</details>'
    main = f"""<article class="doc {cls}">
  <p class="eyebrow">{E(p["group"])} <span class="sep">/</span> {p["index"]} of {len(listed(pages))}</p>
  <h1 class="doc-title"><span class="serial-chip">{E(p["serial"])}</span>{E(p["title"])}</h1>
  <p class="source">Source: {src}{tools}</p>
  <p class="journey-summary">{lead}</p>
  {toc_html}
  <div class="{cls}-body">{body}</div>
  {render_pager(p, pages)}
</article>"""
    return SHELL.format(
        title=E(f'{p["serial"]}: {p["title"]} — CCAF'), desc=E(f'CCAF {p["serial"]}: {p["title"]}'),
        root="", ver=ver, count=len(listed(pages)), ai_toggle=AI_TOGGLE, nav=nav, main=main,
        aside=AI_PANEL, data=page_data(p, config),
    )


class _Toc:
    """Collects TOC entries and hands out heading ids (h-1, h-2, …)."""

    def __init__(self) -> None:
        self.items: list[dict] = []

    def h(self, text: str, level: int, tag: str = "h2", cls: str = "doc-h", inner: str | None = None,
          extra: str = "") -> str:
        hid = heading_id(len(self.items) + 1)
        self.items.append({"id": hid, "text": text, "level": level})
        return f'<{tag} id="{hid}" class="{cls}"{extra}>{inner if inner is not None else E(text)}</{tag}>'


def cheat_html(p: dict, pages: list[dict], nav: str, config: dict, ver: str) -> str:
    """A printable cheat sheet for one domain: the last-hour review, then per task
    what to know (one line per exam-guide item), when to use what, each
    anti-pattern with its fix, where the exam's answer differs from Claude Code
    today, the exact names to memorise and the traps."""
    d = p["domain"]
    titles = {q["slug"]: q["title"] for q in pages if is_content(q)}
    every = next((j for j in JOURNEYS if j["all_choices"]), None)
    toc = _Toc()
    dom = CONCEPTS["domains"].get(d, {"summary": "", "lastHour": []})
    body = [
        '<section class="cs-last cs-block">' + toc.h("Last-hour review", 1)
        + "<ol>" + "".join(f"<li>{E(x)}</li>" for x in dom["lastHour"]) + "</ol></section>"
    ]
    for slug, t in CONCEPTS["tasks"].items():
        if not slug.startswith(f"task-{d}-"):
            continue
        num = task_num(slug)
        head = toc.h(f"Task {num}: {titles.get(slug, '')}", 1, cls="doc-h cs-h",
                     inner=f'<a href="{slug}.html"><span class="cs-num">{E(num)}</span>{E(titles.get(slug, ""))}</a>')
        know = "".join(
            f'<li><span class="cs-ref">{E(c["ref"].split(".")[-1])}</span>{E(c["text"])} '
            f'<a class="cs-go" href="{href_of(c["to"])}" aria-label="Open the page">↗</a></li>'
            for c in t["concepts"]
        )
        boxes = [f'<div class="cs-box cs-know"><h3>Know</h3><ul>{know}</ul></div>']
        trees = decisions_for(slug)
        if trees:
            q = lambda text: f'<p class="choice-q tree-q" style="--i:0">{E(text)}</p>'
            serials = {q2["slug"]: f'{q2["serial"]}: {q2["title"]}' for q2 in pages if is_content(q2)}
            drawn = "".join(
                render_tree(c, serials, q, mini=True, here=slug,
                            full=f'{every["slug"]}.html#d-{c["id"]}' if every else "")
                for c in trees
            )
            boxes.append('<div class="cs-box cs-use"><h3>Use when: yes / no</h3>'
                         '<p class="cs-use-how">Ask the checks in order; the first Yes is the answer. '
                         'Answers for this task are marked.</p>'
                         f'{drawn}</div>')
        anti = "".join(
            f'<tr><td class="cs-bad">{E(a["mistake"])}<small>{E(a["why"])}</small></td>'
            f'<td class="cs-fix">{E(a["fix"])} <a class="cs-go" href="{href_of(a["to"])}" '
            'aria-label="Open the page">↗</a></td></tr>'
            for a in t["antipatterns"]
        )
        boxes.append('<div class="cs-box cs-anti"><h3>Anti-pattern → fix</h3><table><thead><tr>'
                     f'<th>Mistake, and why it fails</th><th>Fix</th></tr></thead><tbody>{anti}</tbody></table></div>')
        if t["versus"]:
            vs = "".join(
                f'<tr><td class="cs-exam">{E(v["exam"])}</td><td>{E(v["today"])} <a class="cs-go" '
                f'href="{href_of(v["to"])}" aria-label="Open the code">↗</a></td></tr>'
                for v in t["versus"]
            )
            boxes.append('<div class="cs-box cs-vs"><h3>Exam answer vs Claude today</h3><p class="cs-use-how">'
                         'On the exam, give the exam\'s answer. The code projects follow today\'s behaviour.</p>'
                         '<table><thead><tr><th>The exam\'s answer</th><th>Today, and where the code shows it</th></tr>'
                         f'</thead><tbody>{vs}</tbody></table></div>')
        exact = "".join(f'<li><code>{E(e["name"])}</code><span>{E(e["note"])}</span></li>' for e in t["exact"])
        boxes.append(f'<div class="cs-box cs-exact"><h3>Exact names</h3><ul>{exact}</ul></div>')
        body.append(f'<section class="cs-task cs-block" id="t-{slug[5:]}">{head}'
                    f'<div class="cs-grid">{"".join(boxes)}</div></section>')
    n_items = sum(len(t["concepts"]) for s2, t in CONCEPTS["tasks"].items() if s2.startswith(f"task-{d}-"))
    tools = ' <button class="cs-print" type="button">Print / save as PDF</button>'
    src = f"content/concepts.json · {n_items} exam-guide items, each in our own words, linked to the page that teaches it"
    return _doc_shell(p, pages, config, ver, nav, "cheat", src, E(dom["summary"]), toc.items, "".join(body), tools)


def final_html(p: dict, pages: list[dict], nav: str, config: dict, ver: str) -> str:
    """The Final Cheat Sheet (final_sheet.py) in the frame the cheat sheets share, with their Print button."""
    src, lead, toc, body = final_sheet.render(p, CONCEPTS, DOMAINS, ASSESS_QUOTA, live_page, code_href)
    tools = ' <button class="cs-print" type="button">Print / save as PDF</button>'
    return _doc_shell(p, pages, config, ver, nav, "cheat", src, lead, toc, body, tools)


def mindmap_html(p: dict, pages: list[dict], nav: str, config: dict, ver: str) -> str:
    """The whole site as one tree: the exam, its 5 domains, each task statement
    with its explainer flow (steps open the code that does them), its concepts,
    anti-patterns, decisions and cheat sheet, then the case studies."""
    by_slug = {q["slug"]: q for q in pages}
    every = next((j for j in JOURNEYS if j["all_choices"]), None)
    toc = _Toc()
    stats = {"steps": 0, "linked": 0, "tasks": 0}

    def flow(q: dict) -> str:
        out = []
        for w in q["workflows"]:
            linked = LINKED_STEPS.get(q["slug"], set())
            lanes = render_lanes(w["lanes"], linked, page=q["slug"], anti=ANTI_LANE)
            stats["steps"] += w["step_count"]
            stats["linked"] += len(linked)
            labelled = any(lane["label"] for lane in w["lanes"])
            out.append(
                f'<figure class="flow mm-flow{" has-labels" if labelled else ""}" aria-label="Flow: {A(w["title"])}">'
                f'<figcaption class="flow-head"><span>{E(w["title"])}</span>'
                '<button class="flow-replay" type="button">Replay ▶</button></figcaption>'
                f'<div class="flow-lanes">{"".join(lanes)}</div></figure>'
            )
        return "".join(out)

    def chips(slug: str, d: int | None) -> str:
        bits = []
        for c in decisions_for(slug):
            href = f'{every["slug"]}.html#d-{c["id"]}' if every else "#"
            bits.append(f'<a class="mm-chip mm-chip--decide" href="{href}">{E(c["question"])}</a>')
        if d:
            bits.append(f'<a class="mm-chip mm-chip--sheet" href="cheatsheet-{d}.html#t-{slug[5:]}">Cheat sheet</a>')
        return f'<p class="mm-chips">{"".join(bits)}</p>' if bits else ""

    body = ['<div class="mm-root"><b>Claude Certified Architect: Foundations</b>'
            f'<span>{len(DOMAINS)} domains · {sum(1 for q in pages if q["slug"].startswith("task-"))} task '
            f'statements · {sum(1 for q in pages if q["slug"].startswith("scenario-"))} case studies</span></div>']
    for d, name in DOMAINS.items():
        dom = CONCEPTS["domains"].get(d, {"summary": ""})
        dhead = toc.h(f"Domain {d}: {name}", 1, cls="doc-h mm-dom-h",
                      inner=f'<span class="mm-dnum">D{d}</span>{E(name)}')
        tasks = []
        for q in pages:
            if not (q["slug"].startswith(f"task-{d}-") and is_content(q)):
                continue
            stats["tasks"] += 1
            t = CONCEPTS["tasks"].get(q["slug"], {"concepts": [], "antipatterns": []})
            head = toc.h(f'{task_num(q["slug"])} {q["title"]}', 2, tag="h3", cls="doc-h mm-task-h",
                         inner=f'<a href="{q["slug"]}.html"><span class="mm-num">{E(task_num(q["slug"]))}</span>'
                               f'{E(q["title"])}</a>')
            concepts = "".join(
                f'<li><a href="{href_of(c["to"])}">{E(c["text"])}</a></li>' for c in t["concepts"])
            anti = "".join(
                f'<li><a href="{href_of(a["to"])}"><span class="mm-bad">{E(a["mistake"])}</span>'
                f'<span class="mm-fix">{E(a["fix"])}</span></a></li>' for a in t["antipatterns"])
            branches = ""
            if concepts or anti:
                branches = (
                    '<div class="mm-branches">'
                    + (f'<div class="mm-br mm-br--concepts"><h4>Concepts</h4><ul>{concepts}</ul></div>' if concepts else "")
                    + (f'<div class="mm-br mm-br--anti"><h4>Anti-patterns → fix</h4><ul>{anti}</ul></div>' if anti else "")
                    + "</div>"
                )
            tasks.append(f'<section class="mm-task mm-block" id="m-{q["slug"][5:]}">{head}{flow(q)}{branches}'
                         f'{chips(q["slug"], d)}</section>')
        body.append(f'<section class="mm-dom" style="--dc:var(--dom-{d})">{dhead}'
                    f'<p class="mm-sum">{E(dom["summary"])}</p><div class="mm-tasks">{"".join(tasks)}</div></section>')
    # Case studies: each scenario's flow, and the tasks its practice questions test.
    cases = []
    chead = toc.h("Case studies", 1, cls="doc-h mm-dom-h", inner='<span class="mm-dnum">S</span>Case studies')
    for q in pages:
        if not (q["slug"].startswith("scenario-") and is_content(q)):
            continue
        head = toc.h(f'{q["serial"]}: {q["title"]}', 2, tag="h3", cls="doc-h mm-task-h",
                     inner=f'<a href="{q["slug"]}.html"><span class="mm-num">{E(page_ref(q["slug"]))}</span>'
                           f'{E(q["title"])}</a>')
        tested = sorted(SCENARIO_TASKS.get(q["slug"], set()), key=lambda s2: [int(x) for x in s2[5:].split("-")])
        tchips = "".join(f'<a class="mm-chip" href="mindmap.html#m-{s2[5:]}">{E(task_num(s2))}</a>' for s2 in tested
                         if s2 in by_slug)
        tline = f'<p class="mm-chips"><span class="mm-chips-label">Tests tasks</span>{tchips}</p>' if tchips else ""
        cases.append(f'<section class="mm-task mm-block" id="m-{q["slug"]}">{head}{flow(q)}{tline}</section>')
    body.append(f'<section class="mm-dom mm-cases" style="--dc:var(--dom-s)">{chead}'
                '<p class="mm-sum">The six exam scenarios: each one\'s flow, and the task statements its '
                f'practice questions test.</p><div class="mm-tasks">{"".join(cases)}</div></section>')
    MINDMAP_STATS.update(stats)
    n_concepts = sum(len(t["concepts"]) for t in CONCEPTS["tasks"].values())
    n_anti = sum(len(t["antipatterns"]) for t in CONCEPTS["tasks"].values())
    lead = (f"Every domain, task statement and case study on one map, top to bottom. Each task shows its flow "
            f"(click a step to see it in the code), its concepts and its anti-patterns: {stats['steps']} steps, "
            f"{n_concepts} concepts, {n_anti} anti-patterns. Chips open its decisions and cheat sheet.")
    return _doc_shell(p, pages, config, ver, nav, "mindmap", "every content page, content/concepts.json and "
                      "content/journeys.json", E(lead), toc.items, f'<div class="mm">{"".join(body)}</div>')


MINDMAP_STATS: dict = {}
SCENARIO_TASKS: dict[str, set[str]] = {}  # scenario page -> task pages its assessment questions test


def main() -> int:
    """Build everything under site/ except the hand-written assets."""
    pages = collect()
    TASK_TITLES.update({p['slug']: p['title'] for p in pages if re.fullmatch(r'task-\d+-\d+', p['slug'])})
    # The course guide: each lecture's chosen parts go onto the task page that covers it.
    course = course_merge.load()
    cmap = course_merge.load_map()
    shown = course_merge.attachments(course, cmap)
    if shown.get(course_merge.EXTRAS):
        pages.append(course_merge.extras_page(len(pages) + 1, COURSE_GROUP))
    # The course's topic checklist and a finder for every lecture, then the exam box on the home page.
    pages += course_merge.reference_pages(course, cmap, len(pages) + 1, COURSE_GROUP)
    global COURSE_BOX
    COURSE_BOX = course_merge.exam_box(course, lambda n: DOMAIN_CODE[n]["href"] if n in DOMAIN_CODE else "")
    course_warn = course_merge.check(course, cmap, {p["slug"] for p in pages})
    for p in pages:
        p["course"] = shown.get(p["slug"], [])
        p["search"] = " ".join(f'{lec["ref"]} {lec["title"]}' for lec in p["course"])
    # Practice assessments: a page each once written, listed after Task 5.6.
    forms, assess_warn, assess_stats = load_assessments(pages, {p["slug"]: find_mcqs(p["blocks"]) for p in pages})
    assess_warn += [f'{f["slug"]}: {it["ref"]} source {it["source"]!r} is not a file of a case-studies or domain page (live-domain1#/path)'
                    for f in forms for it in f["items"]
                    if it.get("source") and not (source_label(it) != it["label"] and live_page(it["source"].split("#")[0]))]
    pages += assessment_pages(forms, len(pages) + 1)
    # The Final Cheat Sheet: listed last, after the assessments (owner's choice, 25 Dec 2026).
    if CONCEPTS:
        pages.append(final_sheet.page(CONCEPTS, DOMAINS, course_merge._weights(course), len(pages) + 1))
    # Site-wide workflows: last, after the assessments.
    content_slugs = {p["slug"] for p in pages if is_content(p)}
    journey_warn = journey_warnings(JOURNEYS, CHOICES, content_slugs)
    pages += journey_pages(len(pages) + 1, pages)
    # Cheat sheets (one per domain) and the Mindmap: last.
    concept_warn, concept_stats = concept_warnings(
        CONCEPTS, content_slugs | LIVE_NAMES)
    scen = json.loads((HERE / "content" / "assessments" / "scenarios.json").read_text(encoding="utf-8"))["scenarios"]
    for p in pages:
        for it in p.get("items", []):
            page = scen.get(str(it["scenario"]), {}).get("page")
            if page:
                SCENARIO_TASKS.setdefault(page, set()).add("task-" + it["task"].replace(".", "-"))
    pages += extra_pages(len(pages) + 1)
    # The unlisted pages (workflows, cheat sheets, Mindmap, Course Guide) are published but go last; every page counts on from 1.
    pages = listed(pages) + [p for p in pages if p["group"] in UNLISTED]  # built, at their addresses, but not listed
    for i, p in enumerate(pages, 1):
        p["index"] = i
    config = ai_config(load_env())
    ver = asset_version()

    # Generated folders are rebuilt from scratch so a renamed or removed sheet
    # never leaves a stale page behind. site/assets is never touched.
    # The scenarios and task statements are not published as pages (owner's choice, 24 Dec 2026: no duplicates). Their
    # code pages hold the case studies, the developer steps and the course lectures, and every old address leads there.
    moved = {p["slug"]: code_href(p["slug"]).removeprefix("/CCAF/") for p in pages if code_href(p["slug"])}
    anchors = {(slug, lec["id"]): f'{moved[slug].split("#")[0]}#/{course_merge.sample_paths(lec)[0]}'
               for slug, lecs in shown.items() if slug in moved for lec in lecs}
    site = Site(SITE, {p["slug"]: p["title"] for p in pages}, item="task", case="scenario", legacy_task_dir="task",
                earlier=ASSESS_EARLIER, moved=moved, moved_anchors=anchors)
    site.reset()
    rewrite = site.rewrite

    # data/index.json: a lightweight listing of every page and where its files live.
    index_payload = [
        {
            "index": p["index"], "serial": p["serial"], "title": p["title"],
            "group": p["group"], "slug": p["slug"], "source": p["source"],
            "blocks": len(p["blocks"]),
            "href": site.path(p["slug"]),
            "aliases": site.aliases(p["slug"]),
            **({} if p["slug"] in moved else {"data": f'data/pages/{p["slug"]}.json'}),
        }
        for p in pages
    ]
    (SITE / "data" / "index.json").write_text(
        json.dumps(index_payload, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    # data/pages/<slug>.json: the canonical full content of each page.
    for p in pages:
        if p["slug"] in moved:
            continue
        (SITE / "data" / "pages" / f'{p["slug"]}.json').write_text(
            rewrite(json.dumps(page_payload(p), indent=2, ensure_ascii=False)),
            encoding="utf-8",
        )

    page_nav = render_nav(pages, current="__none__")
    for p in pages:
        # Each page gets its own nav so its entry can be marked current.
        nav = render_nav(pages, current=p["slug"])
        render = {ASSESS_GROUP: assessment_html, JOURNEY_GROUP: journey_html, CHEAT_GROUP: cheat_html,
                  MINDMAP_GROUP: mindmap_html, final_sheet.GROUP: final_html}.get(p["group"], page_html)
        text = render(p, pages, nav, config, ver)
        if p["slug"] not in moved:  # a moved page is still drawn: the questions and steps that others use are checked there
            site.write(site.file(p["slug"]), rewrite(text, p["slug"]))
    site.write(SITE / "index.html", rewrite(index_html(pages, render_nav(pages, None), ver)))
    print(f"redirects: {site.write_redirects()} (old addresses and section folders)")

    # Build report: block counts, explanation coverage, workflows, asset version.
    content = [p for p in pages if is_content(p)]
    blocks = sum(len(p["blocks"]) for p in content)
    kinds: dict[str, int] = {}
    for p in content:
        for b in p["blocks"]:
            kinds[b["kind"]] = kinds.get(b["kind"], 0) + 1
    n_assess = sum(1 for p in pages if p["group"] == ASSESS_GROUP)
    n_flows = sum(1 for p in pages if p["group"] == JOURNEY_GROUP)
    n_cheat = sum(1 for p in pages if p["group"] == CHEAT_GROUP)
    print(f"pages: {len(content)}" + (f" + {n_assess} practice assessments" if n_assess else "")
          + (f" + {n_flows} workflows" if n_flows else "") + (f" + {n_cheat} cheat sheets" if n_cheat else "")
          + (" + mindmap" if any(p["group"] == MINDMAP_GROUP for p in pages) else ""))
    for p in pages:
        if p["group"] == final_sheet.GROUP:
            print(f'final cheat sheet: {p["meta"]}')
    print(f"blocks: {blocks}  {kinds}")
    s = NOTE_STATS
    print(
        f"explanations: {s.get('annotated', 0)}/{s.get('blocks', 0)} code blocks annotated, "
        f"{len(s.get('missing', []))} missing, {len(s.get('stale', []))} stale, "
        f"{s.get('uncovered', 0)} uncovered lines, {s.get('bad', 0)} bad notes"
    )
    for h in s.get("stale", [])[:10]:
        print(f"  stale annotation (code changed?): {h}")
    flows = sum(1 for p in content if p["workflows"])
    print(
        f"explainers: {len(WORKFLOWS)} specs, on {flows}/{len(content)} pages; "
        f"{STEP_STATS['linked']}/{STEP_STATS['steps']} flow steps linked to code"
    )
    for w in workflow_warnings(WORKFLOWS):
        print(f"  explainer warning: {w}")
    for b in STEP_STATS["bad"]:
        print(f"  step marker out of range: {b}")
    ms = MCQ_STATS
    print(
        f"mcq cards: {ms['standard'] + ms['code'] + ms['verdict']} "
        f"(standard {ms['standard']}, inside code {ms['code']}, verdict {ms['verdict']}; "
        f"{ms['multi']} multiple response); "
        f"{ms['notes_dropped']} code notes on card-replaced lines not shown; "
        f"{ms['reasons']} option reasons, {ms['why_lines']} Why items, {ms['dropped']} labels replaced by panels; "
        f"scenario: {ms['setup']} case-study setups moved in, {ms['setup_ref']} shared; "
        f"{ms['all_reasons']} cards with a reason under every option, "
        f"{ms['correct_see_why']} correct options explained under Why"
    )
    bal = ms["balance"]
    ratios = bal.get("ratios", [])
    print(
        "mcq balance: answers "
        + " / ".join(f"{k} {v}" for k, v in sorted(bal.get("letters", {}).items()))
        + f"; correct option longest in {bal.get('longest', 0)}/{len(ratios)}"
        + f"; median length ratio {statistics.median(ratios or [0]):.2f}; giveaway words {bal.get('giveaways', 0)}"
    )
    multi = bal.get("multi")
    if multi:
        mr = multi.get("ratios", [])
        print(
            f"mcq balance, multiple response: {multi['cards']} cards ("
            + ", ".join(f"select {n}: {c}" for n, c in sorted(multi["select"].items()))
            + "); correct letters "
            + " / ".join(f"{k} {v}" for k, v in sorted(multi["letters"].items()))
            + f"; correct options all longest in {multi.get('longest', 0)}/{len(mr)}"
            + f"; median length ratio {statistics.median(mr or [0]):.2f}"
        )
    for w in ms["warnings"]:
        print(f"  mcq warning: {w}")
    if forms:
        st = assess_stats
        print(
            f"assessments: {len(forms)} forms, {st['site'] + st['guide'] + st['new']} items written "
            f"({st['site']} site, {st['guide']} guide, {st['new']} new), {st['pending']} still to write; "
            f"repeats {st['repeats']}" + (f"; unused {st['unused']}" if "unused" in st else "")
        )
        for f in forms:
            if f["pending"]:
                print(f"  {f['slug']}: pending, {f['pending']} questions to write")
                continue
            ap = next(p for p in pages if p["slug"] == f["slug"])
            its = f["items"]
            dom, scn = Counter(it["domain"] for it in its), Counter(it["scenario"] for it in its)
            b = ap["balance"]
            r = b.get("ratios", [])
            print(
                f"  {f['slug']}: {len(its)} items; {len({it['task'] for it in its})} tasks; scenarios "
                + "/".join(f"{n}x{scn[n]}" for n in f["scenarios"])
                + "; " + " ".join(f"D{d} {dom[d]}" for d in ASSESS_QUOTA)
                + f"; {b.get('multi', {}).get('cards', 0)} multiple response; answers "
                + " / ".join(f"{k} {v}" for k, v in sorted(b.get("letters", {}).items()))
                + f"; longest {b.get('longest', 0)}/{len(r)}; median ratio {statistics.median(r or [0]):.2f}"
                + f"; giveaways {b.get('giveaways', 0)}"
            )
        for w in assess_warn + ASSESS_STATS["warnings"]:
            print(f"  assessment warning: {w}")
    if JOURNEYS:
        covered = {s["to"] for j in JOURNEYS for lane in j["lanes"] for s in lane["steps"]}
        covered |= {sl for j in JOURNEYS for sl in j["scenarios"]}
        covered |= {o["to"] for c in CHOICES.values() for o in c["options"]}
        slugs = {p["slug"] for p in content}
        print(
            f"workflows: {len(JOURNEYS)} pages, {JOURNEY_STATS['steps']} steps "
            f"({JOURNEY_STATS['linked']} linked to pages), {len(CHOICES)} decisions; "
            f"content pages covered {len(covered & slugs)}/{len(slugs)}"
        )
        trees = [c for c in CHOICES.values() if c["tree"]]
        for c in trees:
            for o in c["options"]:
                if o["at"] and (not o["at"].startswith("step-")
                                or int(o["at"][5:]) not in LINKED_STEPS.get(o["to"], set())):
                    journey_warn.append(f"{c['id']}: {o['name']!r} links to {o['to']}#{o['at']}, no marked step")
        for w in journey_warn:
            print(f"  workflow warning: {w}")
        print(
            f"decisions: {len(trees)}/{len(CHOICES)} trees, "
            f"{sum(1 for c in trees for o in c['options'] if o['ask'])} checks, "
            f"{sum(1 for c in CHOICES.values() for o in c['options'] if o['code'])} code examples"
        )
    if CONCEPTS:
        cs = concept_stats
        # A #step-n link must land on a note the code marks.
        for slug, t in CONCEPTS["tasks"].items():
            for x in t["concepts"] + t["antipatterns"]:
                page, _, frag = x["to"].partition("#")
                if live_page(page):
                    continue  # a file of a live project: build.py checks that it is there
                if frag and (not frag.startswith("step-") or int(frag[5:]) not in LINKED_STEPS.get(page, set())):
                    concept_warn.append(f"{slug}: link {x['to']!r} lands on no marked step")
        print(
            f"concepts: {cs['tasks']} tasks, {cs['covered']}/{cs['items']} guide items covered "
            f"(k {cs['k']}, s {cs['s']}); anti-patterns {cs['antipatterns']}; exact names {cs['exact']}"
        )
        for w in concept_warn:
            print(f"  concept warning: {w}")
        ms2 = MINDMAP_STATS
        print(
            f"mindmap: {len(DOMAINS)} domains, {ms2.get('tasks', 0)} tasks, "
            f"{sum(1 for p in content if p['slug'].startswith('scenario-'))} scenarios, "
            f"{ms2.get('steps', 0)} steps ({ms2.get('linked', 0)} linked to code)"
        )
    n_shown = sum(len(v) for v in shown.values())
    print(
        f"course: {len(course['lectures'])} lectures; {n_shown} shown on {len(shown)} task pages, "
        f"{len(course['lectures']) - n_shown} left out (covered by the task page, or no study content)"
    )
    for w in course_warn:
        print(f"  {w}")
    print(f"assets: v{ver}")
    print(f"output: {SITE}")
    if config:
        print(
            f"WARNING: {config['provider']} key from .env baked into {len(pages)} pages "
            "- keep site/ private"
        )
    else:
        print("no .env key found - the AI panel will ask for one in the browser")
    assert page_nav
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
