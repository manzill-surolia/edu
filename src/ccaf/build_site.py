"""Generate the CCAF library's own pages: the home page and the practice assessments.

Pipeline: read every sheet of both workbooks -> parse it into blocks
(ccaf_parse) -> find their MCQ cards, which the practice assessments reuse
(ccaf_content) -> write site/data/*.json and render the home page and one page
per assessment. The scenarios and task statements have no page here: the menu
opens their code pages, which ../ccaf-live/build_live.py writes.

JSON under site/data is the source of truth for the pages written here.
"""

from __future__ import annotations

import hashlib
import html
import json
import re
import statistics
import sys
from collections import Counter
from pathlib import Path

from openpyxl import load_workbook

from ccaf_content import (
    ASSESS_QUOTA, DOMAINS, attach_notes, code_label, concept_warnings, find_mcqs, load_assessments,
    load_concepts, load_workflows, mcq_balance, mcq_warnings, slugify, workflow_warnings,
)
from ccaf_parse import BOX_DRAWING, comment_spans, lead_lines, mine_meta, parse_sheet

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))  # src/, for the shared URL rules
from sitekit import Site, name_slug, published  # noqa: E402
import associate  # noqa: E402  (the Associate exam's practice assessments)
import course_merge  # noqa: E402  (the course guide: the home page's domain weights)
import final_sheet  # noqa: E402  (the Final Cheat Sheet, last in the menu)

# Paths are resolved from this file, so the script works from any directory.
HERE = Path(__file__).parent
SITE = HERE / "site"
# The two source workbooks, in the order their pages are read (xlsx_to_pdf.py keeps a copy).
BOOKS = ["CCAF Cases.xlsx", "CCAF Tasks.xlsx"]
NOTE_STATS: dict = {}  # annotation coverage, filled by collect() and printed by main()
WORKFLOWS = load_workflows()  # content/workflows.json: checked here, drawn by xlsx_to_pdf.py in the PDFs
# The workbook's MCQ cards, by style (and how many are multiple response), plus
# detector warnings and answer-tell counts (mcq_balance) (filled by mcq_report).
MCQ_STATS: dict = {"standard": 0, "code": 0, "verdict": 0, "multi": 0, "warnings": [], "balance": {}}
# The practice assessments' answer-tell warnings, kept apart so the "mcq cards"
# line counts only the workbook's own cards.
ASSESS_WARNINGS: list[str] = []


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
    explanations attached to code blocks.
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
            })
    # Scenarios first (sort key starts with 0), then Tasks by major.minor.
    pages.sort(key=lambda p: p["sort"])
    for i, p in enumerate(pages, 1):
        p["index"] = i  # 1-based position, used by the pager and "N of M"
    return pages


# ---------------------------------------------------------------- rendering

E = lambda s: html.escape(s, quote=False)  # noqa: E731
A = lambda s: html.escape(s, quote=True)  # noqa: E731  (attribute values)

def heading_id(n: int) -> str:
    """Anchor id of the n-th heading on a page (h1, h2, ...)."""
    return f"h{n}"


def heading_text(line: str) -> str:
    """Drop the markdown bold markers some headings were pasted with."""
    return line.replace("**", "").strip()


def render_block(b: dict) -> str:
    """One prose, code or table block of an MCQ card's setup or Why panel."""
    kind = b["kind"]
    if kind == "prose":
        # Rows that sat together in the sheet stay one paragraph, one line each.
        return "<p>" + "<br>".join(E(ln) for ln in b["lines"]) + "</p>"
    if kind == "code":
        return render_code(b)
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


def render_code(b: dict) -> str:
    """One code block: a strip with the file name,
    language and buttons on top; code white, comments and explanations blue.

    Every source line is a `.ln` span numbered by `data-n`; an explanation is a
    `.note` span placed above the line(s) it covers (`data-from`/`data-to`),
    indented like its first line. The block summary opens the block.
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
            before.setdefault(it["from"], []).append(
                f'<span class="note" data-from="{it["from"]}" data-to="{it["to"]}" '
                f'style="--ind:{indent}" title="Explains line {span}">{E(marker)} {E(it["text"])}</span>'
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


def mcq_code_head(b: dict, cut: int) -> dict | None:
    """Code block `b` without its MCQ tail (lines from `cut` on), or None if
    nothing is left. Trailing blank lines and "---" go too. Explanations of the
    removed lines are dropped (the card shows those options). The
    block's hash and annotation entry are unaffected: blocks stay as parsed."""
    lines = b["lines"][:cut]
    while lines and (not lines[-1].strip() or lines[-1].strip() == "---"):
        lines.pop()
    notes = b.get("notes")
    if notes:
        notes = {**notes, "items": [it for it in notes["items"] if it["to"] <= len(lines)]}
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


def render_mcq(m: dict, blocks: list[dict], heading, *, extra: dict | None = None) -> str:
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

    `extra`, used by the practice assessments, adds a `badge` (HTML) to the top bar, a `tag`
    (HTML, the scenario the question belongs to) above the title, a `src` line
    (HTML) to the result line and `attrs` ({name: value}) to the card.
    """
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
            b = mcq_code_head(b, m["context_cut"][ci])  # the question sentence moved to the Question panel
            if b is None:
                continue
        scenario.append(render_block(b))

    items = []
    for n, o in enumerate(m["options"]):
        ok = o["letter"] in answers
        why = "".join(f'<span class="mcq-why">{fmt(w)}</span>' for w in o["why"])
        if ok and not o["why"] and m["why"]:
            why = '<span class="mcq-why mcq-why--see">Explained under Why, below.</span>'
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
            why.append(render_block(blocks[v]))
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


def render_nav(pages: list[dict], current: str | None) -> str:
    """The left-rail index of all pages, grouped (Scenarios, one section per domain, …).

    `current` is the slug of the page being rendered (highlighted), or None for
    the index page, whose links point into pages/ instead of beside it. A scenario
    or a task statement opens its code page (code_href), whose back link names the
    entry here (#nav-task-5-1).
    """
    parts: list[str] = []
    last_group = None
    for p in pages:
        if p["group"] != last_group:
            # Pages arrive sorted, so a group change closes the previous section.
            if last_group is not None:
                parts.append("</ul></section>")
                parts.append(group_after(last_group, live_nav))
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
    parts.append(group_after(last_group, live_nav))
    return "".join(parts)


# The page skeleton shared by every page and the index. It is a str.format
# template: {title}, {brand}, {root}, {nav}, {main}, {data}... are filled in, so literal
# braces (the inline theme script) are doubled. The inline script sets the theme
# before first paint so a dark-mode reader never sees a white flash.
BRAND = "CCAF-Architect"  # the library's name on its pages; the Associate exam's pages show associate.BRAND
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
    <span class="brand-mark">{brand}</span>
    <span class="brand-sub">Task &amp; Course Library</span>
  </a>
  <a class="home-link" href="/Climb-to-be-certified/" title="Back to the Climb to be certified home page">\u2190 <span class="home-long">Climb to be certified</span><span class="home-short">Home</span></a>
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
PAGE_KEYS = ("index", "serial", "title", "group", "slug", "source", "blocks")


def render_pager(p: dict, pages: list[dict]) -> str:
    """Previous/next links at the foot of a page (also driven by ←/→ in app.js);
    an empty <span> keeps the grid columns in place at either end."""
    # p["index"] is 1-based, so pages[index - 2] is the previous page and pages[index] the next one.
    prev_p = pages[p["index"] - 2] if p["index"] > 1 else None
    next_p = pages[p["index"]] if p["index"] < len(pages) else None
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


def index_html(pages: list[dict], nav: str, ver: str) -> str:
    """The home page: one card per page, grouped."""
    cards = []
    last_group = None
    for p in pages:
        if p["group"] != last_group:
            if last_group is not None:
                cards.append("</div></section>")
                cards.append(group_after(last_group, live_cards))
            cards.append(
                f'<section class="group"><h2 class="group-title">{E(p["group"])}'
                f'<span class="group-count">{sum(1 for q in pages if q["group"] == p["group"])}</span>'
                f'</h2><div class="card-grid">'
            )
            last_group = p["group"]
        # The card's footer says what the page holds: an assessment's questions, a code page's Run and download.
        bits = []
        if p["group"] == ASSESS_GROUP:
            n_tasks = len({it["task"] for it in p["items"]})
            bits.append(f'{len(p["items"])} questions \u00b7 {n_tasks} tasks \u00b7 {len(p["form"]["scenarios"])} scenarios')
        elif p["group"] == final_sheet.GROUP:
            bits.append(p["meta"])
        elif p["group"] == associate.GROUP:
            bits.append(f'{len(p["items"])} questions \u00b7 {len({it["skill"] for it in p["items"]})} skills \u00b7 '
                        f'{len({it["domain"] for it in p["items"]})} domains')
        if code_href(p["slug"]):
            bits = ["runs in the browser", "download the code"]
        cards.append(
            f'<a class="card" href="{code_href(p["slug"]) or "pages/" + p["slug"] + ".html"}">'
            f'<span class="card-serial">{E(p["serial"])}</span>'
            f'<span class="card-title">{E(p["title"])}</span>'
            f'<span class="card-meta">{" \u00b7 ".join(bits) or "text only"}</span></a>'
        )
    cards.append("</div></section>")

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
    n_associate = sum(1 for p in pages if p["group"] == associate.GROUP)
    if n_associate:
        practice += f" For the Associate exam (CCAO-F) there are {n_associate} practice assessments of its own."
    main = f"""<div class="home">
  <header class="hero">
    <p class="eyebrow">Claude Certified Architect \u2014 Foundations</p>
    <h1>Scenarios, task statements &amp; exercises</h1>
    <p class="lede">The whole syllabus as code you can run, laid out like the exam guide.{practice}</p>
    <div class="hero-actions">
      <a class="btn primary" href="pages/{pages[0]["slug"]}.html">Start at {E(pages[0]["serial"])}</a>
    </div>
    {COURSE_BOX}
  </header>
  {"".join(cards)}
</div>"""

    return SHELL.format(
        title=f"{BRAND} \u2014 Task &amp; Course Library",
        brand=BRAND,
        desc=f"All {n_content} {BRAND} case studies and task statements.",
        root="",
        ver=ver,
        count=len(pages),
        ai_toggle="",
        nav=nav,
        main=main,
        aside=AI_PANEL,
        data="",
    )


# ---------------------------------------------------------------- practice assessments

ASSESS_GROUP = f"Practice Assessments · {BRAND}"
COURSE_BOX = ""  # "Exam at a glance" for the home page, set by main() from the course guide


def is_content(p: dict) -> bool:
    """A page parsed from a workbook sheet: a scenario or a task statement."""
    return p["group"] not in (ASSESS_GROUP, associate.GROUP, final_sheet.GROUP)


ASSESS_TITLE = "Practice exam: full syllabus"  # also the address: /CCAF/full-syllabus/assessment<N>
EXAM_PAGE = "https://anthropic-partners.skilljar.com/claude-certified-architect-foundations-certification"


def _item_blocks(it: dict, sc: dict | None = None) -> list[dict]:
    """One assessment question as plain blocks, for the page JSON and the AI
    context. `sc` is its scenario (an Associate question has none)."""
    m, blocks = it["m"], it["blocks"]
    out = [{"kind": "heading", "lines": [f'Question {it["k"]}: {m["title"]}' if m["title"] else f'Question {it["k"]}'], "rows": []}]
    if sc:
        out.append({"kind": "prose", "lines": [f'Scenario {sc["id"]}: {sc["title"]}'], "rows": []})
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


def _question(m: dict) -> dict:
    """The question itself, for the page JSON."""
    return {"title": m["title"], "stem": m["stem"], "select": len(m["answers"]) if len(m["answers"]) > 1 else 1,
            "options": [{"letter": o["letter"], "text": o["text"], "why": o["why"]} for o in m["options"]],
            "answers": m["answers"]}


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
                "kind": it["kind"], "ref": it["ref"], "source": source_label(it), **_question(m),
            })
        out.append({
            "index": first_index + len(out), "serial": f'Assessment {f["n"]}', "title": ASSESS_TITLE,
            "group": ASSESS_GROUP, "slug": f["slug"],
            "source": {"book": "content/assessments", "sheet": f'{f["slug"]}.json'},
            "blocks": blocks, "items": items, "form": f, "sort": (9, f["n"]),
        })
    return out


def associate_pages(blueprint: dict, forms: list[dict], first_index: int) -> list[dict]:
    """A page dict per Associate assessment (associate.py), numbered on from the Architect's."""
    return [{
        "index": first_index + i, "serial": f'Assessment {f["n"]}', "title": associate.TITLE,
        "group": associate.GROUP, "slug": f["slug"],
        "source": {"book": "content/associate", "sheet": f["sheet"]},
        "blocks": [b for it in f["items"] for b in _item_blocks(it)],
        "items": [{"n": it["k"], "domain": it["domain"], "skill": it["skill"], "kind": it["kind"], "ref": it["ref"],
                   **_question(it["m"])} for it in f["items"]],
        "form": f, "blueprint": blueprint, "sort": (10, f["n"]),
    } for i, f in enumerate(forms)]


SOURCE_KINDS = {"live-example": "Scenario", "live-domain": "Domain"}  # the code pages a question's `source` may name


def source_label(it: dict) -> str:
    """Where an assessment item comes from. A question about a file of a live project names the project and the
    file: "Domain 1 in code: hooks/normalize.py"."""
    m = re.fullmatch(r"(live-example|live-domain)(\d+)#/(.+)", it.get("source") or "")
    return f"{SOURCE_KINDS[m[1]]} {m[2]} in code: {m[3]}" if m else it["label"]


def headings():
    """A heading() for one page: each call gives the next h2 its anchor."""
    n = 0

    def heading(text: str, cls: str = "doc-h") -> str:
        nonlocal n
        n += 1
        return f'<h2 id="{heading_id(n)}" class="{cls}">{E(text)}</h2>'

    return heading


def sample_badge(n: int, title: str) -> str:
    return f'<span class="mcq-badge" title="{A(title)}">Official sample · Exam Guide Q{n}</span>'


def result_table(head: str, rows: list[tuple[str, str, int]]) -> str:
    """A results table that app.js fills in: rows are (key, label, how many questions), the key matching a card's
    domain ("d3") or scenario ("s3")."""
    body = "".join(
        f'<tr data-row="{key}"><th scope="row">{E(label)}</th><td>{n}</td>'
        f'<td data-v="answered">0</td><td data-v="correct">0</td><td data-v="pct">–</td></tr>'
        for key, label, n in rows
    )
    return (f'<div class="table-wrap"><table class="assess-table"><thead><tr><th>{head}</th><th>Items</th><th>Answered</th>'
            f'<th>Correct</th><th>Score</th></tr></thead><tbody>{body}</tbody></table></div>')


def assessment_shell(p: dict, pages: list[dict], nav: str, config: dict, ver: str, body: str, result_heading: str,
                     tables: str, note: str, exam_page: str, brand: str, desc: str) -> str:
    """An assessment page of either exam: the title, the score bar, the questions (`body`), then the results."""
    items = p["form"]["items"]
    total = len(items)
    result = (
        '<section class="assess-result" id="assess-result">'
        + result_heading
        + '<p class="assess-summary" data-v="summary">Answer a question to start your score.</p>'
        + tables
        + '<p class="assess-missed" data-v="missed"></p>'
        '<p class="assess-note">The real exam reports a scaled score from 100 to 1,000 and passes at 720. '
        f'This page shows the raw share of questions you got right on the first try. {note}'
        f'<a href="{exam_page}">Official exam page ↗</a></p>'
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
  <p class="eyebrow">{E(p["group"])} <span class="sep">/</span> {p["index"]} of {len(pages)}</p>
  <h1 class="doc-title"><span class="serial-chip">{E(p["serial"])}</span>{E(p["title"])}</h1>
  {bar}
  <div class="prose">{body}</div>
  {result}
  {render_pager(p, pages)}
</article>"""
    return SHELL.format(
        title=E(f'{p["serial"]}: Practice exam — {brand}'), brand=brand, desc=E(desc),
        root="", ver=ver, count=len(pages), ai_toggle=AI_TOGGLE, nav=nav, main=main,
        aside=AI_PANEL, data=page_data(p, config),
    )


def assessment_html(p: dict, pages: list[dict], nav: str, config: dict, ver: str) -> str:
    """An Architect practice assessment: the title, the score bar, then straight to Question 1.
    Each question has a tag naming its scenario; a results panel closes the page
    (app.js keeps the score)."""
    f = p["form"]
    items, scenarios = f["items"], f["scenarios"]
    total = len(items)
    heading = headings()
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
            badge = sample_badge(it["guide"], it["label"])
        link = f' <a href="{sc["page"]}.html">Scenario {sc["id"]} in code ↗</a>' if sc["page"] else ""
        tag = (f'<details class="mcq-scn"><summary>Scenario {sc["id"]} · {E(sc["title"])}</summary>'
               f'<p>{E(sc["intro"])}{link}</p></details>')
        where = f'<a href="{it["href"]}">{E(it["label"].split(", Question")[0])} in code ↗</a>' if it["href"] else E(it["label"])
        if it.get("source"):  # a question about code: its file in the live project
            where = f'<a href="{href_of(it["source"])}">{E(source_label(it))} ↗</a>'
        src = f'Domain {it["domain"]} · Task {E(it["task"])} · {where}'
        attrs = {"q": it["k"], "domain": it["domain"], "task": it["task"], "scenario": sc["id"], "kind": it["kind"]}
        body.append(render_mcq(m, it["blocks"], heading, extra={"badge": badge, "tag": tag, "src": src, "attrs": attrs}))
    bal: dict = {}
    ASSESS_WARNINGS.extend(mcq_balance(p["slug"], ms, bal, exempt))
    p["balance"] = bal

    # Results: filled in by app.js as questions are answered (rows keyed by data-row).
    dom_n = Counter(it["domain"] for it in items)
    scn_n = Counter(it["scenario"] for it in items)
    tables = result_table("Domain", [(f"d{d}", f"{d}. {name}", dom_n[d]) for d, name in DOMAINS.items()])
    tables += result_table("Scenario", [(f's{sc["id"]}', f'{sc["id"]}. {sc["title"]}', scn_n[sc["id"]])
                                        for sc in scenarios.values()])
    return assessment_shell(
        p, pages, nav, config, ver, "".join(body), heading("Your results"), tables, note="", exam_page=EXAM_PAGE,
        brand=BRAND, desc=f'{BRAND} practice assessment {f["n"]}: {total} questions on the full syllabus')


def associate_html(p: dict, pages: list[dict], nav: str, config: dict, ver: str) -> str:
    """An Associate practice assessment. Its exam has no fixed scenarios, so a question carries no tag, and
    the results are by domain only."""
    items, domains = p["form"]["items"], p["blueprint"]["domains"]
    total = len(items)
    heading = headings()
    body = []
    for it in items:
        d = domains[str(it["domain"])]
        badge = sample_badge(it["guide"], "Exam Guide, section 7") if it["kind"] == "guide" else ""
        src = E(f'Domain {it["domain"]}: {d["title"]} · {d["skills"][it["skill"]]}')
        attrs = {"q": it["k"], "domain": it["domain"], "skill": it["skill"], "kind": it["kind"]}
        body.append(render_mcq({**it["m"], "k": it["k"], "total": total}, it["blocks"], heading,
                               extra={"badge": badge, "src": src, "attrs": attrs}))
    per_domain = Counter(it["domain"] for it in items)
    tables = result_table("Domain", [(f"d{n}", f'{n}. {d["title"]}', per_domain[int(n)]) for n, d in domains.items()])
    return assessment_shell(
        p, pages, nav, config, ver, "".join(body), heading("Your results"), tables,
        note="In the real exam 10 of the 70 questions don't count, and it doesn't say which. ",
        exam_page=associate.EXAM_PAGE, brand=associate.BRAND,
        desc=f'{associate.BRAND} (CCAO-F) practice assessment {p["form"]["n"]}: {total} questions on the full syllabus')


# ---------------------------------------------------------------- live examples and exercises

# Runnable code pages built by src/ccaf-live/build_live.py (which also names their addresses, the same way): one per
# scenario, which the menu's Scenario entry opens (code_href); one per hands-on exercise, the Exercises group; and one
# per domain, whose task pages the menu's Task entries open.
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
DOMAIN_CODE = live_links("domains", "live-domain")  # a domain, one program per task statement
LIVE_KINDS = {"live-example": LIVE_EXAMPLES, "exercise": EXERCISES, "live-domain": DOMAIN_CODE}
LIVE_NAMES = {f"{label}{n}" for label, pages in LIVE_KINDS.items() for n in pages}  # what a content link may name


def live_page(name: str) -> dict | None:
    """The live project a content link names: live-example5, exercise2 or live-domain3."""
    m = re.fullmatch(r"(live-example|exercise|live-domain)(\d+)", name)
    return LIVE_KINDS[m[1]].get(int(m[2])) if m else None


TASK_TITLES: dict[str, str] = {}  # task slug -> its page title, filled by main() from the workbook (its address)


def code_href(slug: str) -> str | None:
    """The code page that the left menu and the home page open for a scenario or a task statement:
    the scenario's live example, one project that covers the scenario's whole text; and the task's own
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
    it is the scenario's own entry (one project per scenario, `code_href`)."""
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


def group_after(group: str, live) -> str:
    """The hand-made group that follows a generated one: the Exercises after the last domain's task statements."""
    return live() if group.startswith("Domain 5") else ""


def href_of(to: str) -> str:
    """A content link as a URL: "task-1-1" beside this page, or a file of a live project,
    "live-example5#/REVIEW.md" or "live-domain1#/hooks/normalize.py"."""
    page, _, frag = to.partition("#")
    if g := live_page(page):
        return f'{g["href"]}#{frag}'
    return f"{page}.html" + (f"#{frag}" if frag else "")


def mcq_report(pages: list[dict], cards: dict[str, list[dict]]) -> list[str]:
    """The workbook's own MCQ cards, which the practice assessments reuse: how many of each style, their warnings,
    and the answer tells (mcq_balance). Printed by main()."""
    ms = MCQ_STATS
    for p in pages:
        mcqs = cards[p["slug"]]
        for m in mcqs:
            ms[m["style"]] += 1
            ms["multi"] += len(m["answers"]) > 1
        ms["warnings"] += mcq_warnings(p["slug"], p["blocks"], mcqs) + mcq_balance(p["slug"], mcqs, ms["balance"])
    lines = [f"mcq cards: {ms['standard'] + ms['code'] + ms['verdict']} (standard {ms['standard']}, "
             f"inside code {ms['code']}, verdict {ms['verdict']}; {ms['multi']} multiple response)"]
    bal = ms["balance"]
    ratios = bal.get("ratios", [])
    lines.append(
        "mcq balance: answers "
        + " / ".join(f"{k} {v}" for k, v in sorted(bal.get("letters", {}).items()))
        + f"; correct option longest in {bal.get('longest', 0)}/{len(ratios)}"
        + f"; median length ratio {statistics.median(ratios or [0]):.2f}; giveaway words {bal.get('giveaways', 0)}"
    )
    multi = bal.get("multi")
    if multi:
        mr = multi.get("ratios", [])
        lines.append(
            f"mcq balance, multiple response: {multi['cards']} cards ("
            + ", ".join(f"select {n}: {c}" for n, c in sorted(multi["select"].items()))
            + "); correct letters "
            + " / ".join(f"{k} {v}" for k, v in sorted(multi["letters"].items()))
            + f"; correct options all longest in {multi.get('longest', 0)}/{len(mr)}"
            + f"; median length ratio {statistics.median(mr or [0]):.2f}"
        )
    return lines + [f"  mcq warning: {w}" for w in ms["warnings"]]


def assessment_report(forms: list[dict], pages: list[dict], stats: dict, warnings: list[str]) -> list[str]:
    """One line for all the practice assessments, one per form, then their warnings. Printed by main()."""
    if not forms:
        return []
    lines = [
        f"assessments: {len(forms)} forms, {stats['site'] + stats['guide'] + stats['new']} items written "
        f"({stats['site']} site, {stats['guide']} guide, {stats['new']} new), {stats['pending']} still to write; "
        f"repeats {stats['repeats']}" + (f"; unused {stats['unused']}" if "unused" in stats else "")
    ]
    for f in forms:
        if f["pending"]:
            lines.append(f"  {f['slug']}: pending, {f['pending']} questions to write")
            continue
        b = next(p for p in pages if p["slug"] == f["slug"])["balance"]
        its = f["items"]
        dom, scn = Counter(it["domain"] for it in its), Counter(it["scenario"] for it in its)
        r = b.get("ratios", [])
        lines.append(
            f"  {f['slug']}: {len(its)} items; {len({it['task'] for it in its})} tasks; scenarios "
            + "/".join(f"{n}x{scn[n]}" for n in f["scenarios"])
            + "; " + " ".join(f"D{d} {dom[d]}" for d in ASSESS_QUOTA)
            + f"; {b.get('multi', {}).get('cards', 0)} multiple response; answers "
            + " / ".join(f"{k} {v}" for k, v in sorted(b.get("letters", {}).items()))
            + f"; longest {b.get('longest', 0)}/{len(r)}; median ratio {statistics.median(r or [0]):.2f}"
            + f"; giveaways {b.get('giveaways', 0)}"
        )
    return lines + [f"  assessment warning: {w}" for w in warnings + ASSESS_WARNINGS]


def concept_report(content_slugs: set[str]) -> list[str]:
    """content/concepts.json, the final cheat sheet's data: every exam-guide item covered, every link a real page."""
    warnings, cs = concept_warnings(load_concepts(), content_slugs | LIVE_NAMES)
    if not cs["tasks"]:
        return []
    return [f"concepts: {cs['tasks']} tasks, {cs['covered']}/{cs['items']} guide items covered "
            f"(k {cs['k']}, s {cs['s']}); anti-patterns {cs['antipatterns']}; exact names {cs['exact']}"] + [
        f"  concept warning: {w}" for w in warnings]


def final_html(p: dict, pages: list[dict], nav: str, config: dict, ver: str) -> str:
    """The Final Cheat Sheet (final_sheet.py) in the site frame, with its Print button."""
    src, lead, toc, body = final_sheet.render(p, load_concepts(), DOMAINS, ASSESS_QUOTA, live_page, code_href)
    tools = ' <button class="cs-print" type="button">Print / save as PDF</button>'
    toc_html = f'<details class="toc" open><summary>On this page</summary>{render_toc(toc)}</details>'
    main = f"""<article class="doc cheat">
  <p class="eyebrow">{E(p["group"])} <span class="sep">/</span> {p["index"]} of {len(pages)}</p>
  <h1 class="doc-title"><span class="serial-chip">{E(p["serial"])}</span>{E(p["title"])}</h1>
  <p class="source">Source: {src}{tools}</p>
  <p class="journey-summary">{lead}</p>
  {toc_html}
  <div class="cheat-body">{body}</div>
  {render_pager(p, pages)}
</article>"""
    return SHELL.format(
        title=E(f'{p["serial"]}: {p["title"]} — {BRAND}'), brand=BRAND, desc=E(f'{BRAND} {p["serial"]}: {p["title"]}'),
        root="", ver=ver, count=len(pages), ai_toggle=AI_TOGGLE, nav=nav, main=main,
        aside=AI_PANEL, data=page_data(p, config),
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


def main() -> int:
    """Build everything under site/ except the hand-written assets."""
    pages = collect()
    TASK_TITLES.update({p['slug']: p['title'] for p in pages if re.fullmatch(r'task-\d+-\d+', p['slug'])})
    # The course guide gives the home page its domain weights; its lectures are on the code pages (build_live).
    course = course_merge.load()
    cmap = course_merge.load_map()
    shown = course_merge.attachments(course, cmap)
    global COURSE_BOX
    COURSE_BOX = course_merge.exam_box(course, lambda n: DOMAIN_CODE[n]["href"] if n in DOMAIN_CODE else "")
    course_warn = course_merge.check(course, cmap, {p["slug"] for p in pages})
    for p in pages:
        # The nav filter also finds a task by the titles of its course lectures.
        p["search"] = " ".join(f'{lec["ref"]} {lec["title"]}' for lec in shown.get(p["slug"], []))
    content_slugs = {p["slug"] for p in pages}
    cards = {p["slug"]: find_mcqs(p["blocks"]) for p in pages}
    # Practice assessments: a page each once written, listed after Task 5.6.
    forms, assess_warn, assess_stats = load_assessments(pages, cards)
    assess_warn += [f'{f["slug"]}: {it["ref"]} source {it["source"]!r} is not a file of a live example or domain page '
                    '(live-domain1#/path)'
                    for f in forms for it in f["items"]
                    if it.get("source") and not (source_label(it) != it["label"] and live_page(it["source"].split("#")[0]))]
    content = list(pages)
    pages += assessment_pages(forms, len(pages) + 1)
    blueprint, assoc_forms, assoc_warn = associate.load()
    pages += associate_pages(blueprint, assoc_forms, len(pages) + 1)
    # The Final Cheat Sheet: last in the menu, after the assessments.
    concepts = load_concepts()
    if concepts["tasks"]:
        pages.append(final_sheet.page(concepts, DOMAINS, course_merge._weights(course), len(pages) + 1))
    config = ai_config(load_env())
    ver = asset_version()

    # A scenario or task statement has no page of its own: links to it lead to its code page, which build_live writes.
    moved = {p["slug"]: code_href(p["slug"]).removeprefix("/CCAF/") for p in content if code_href(p["slug"])}
    homeless = [f"warning: {p['slug']} has no code page (src/ccaf-live), so the menu can't open it"
                for p in content if p["slug"] not in moved]
    # Generated folders are rebuilt from scratch so a renamed or removed sheet
    # never leaves a stale page behind. site/assets is never touched.
    site = Site(SITE, {p["slug"]: p["title"] for p in pages}, item="task", case="scenario", domains=DOMAINS, moved=moved)
    site.reset()
    rewrite = site.rewrite
    own = [p for p in pages if p["slug"] not in moved]  # the practice assessments

    # data/index.json: a lightweight listing of every page and where its files live.
    index_payload = [
        {
            "index": p["index"], "serial": p["serial"], "title": p["title"],
            "group": p["group"], "slug": p["slug"], "source": p["source"],
            "blocks": len(p["blocks"]),
            "href": site.path(p["slug"]),
            **({} if p["slug"] in moved else {"data": f'data/pages/{p["slug"]}.json'}),
        }
        for p in pages
    ]
    (SITE / "data" / "index.json").write_text(
        json.dumps(index_payload, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    renderers = {ASSESS_GROUP: assessment_html, associate.GROUP: associate_html, final_sheet.GROUP: final_html}
    for p in own:
        # data/pages/<slug>.json: the canonical full content of the page.
        site.write(SITE / "data" / "pages" / f'{p["slug"]}.json',
                   rewrite(json.dumps(page_payload(p), indent=2, ensure_ascii=False)))
        # Each page gets its own nav so its entry can be marked current.
        render = renderers[p["group"]]
        site.write(site.file(p["slug"]), rewrite(render(p, pages, render_nav(pages, p["slug"]), config, ver), p["slug"]))
    site.write(SITE / "index.html", rewrite(index_html(pages, render_nav(pages, None), ver)))
    print(f"folder indexes: {site.write_redirects()}")

    # Build report: block counts, explanation coverage, MCQ cards, assessments, concepts, asset version.
    n_assess = sum(1 for p in pages if p["group"] == ASSESS_GROUP)
    print(f"pages: {len(content)}" + (f" + {n_assess} practice assessments" if n_assess else "")
          + f" + {len(assoc_forms)} for the Associate exam")
    for p in pages:
        if p["group"] == final_sheet.GROUP:
            print(f'final cheat sheet: {p["meta"]}')
    kinds = Counter(b["kind"] for p in content for b in p["blocks"])
    print(f"blocks: {sum(kinds.values())}  {dict(kinds)}")
    s = NOTE_STATS
    print(
        f"explanations: {s.get('annotated', 0)}/{s.get('blocks', 0)} code blocks annotated, "
        f"{len(s.get('missing', []))} missing, {len(s.get('stale', []))} stale, "
        f"{s.get('uncovered', 0)} uncovered lines, {s.get('bad', 0)} bad notes"
    )
    for h in s.get("stale", [])[:10]:
        print(f"  stale annotation (code changed?): {h}")
    print(f"explainers: {len(WORKFLOWS)} specs")
    for w in workflow_warnings(WORKFLOWS):
        print(f"  explainer warning: {w}")
    report = (mcq_report(content, cards) + assessment_report(forms, pages, assess_stats, assess_warn)
              + associate.report(assoc_forms, assoc_warn) + concept_report(content_slugs) + homeless)
    print(*report, sep="\n")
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
            f"WARNING: {config['provider']} key from .env baked into {len(own) + 1} pages "
            "- keep site/ private"
        )
    else:
        print("no .env key found - the AI panel will ask for one in the browser")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
