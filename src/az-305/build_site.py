"""Generate the AZ-305 static site from the JSON content in content/.

Pipeline: load every page (az_content.load_pages) -> render one HTML page per
content page, practice assessment, workflow, cheat sheet and the Mindmap ->
write site/data/*.json beside them.

Each page also embeds its own JSON (#az-page), so the site works when opened
straight off disk, where browsers refuse to fetch() local JSON.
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

from az_content import (
    ASSESS_QUOTA, ASSESS_TOTAL, CASE_GROUP, DOMAIN_NAMES, DOMAIN_WEIGHTS, DOMAINS, EXAM, FOUND_GROUP, FOUNDATIONS,
    LANGS, STEP_MARK, TASKS, comment_spans, concept_warnings, journey_warnings, load_assessments, load_concepts,
    load_journeys, load_pages, mcq_balance, note_steps, slug_id, task_slug,
)

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))  # src/, for the shared URL rules
from sitekit import Site  # noqa: E402

HERE = Path(__file__).parent
SITE = HERE / "site"
JOURNEYS, CHOICES = load_journeys()
CONCEPTS = load_concepts()
LINKED_STEPS: dict[str, set[int]] = {}  # per content page, the flow steps its code marks (filled by page_html)
STEP_STATS: dict = {"linked": 0, "steps": 0, "bad": []}
MCQ_STATS: dict = {"cards": 0, "multi": 0, "reasons": 0, "why_lines": 0, "all_reasons": 0, "warnings": [],
                   "balance": {}}
ASSESS_STATS: dict = {k: ([] if k == "warnings" else {} if k == "balance" else 0) for k in MCQ_STATS}

ASSESS_GROUP = "Practice Assessments"
JOURNEY_GROUP = "Workflows"
CHEAT_GROUP = "Cheat Sheets"
MINDMAP_GROUP = "Mindmap"
DISCLAIMER = ("Unofficial study aid, written in our own words. Not affiliated with or endorsed by Microsoft. "
              "Azure changes often: check the linked Microsoft Learn pages for current limits and SKUs.")


def asset_version() -> str:
    """Content hash of the hand-written assets, so a rebuild busts browser caches."""
    h = hashlib.sha256()
    for name in ("app.css", "app.js"):
        h.update((SITE / "assets" / name).read_bytes())
    return h.hexdigest()[:10]


def load_env() -> dict[str, str]:
    """KEY=value pairs from an optional .env next to this script (never in CI)."""
    env: dict[str, str] = {}
    f = HERE / ".env"
    if not f.exists():
        return env
    for line in f.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        env[k.strip()] = v.strip().strip("\"'")
    return env


def ai_config(env: dict[str, str]) -> dict:
    """The AI panel config to bake into pages, or {} when no key is set. A
    site built with a key must stay private (CI refuses to publish one)."""
    key = env.get("GEMINI_API_KEY", "").strip()
    if not key:
        return {}
    return {"provider": "gemini", "model": env.get("GEMINI_MODEL", "").strip() or "gemini-2.5-flash", "key": key}


# ---------------------------------------------------------------- rendering helpers

E = lambda s: html.escape(s, quote=False)  # noqa: E731
A = lambda s: html.escape(s, quote=True)  # noqa: E731

INLINE = re.compile(r"`([^`]+)`|\*\*(.+?)\*\*|\[([^\]]+)\]\((https?://[^)\s]+)\)")


def fmt(s: str) -> str:
    """Escape text, keeping `code`, **bold** and [links](https://…)."""
    out, pos = [], 0
    for m in INLINE.finditer(s):
        out.append(E(s[pos:m.start()]))
        if m.group(1) is not None:
            out.append(f"<code>{E(m.group(1))}</code>")
        elif m.group(2) is not None:
            out.append(f"<b>{fmt(m.group(2))}</b>")
        else:
            out.append(f'<a href="{A(m.group(4))}" target="_blank" rel="noopener">{E(m.group(3))}</a>')
        pos = m.end()
    out.append(E(s[pos:]))
    return "".join(out)


def plain(s: str) -> str:
    """Text without the inline markers, for JSON and the AI context."""
    return INLINE.sub(lambda m: m.group(1) or m.group(2) or f"{m.group(3)} ({m.group(4)})", s)


def heading_id(n: int) -> str:
    return f"h{n}"


def is_content(p: dict) -> bool:
    """A page written in content/pages (not an assessment, workflow, cheat sheet or the Mindmap)."""
    return p["group"] not in (ASSESS_GROUP, JOURNEY_GROUP, CHEAT_GROUP, MINDMAP_GROUP)


def is_task(p: dict) -> bool:
    return is_content(p) and p["slug"].startswith("task-")


def page_ref(slug: str) -> str:
    """The short chip for a page: task-3-1 -> "3.1", scenario-2 -> "S2", found-4 -> "F.4"."""
    return slug_id(slug)


# ---------------------------------------------------------------- blocks

def render_blocks(blocks: list[dict], steps: dict, skill_ids: dict | None = None) -> tuple[str, list[dict]]:
    """A page's blocks as HTML, plus its "On this page" entries: headings at
    level 1, MCQ cards at level 2 under the heading before them. A heading
    tagged with a skill records its anchor in `skill_ids`."""
    total = sum(1 for b in blocks if b["kind"] == "mcq")
    out: list[str] = []
    toc: list[dict] = []
    hn = 0
    k = 0

    def heading(text: str, cls: str = "doc-h", level: int = 1) -> str:
        nonlocal hn
        hn += 1
        hid = heading_id(hn)
        toc.append({"id": hid, "text": plain(text), "level": level})
        return f'<h2 id="{hid}" class="{cls}">{fmt(text)}</h2>'

    for b in blocks:
        if b["kind"] == "heading":
            out.append(heading(b["lines"][0]))
            if b.get("skill") and skill_ids is not None:
                skill_ids.setdefault(b["skill"], heading_id(hn))
        elif b["kind"] == "mcq":
            k += 1
            m = {**b["mcq"], "k": k, "total": total}
            out.append(render_mcq(m, b["mblocks"], steps, lambda t, c="doc-h": heading(t, c, 2)))
            MCQ_STATS["cards"] += 1
        else:
            out.append(render_block(b, steps))
    return "\n".join(out), toc


CALLOUT = {"exam": "Exam tip", "tip": "Good to know", "warn": "Watch out"}


def render_block(b: dict, steps: dict) -> str:
    """One prose, list, callout, code or table block."""
    kind = b["kind"]
    if kind == "prose":
        return "".join(f"<p>{fmt(ln)}</p>" for ln in b["lines"])
    if kind == "list":
        tag = "ol" if b.get("ordered") else "ul"
        return f'<{tag} class="doc-list">' + "".join(f"<li>{fmt(ln)}</li>" for ln in b["lines"]) + f"</{tag}>"
    if kind == "callout":
        body = "".join(f"<p>{fmt(ln)}</p>" for ln in b["lines"])
        return f'<div class="callout callout--{b["tone"]}"><b class="callout-label">{CALLOUT[b["tone"]]}</b>{body}</div>'
    if kind == "code":
        return render_code(b, steps)
    if kind == "table":
        head, *body = b["rows"]
        th = "".join(f"<th>{fmt(c)}</th>" for c in head)
        trs = "".join("<tr>" + "".join(f"<td>{fmt(c)}</td>" for c in r) + "</tr>" for r in body)
        return f'<div class="table-wrap"><table><thead><tr>{th}</tr></thead><tbody>{trs}</tbody></table></div>'
    return f'<h3 class="mcq-sub">{fmt(b["lines"][0])}</h3>'


def note_html(marker: str, text: str) -> str:
    """An explanation after its comment marker, with a "Step n:" prefix in bold."""
    m = STEP_MARK.match(text)
    if not m:
        return f"{E(marker)} {fmt(text)}"
    return f'{E(marker)} <b class="note-step">{E(m.group(0).rstrip())}</b> {fmt(text[m.end():])}'


def render_code(b: dict, steps: dict) -> str:
    """One code block: a strip with the file name, language and buttons, then
    the lines (`.ln`), each explanation (`.note`) placed above the lines it
    covers. The first note on the page that marks flow step n gets the
    `#step-n` anchor the flow links to."""
    lines = b["lines"]
    lang = b.get("lang", "text")
    notes = b.get("notes")
    soft = not any(ln.startswith(("  ", "\t")) for ln in lines)
    cls = "code code--soft" if soft else "code"
    before: dict[int, list[str]] = {}
    marker = notes["marker"] if notes else "#"
    if notes:
        for it in notes["items"]:
            first = lines[it["from"] - 1]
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
        parts.append(f'<span class="note note--sum">{E(marker)} {fmt(notes["summary"])}</span>')
    for n, segs in enumerate(comment_spans(lines, lang), 1):
        parts.extend(before.get(n, []))
        parts.append(f'<span class="ln" data-n="{n}">'
                     + "".join(f'<span class="c">{E(t)}</span>' if c else E(t) for t, c in segs) + "</span>")
    tools = ['<button class="copy" type="button" aria-label="Copy code">Copy</button>']
    if notes:
        cls += " has-notes"
        tools.insert(0, '<button class="notes-toggle" type="button" aria-pressed="true">Notes</button>')
        if notes["items"]:
            tools.insert(0, '<button class="walk" type="button">▶ Walk through</button>')
    label = (f'<span class="code-file">{E(b["file"])}</span>' if b.get("file") else "") + \
        f'<span class="code-lang">{E(LANGS.get(lang, (lang, ""))[0])}</span>'
    return (f'<figure class="{cls}"><figcaption class="code-label">{label}'
            f'<span class="code-tools">{"".join(tools)}</span></figcaption>'
            f'<pre><code>{"".join(parts)}</code></pre></figure>')


# ---------------------------------------------------------------- MCQ cards

MCQ_STEPS = (("scenario", "Scenario"), ("question", "Question"), ("answer", "Your answer"), ("why", "Why"))


def and_list(items: list[str]) -> str:
    return items[0] if len(items) == 1 else ", ".join(items[:-1]) + " and " + items[-1]


def render_mcq(m: dict, blocks: list[dict], steps: dict, heading, *,
               stats: dict | None = None, extra: dict | None = None) -> str:
    """One multiple-choice question as a self-contained card: title, a 4-step
    tracker (Scenario → Question → Your answer → Why), then a panel per step.
    app.js hides the answer, the reasons and Why until a pick or Reveal. A
    multiple-response card (several answers) has toggles and a Check button.
    `extra` (practice assessments) adds a `src` line and `attrs` to the card."""
    stats = MCQ_STATS if stats is None else stats
    extra = extra or {}
    k, total = m["k"], m["total"]
    answers = m["answers"]
    multi = len(answers) > 1
    title = m["title"]
    head = heading(f"Question {k}: {title}" if title else f"Question {k}", "doc-h mcq-title")
    scenario = [render_block(blocks[ci], steps) for ci in m["setup"]]
    items = []
    for n, o in enumerate(m["options"]):
        ok = o["letter"] in answers
        why = "".join(f'<span class="mcq-why">{fmt(w)}</span>' for w in o["why"])
        items.append(
            f'<li class="mcq-opt{" is-correct" if ok else ""}" data-letter="{o["letter"]}" style="--i:{n}">'
            f'<button class="mcq-pick" type="button"><b class="mcq-letter">{o["letter"]}</b>'
            f'<span class="mcq-text">{fmt(o["text"])}</span>'
            f'<span class="mcq-mark" aria-hidden="true"></span></button>{why}</li>'
        )
    why = []
    for kind, v in m["why"]:
        if kind == "block":
            why.append(render_block(blocks[v], steps))
        else:
            cls = ' class="mcq-key"' if re.match(r"^\W*Key\s+(?:Principle|Takeaway|Point)", v, re.I) else ""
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
    submit = (f'<p class="mcq-submit"><button class="mcq-check" type="button" disabled>Check answers</button>'
              f'<span class="mcq-picked" aria-live="polite">0 of {len(answers)} picked</span></p>') if multi else ""

    def panel(key: str, label: str, body: str) -> str:
        return (f'<div class="mcq-panel mcq-panel--{key}" id="mcq-{k}-{key}" data-panel="{key}">'
                f'<p class="mcq-label">{label}</p>{body}</div>')

    stem = "<br>".join(fmt(ln) for ln in m["stem"])
    stats["reasons"] += sum(len(o["why"]) for o in m["options"])
    stats["why_lines"] += len(m["why"])
    stats["all_reasons"] += all(o["why"] for o in m["options"])
    stats["multi"] += multi
    cls = "mcq" + (" mcq--multi" if multi else "") + ("" if scenario else " no-scenario")
    attrs = f' data-select="{len(answers)}"' if multi else ""
    attrs += "".join(f' data-{a}="{A(str(v))}"' for a, v in extra.get("attrs", {}).items())
    src = f'<span class="mcq-src">{extra["src"]}</span>' if extra.get("src") else ""
    opts_label = f' aria-label="Select {len(answers)}"' if multi else ""
    return (
        f'<section class="{cls}" aria-label="Question {k} of {total}" '
        f'data-answer="{",".join(answers)}"{attrs} style="--n:{len(m["options"])}">'
        '<div class="mcq-top">'
        f'<span class="mcq-kicker">{"Multiple response" if multi else "Multiple choice"} '
        f'<span class="mcq-count">{k} of {total}</span></span>'
        + extra.get("badge", "") +
        f'<span class="mcq-hint">{f"Pick {len(answers)} answers" if multi else "Pick an answer"}</span>'
        '<button class="mcq-reveal" type="button">Reveal answer</button>'
        '<button class="mcq-again" type="button">Try again ↺</button></div>'
        f'{head}<ol class="mcq-track" aria-label="Steps">{track}</ol>'
        + (panel("scenario", "Scenario", "".join(scenario)) if scenario else "")
        + panel("question", "Question", f'<p class="mcq-q">{stem}</p>')
        + panel("answer", your,
                f'<ol class="mcq-opts"{opts_label}>{"".join(items)}</ol>{submit}'
                f'<p class="mcq-result" role="status" aria-live="polite"><span class="mcq-verdict"></span>'
                f'<span class="mcq-correct">{correct}</span>{src}</p>')
        + panel("why", "Why", "".join(why))
        + "</section>"
    )


def mcq_plain(m: dict, blocks: list[dict], k: int) -> list[dict]:
    """An MCQ as plain blocks, for the page JSON and the AI context."""
    out = [{"kind": "heading", "lines": [f'Question {k}: {m["title"]}'], "rows": []}]
    for ci in m["setup"]:
        b = blocks[ci]
        out.append({"kind": b["kind"], "lines": [plain(x) for x in b["lines"]], "rows": b["rows"]})
    out.append({"kind": "prose", "lines": [plain(x) for x in m["stem"]], "rows": []})
    out.append({"kind": "prose", "lines": [f'{o["letter"]}) {plain(o["text"])}' for o in m["options"]], "rows": []})
    out.append({"kind": "prose", "lines": [("Correct answers: " if len(m["answers"]) > 1 else "Correct answer: ")
                                           + ", ".join(m["answers"])], "rows": []})
    reasons = [f'{o["letter"]}: {plain(w)}' for o in m["options"] for w in o["why"]]
    reasons += [plain(v) for kind, v in m["why"] if kind == "text"]
    if reasons:
        out.append({"kind": "prose", "lines": reasons, "rows": []})
    return out


# ---------------------------------------------------------------- flows and decisions

def render_lanes(raw_lanes: list[dict], linked: set[int] | None = None, titles: dict[str, str] | None = None,
                 *, page: str = "", anti: re.Pattern | None = None) -> list[str]:
    """The lanes of a flow. A step with `to` opens that page; a step in
    `linked` opens its marked note (`#step-n`, or `<page>.html#step-n`)."""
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
                go = (f'<span class="flow-ref" aria-hidden="true">{E(page_ref(s["to"]))}</span>'
                      f'<a class="flow-go" href="{s["to"]}.html" title="Open {A(name)}" '
                      f'aria-label="Step {s["n"]}: {A(s["text"])}. Open {A(name)}"></a>')
            elif s["n"] in linked:
                go = (f'<a class="flow-go" href="{page + ".html" if page else ""}#step-{s["n"]}" '
                      f'title="Show step {s["n"]} in the code" '
                      f'aria-label="Step {s["n"]}: {A(s["text"])}. Show it in the code"></a>')
            else:
                go = ""
            sid = f' id="wf-{s["n"]}"' if s.get("to") else ""
            items.append(
                f'<li class="flow-step{" is-linked" if go else ""}"{sid} style="--i:{s["n"] - 1}">'
                f'<b class="flow-n">{s["n"]}</b><span class="flow-text">{E(s["text"])}</span>{go}'
                + ('<span class="flow-arrow" aria-hidden="true"></span>' if k < last_k else "") + "</li>"
            )
        first, last = lane["steps"][0]["n"], lane["steps"][-1]["n"]
        loop = (f'<span class="flow-loop" style="--i:{last}"><span>↺ back to {first}</span></span>'
                if lane["loop"] else "")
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
    """An explainer: Problem and "How it's solved" cards, then the flow."""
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
        f'<div class="ps-cell ps-problem"><h3>Problem</h3><p>{fmt(w["problem"])}</p></div>'
        f'<div class="ps-cell ps-solution"><h3>How it\'s solved</h3><p>{fmt(w["solution"])}</p></div>'
        "</div>"
        f'<figure class="{cls}" aria-label="Flow"><figcaption class="flow-head"><span>Flow</span>{hint}'
        '<button class="flow-replay" type="button">Replay ▶</button></figcaption>'
        f'<div class="flow-lanes">{"".join(lanes)}</div></figure></section>'
    )


def render_snippet(lines: list[str], lang: str, cls: str = "") -> str:
    """A short code example in the site's code style, without explanations."""
    body = "".join(f'<span class="ln" data-n="{n}">'
                   + "".join(f'<span class="c">{E(t)}</span>' if c else E(t) for t, c in segs) + "</span>"
                   for n, segs in enumerate(comment_spans(lines, lang), 1))
    return (f'<figure class="{f"code {cls}".strip()}"><figcaption class="code-label">'
            f'<span class="code-lang">{E(LANGS.get(lang, (lang, ""))[0])}</span><span class="code-tools">'
            '<button class="copy" type="button" aria-label="Copy code">Copy</button></span></figcaption>'
            f'<pre><code>{body}</code></pre></figure>')


def dom_label(d: int) -> str:
    return "Foundations" if d == 0 else f"Domain {d}"


def render_tree(c: dict, titles: dict[str, str], heading, *, mini: bool = False, here: str = "",
                full: str = "") -> str:
    """A decision as a yes/no ladder: checks asked in order, Yes goes to its
    answer (when it fits, a code example, the page that teaches it), No goes
    down; the last answer is the fallback. The trap closes it.

    `mini` is the cheat-sheet form: no code and no id (a decision can sit under
    several pages), answers that open `here` marked .is-here, and a link to the
    full tree (`full`) in the top bar."""
    opts = c["options"]
    rungs = []
    for k, o in enumerate(opts):
        name = titles.get(o["to"], o["to"])
        ref = name.split(":")[0]
        href = f'{o["to"]}.html' + (f'#{o["at"]}' if o["at"] else "")
        fallback = not o["ask"]
        check = ('<div class="tree-check tree-check--else"><span class="tree-ask">Otherwise</span></div>'
                 if fallback else
                 f'<div class="tree-check"><b class="tree-k">{k + 1}</b><span class="tree-ask">{fmt(o["ask"])}</span>'
                 '<span class="tree-walk" hidden><button type="button" data-go="yes">Yes</button>'
                 '<button type="button" data-go="no">No</button></span></div>')
        code = render_snippet(o["code"], o["lang"], "tree-code") if o["code"] and not mini else ""
        answer = (f'<div class="tree-ans{" is-here" if here and o["to"] == here else ""}"><a class="tree-name" href="{href}" title="Open {A(name)}">'
                  f'{E(o["name"])}</a><p class="tree-when">{fmt(o["when"])}</p>{code}'
                  f'<a class="tree-ref" href="{href}">{E(ref)}{" · step " + o["at"][5:] if o["at"] else ""} ↗</a></div>')
        yes = '<span class="tree-yes" aria-hidden="true"></span>'
        no = '<span class="tree-no" aria-hidden="true">No</span>' if k < len(opts) - 1 else ""
        rungs.append(f'<li class="tree-rung{" tree-rung--else" if fallback else ""}" style="--i:{k}">'
                     f'<div class="tree-left">{check}{no}</div>{yes}{answer}</li>')
    note = f'<p class="choice-note">{fmt(c["note"])}</p>' if c["note"] else ""
    n = len(opts)
    ident = "" if mini else f' id="d-{c["id"]}"'
    more = f'<a class="tree-full" href="{full}">Full tree with code ↗</a>' if full else ""
    return (
        f'<figure class="tree{" tree--mini" if mini else ""}"{ident} style="--n:{n}" '
        f'aria-label="Decision: {A(c["question"])}">'
        f'<div class="choice-top" style="--i:0"><span class="choice-kicker">Decide</span>'
        f'<span class="choice-dom">{dom_label(c["domain"])}</span>{more}'
        '<button class="tree-walk-btn" type="button" hidden aria-pressed="false">Walk it</button>'
        '<button class="flow-replay" type="button">Replay ▶</button></div>'
        + heading(c["question"])
        + f'<ol class="tree-rungs">{"".join(rungs)}</ol>'
        f'<p class="choice-trap tree-trap" style="--i:{n}"><b>Common trap</b> {fmt(c["trap"])}</p>{note}</figure>'
    )


def decision_blocks(c: dict) -> list[dict]:
    """A decision as plain blocks for the page JSON."""
    out: list[dict] = []
    for k, o in enumerate(c["options"]):
        lead = f'{k + 1}. {o["ask"]} Yes: ' if o["ask"] else "Otherwise: "
        out.append({"kind": "prose", "rows": [], "lines": [f'{lead}{o["name"]}: {plain(o["when"])} (see {o["to"]})']})
        if o["code"]:
            out.append({"kind": "code", "rows": [], "lines": list(o["code"])})
    out.append({"kind": "prose", "rows": [], "lines": [f'Common trap: {plain(c["trap"])}']})
    return out


# ---------------------------------------------------------------- page frame

def render_toc(toc: list[dict]) -> str:
    """Nest the flat toc list into the two-level "On this page" index."""
    groups: list[tuple[dict, list[dict]]] = []
    for t in toc:
        if t["level"] == 1 or not groups:
            groups.append((t, []))
        else:
            groups[-1][1].append(t)

    def link(t: dict) -> str:
        return f'<a href="#{t["id"]}" class="toc-link">{E(t["text"])}</a>'

    items = []
    for top, subs in groups:
        sub = "".join(f"<li>{link(s)}</li>" for s in subs)
        items.append(f"<li>{link(top)}" + (f'<ul class="toc-sub">{sub}</ul>' if sub else "") + "</li>")
    return f"<ul>{''.join(items)}</ul>"


def render_nav(pages: list[dict], current: str | None) -> str:
    """The left-rail index of every page, grouped. `current` is the page being
    rendered, or None for the home page (links then point into pages/)."""
    parts: list[str] = []
    last_group = None
    for p in pages:
        if p["group"] != last_group:
            if last_group is not None:
                parts.append("</ul></section>")
            parts.append(f'<section class="nav-group"><h3 class="nav-group-title">{E(p["group"])}</h3>'
                         '<ul class="nav-list">')
            last_group = p["group"]
        cls = " is-current" if p["slug"] == current else ""
        href = f'{p["slug"]}.html' if current else f'pages/{p["slug"]}.html'
        parts.append(f'<li><a class="nav-link{cls}" href="{href}" '
                     f'data-search="{A((p["serial"] + " " + p["title"]).lower())}">'
                     f'<span class="nav-serial">{E(p["serial"])}</span>'
                     f'<span class="nav-title">{E(p["title"])}</span></a></li>')
    parts.append("</ul></section>")
    return "".join(parts)


SHELL = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title}</title>
<meta name="description" content="{desc}">
<link rel="icon" href="data:image/svg+xml,<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 32 32'><rect width='32' height='32' rx='7' fill='%230369a1'/><text x='16' y='23' font-size='19' font-weight='700' fill='white' text-anchor='middle' font-family='system-ui,sans-serif'>A</text></svg>">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Inter:wght@400..700&family=JetBrains+Mono:wght@400..600&display=swap">
<link rel="stylesheet" href="{root}assets/app.css?v={ver}">
<script>document.documentElement.classList.add('js');try{{document.documentElement.dataset.theme=localStorage.getItem('az305-theme')||'dark'}}catch(e){{}}</script>
</head>
<body>
<header class="topbar">
  <button class="icon-btn nav-toggle" id="navToggle" aria-label="Toggle index" aria-expanded="false">
    <span class="bars"></span>
  </button>
  <a class="brand" href="{root}index.html">
    <span class="brand-mark">AZ-305</span>
    <span class="brand-sub">Azure Architect Design</span>
  </a>
  <a class="home-link" href="/" title="Back to the AI Education home page">\u2190 <span class="home-long">AI Education</span><span class="home-short">Home</span></a>
  <div class="spacer"></div>
  <label class="search-wrap">
    <input id="navFilter" type="search" placeholder="Filter {count} pages…" autocomplete="off">
  </label>
  {ai_toggle}
  <button class="icon-btn" id="themeToggle" aria-label="Toggle theme">
    <span class="sun">☀</span><span class="moon">◑</span>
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

AI_TOGGLE = ('<button class="icon-btn ai-toggle" id="aiToggle" aria-label="Ask about this page" '
             'aria-expanded="false">Ask</button>')

# Its <option> list must match the PROVIDERS table in app.js.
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
      <textarea id="aiInput" rows="3" placeholder="Ask a question about this page…"></textarea>
      <button type="submit" class="ai-btn primary" id="aiSend">Ask</button>
    </form>
  </div>

  <p class="ai-status" id="aiStatus"></p>
</div>"""


def render_pager(p: dict, pages: list[dict]) -> str:
    """Previous/next links at the foot of a page (also ←/→ in app.js)."""
    total = len(pages)
    prev_p = pages[p["index"] - 2] if p["index"] > 1 else None
    next_p = pages[p["index"]] if p["index"] < total else None
    pager = []
    for q, cls, label in ((prev_p, "prev", "Previous"), (next_p, "next", "Next")):
        if q:
            pager.append(f'<a class="pager-link {cls}" href="{q["slug"]}.html"><span class="pager-dir">{label}</span>'
                         f'<span class="pager-name">{E(q["serial"])} · {E(q["title"])}</span></a>')
        else:
            pager.append("<span></span>")
    return f'<nav class="pager">{"".join(pager)}</nav>'


def page_payload(p: dict) -> dict:
    """What site/data/pages/<slug>.json and the embedded #az-page hold: every
    block as plain text (an MCQ as its question, options, answer and reasons)."""
    blocks = []
    k = 0
    for b in p["blocks"]:
        if b["kind"] == "mcq":
            k += 1
            blocks.extend(mcq_plain(b["mcq"], b["mblocks"], k))
        else:
            blocks.append({"kind": b["kind"], "lines": [plain(x) for x in b["lines"]],
                           "rows": [[plain(c) for c in r] for r in b["rows"]]})
    out = {"index": p["index"], "serial": p["serial"], "title": p["title"], "group": p["group"],
           "slug": p["slug"], "source": p["source"], "blocks": blocks, "workflows": p["workflows"]}
    for key in ("objectives", "sources", "items"):
        if key in p:
            out[key] = p[key]
    return out


def page_data(p: dict, config: dict) -> str:
    """The page's own data, embedded for app.js. "</" is escaped so no text can end the tag."""
    payload = json.dumps(page_payload(p), ensure_ascii=False).replace("</", "<\\/")
    data = f'<script type="application/json" id="az-page">{payload}</script>'
    if config:
        cfg = json.dumps(config, ensure_ascii=False).replace("</", "<\\/")
        data += f'\n<script type="application/json" id="az-config">{cfg}</script>'
    return data


def shell(p: dict, pages: list[dict], nav: str, config: dict, ver: str, main: str, desc: str) -> str:
    return SHELL.format(title=E(f'{p["serial"]}: {p["title"]} — AZ-305'), desc=E(desc), root="", ver=ver,
                        count=len(pages), ai_toggle=AI_TOGGLE, nav=nav, main=main, aside=AI_PANEL,
                        data=page_data(p, config))


def render_fits(p: dict) -> str:
    """"Where this fits": the workflow steps, decisions, cheat sheet and Mindmap card for a content page."""
    slug = p["slug"]
    parts = []
    for j in JOURNEYS:
        if not j["lanes"]:
            continue
        steps = [s for lane in j["lanes"] for s in lane["steps"] if s.get("to") == slug]
        if not steps and slug not in j["scenarios"]:
            continue
        nums = ", ".join(f'<a href="{j["slug"]}.html#wf-{s["n"]}" title="{A(s["text"])}">{s["n"]}</a>' for s in steps)
        word = "step" if len(steps) == 1 else "steps"
        parts.append(f'<span class="fits-item"><a href="{j["slug"]}.html" title="{A(j["title"])}">Workflow {j["n"]}</a>'
                     + (f' <span class="fits-steps">{word} {nums}</span>' if steps else "") + "</span>")
    every = next((j for j in JOURNEYS if j["all_choices"]), None)
    decisions = [c for c in CHOICES.values() if any(o["to"] == slug for o in c["options"])]
    if every and decisions:
        links = " · ".join(f'<a href="{every["slug"]}.html#d-{c["id"]}">{E(c["question"])}</a>' for c in decisions)
        parts.append(f'<span class="fits-item fits-decide">Decide: {links}</span>')
    if CONCEPTS and slug in CONCEPTS["tasks"]:
        parts.append(f'<span class="fits-item"><a href="cheatsheet-{p["domain"]}.html#t-{slug}">Cheat sheet</a></span>')
    if CONCEPTS:
        parts.append(f'<span class="fits-item"><a href="mindmap.html#m-{slug}">Mindmap</a></span>')
    if not parts:
        return ""
    return f'<p class="fits"><span class="fits-label">Where this fits</span>{"".join(parts)}</p>'


def render_objectives(p: dict, skill_ids: dict) -> str:
    """The exam skills a task page covers (each links to its section), or a
    Foundations page's learning goals."""
    if not p["objectives"]:
        return ""
    task = p["id"] in TASKS
    items = []
    for k, o in enumerate(p["objectives"], 1):
        hid = skill_ids.get(k) if task else None
        text = f'<a href="#{hid}">{E(o)}</a>' if hid else E(o)
        items.append(f'<li><span class="obj-n">{p["id"]}.{k}</span>{text}</li>' if task else f"<li>{text}</li>")
    label = "Exam skills on this page" if task else "What you'll learn"
    return f'<section class="objectives"><h2 class="obj-h">{label}</h2><ul class="obj-list">{"".join(items)}</ul></section>'


def render_sources(p: dict) -> str:
    links = "".join(f'<li><a href="{A(s["url"])}" target="_blank" rel="noopener">{E(s["title"] or s["url"])}</a></li>'
                    for s in p["sources"])
    return (f'<section class="sources"><h2 class="obj-h">Microsoft Learn sources</h2><ul>{links}</ul>'
            f'<p class="disclaimer">{E(DISCLAIMER)}</p></section>')


def page_html(p: dict, pages: list[dict], nav: str, config: dict, ver: str) -> str:
    """The full HTML of one content page."""
    steps = {"count": sum(w["step_count"] for w in p["workflows"]), "linked": set(), "bad": []}
    MCQ_STATS["warnings"].extend(mcq_balance(p["slug"], p["mcqs"], MCQ_STATS["balance"]))
    skill_ids: dict = {}
    body, toc = render_blocks(p["blocks"], steps, skill_ids)
    SKILL_ANCHORS[p["slug"]] = {int(k): v for k, v in skill_ids.items()}
    flows = "".join(render_flow(w, steps["linked"]) for w in p["workflows"])
    STEP_STATS["steps"] += steps["count"]
    STEP_STATS["linked"] += len(steps["linked"])
    LINKED_STEPS[p["slug"]] = set(steps["linked"])
    STEP_STATS["bad"].extend(f'{p["slug"]}: {b}' for b in steps["bad"])
    toc_html = f'<details class="toc" open><summary>On this page</summary>{render_toc(toc)}</details>' if toc else ""
    if p["id"] in TASKS:
        d = p["domain"]
        src = f'Exam skills {E(p["id"])} · {E(DOMAIN_NAMES[d])} ({E(DOMAIN_WEIGHTS[d])} of the exam)'
    elif p["id"] in FOUNDATIONS:
        src = (f'AZ-305 prerequisites · <a href="{A(FOUNDATIONS[p["id"]]["module"])}" target="_blank" '
               f'rel="noopener">Microsoft Learn module ↗</a>')
    else:
        src = "Case study written for this site · used by the practice assessments"
    main = f"""<article class="doc">
  <p class="eyebrow">{E(p["group"])} <span class="sep">/</span> {p["index"]} of {len(pages)}</p>
  <h1 class="doc-title"><span class="serial-chip">{E(p["serial"])}</span>{E(p["title"])}</h1>
  <p class="source">{src}</p>
  {f'<p class="lede doc-lede">{fmt(p["summary"])}</p>' if p["summary"] else ""}
  {render_fits(p)}
  {render_objectives(p, skill_ids)}
  {toc_html}
  {flows}
  <div class="prose">{body}</div>
  {render_sources(p)}
  {render_pager(p, pages)}
</article>"""
    return shell(p, pages, nav, config, ver, main, f'{p["group"]} {p["serial"]}: {p["title"]}')


def index_html(pages: list[dict], nav: str, ver: str) -> str:
    """The home page: the exam at a glance, then one card per page, grouped."""
    cards = []
    last_group = None
    for p in pages:
        if p["group"] != last_group:
            if last_group is not None:
                cards.append("</div></section>")
            cards.append(f'<section class="group"><h2 class="group-title">{E(p["group"])}'
                         f'<span class="group-count">{sum(1 for q in pages if q["group"] == p["group"])}</span>'
                         '</h2><div class="card-grid">')
            last_group = p["group"]
        bits = []
        if p["group"] == ASSESS_GROUP:
            bits.append(f'{len(p["items"])} questions · 2 case studies')
        elif p["group"] == JOURNEY_GROUP:
            j = p["journey"]
            if j["step_count"]:
                bits.append(f'{j["step_count"]} steps')
            bits.append(f'{len(j["choices"])} decisions')
        elif p["group"] == CHEAT_GROUP:
            bits.append("printable one-pager")
        elif p["group"] == MINDMAP_GROUP:
            bits.append("every domain, page and case study")
        else:
            n_mcq = len(p["mcqs"])
            n_code = sum(1 for b in p["blocks"] if b["kind"] == "code")
            n_table = sum(1 for b in p["blocks"] if b["kind"] == "table")
            if n_mcq:
                bits.append(f"{n_mcq} questions")
            if n_table:
                bits.append(f"{n_table} table" + ("" if n_table == 1 else "s"))
            if n_code:
                bits.append(f"{n_code} code sample" + ("" if n_code == 1 else "s"))
        cards.append(f'<a class="card" href="pages/{p["slug"]}.html"><span class="card-serial">{E(p["serial"])}</span>'
                     f'<span class="card-title">{E(p["title"])}</span>'
                     f'<span class="card-meta">{" · ".join(bits) or "text only"}</span></a>')
    cards.append("</div></section>")
    content = [p for p in pages if is_content(p)]
    n_q = sum(len(p["mcqs"]) for p in content)
    n_assess = sum(1 for p in pages if p["group"] == ASSESS_GROUP)
    weights = "".join(f'<li><b>{E(DOMAIN_WEIGHTS[d])}</b> {E(DOMAIN_NAMES[d])}</li>' for d in DOMAINS)
    extra = []
    if n_assess:
        extra.append(f"{n_assess} timed practice exams")
    if any(p["group"] == JOURNEY_GROUP for p in pages):
        extra.append("decision trees for “which service when”")
    if any(p["group"] == CHEAT_GROUP for p in pages):
        extra.append("printable cheat sheets and a mindmap")
    more = (" Then " + ", ".join(extra) + ".") if extra else ""
    mm_btn = ('<a class="btn" href="pages/mindmap.html">See the whole map</a>'
              if any(p["group"] == MINDMAP_GROUP for p in pages) else "")
    first_task = next((p for p in content if p["slug"].startswith("task-")), content[0])
    main = f"""<div class="home">
  <header class="hero">
    <p class="eyebrow">{E(EXAM["code"])} — {E(EXAM["name"])}</p>
    <h1>Design Azure solutions, one exam skill at a time</h1>
    <p class="lede">{sum(1 for p in content if p["group"] == FOUND_GROUP)} Foundations pages from the prerequisites path,
    then a page for every skill group of the exam, {sum(1 for p in content if p["group"] == CASE_GROUP)} case studies
    and {n_q} practice questions with a reason under every option.{more}</p>
    <ul class="hero-weights">{weights}</ul>
    <div class="hero-actions">
      <a class="btn primary" href="pages/{content[0]["slug"]}.html">Start with Foundations</a>
      <a class="btn" href="pages/{first_task["slug"]}.html">Jump to the exam skills</a>
      {mm_btn}
    </div>
    <p class="disclaimer">{E(DISCLAIMER)} <a href="{A(EXAM["page"])}" target="_blank" rel="noopener">Official exam page ↗</a></p>
  </header>
  {"".join(cards)}
</div>"""
    return SHELL.format(title=f"{EXAM['code']} — Study Library", desc=f"Study library for {EXAM['code']}: {EXAM['name']}.",
                        root="", ver=ver, count=len(pages), ai_toggle="", nav=nav, main=main, aside=AI_PANEL, data="")


# ---------------------------------------------------------------- practice assessments

def assessment_pages(forms: list[dict], first_index: int) -> list[dict]:
    """A page dict per finished assessment."""
    out = []
    for f in forms:
        if f["pending"]:
            continue
        k = 0
        blocks: list[dict] = []
        items: list[dict] = []
        for sec in f["sections"]:
            blocks.append({"kind": "heading", "lines": [sec["title"]], "rows": []})
            blocks.append({"kind": "prose", "lines": [plain(sec["intro"])], "rows": []})
            for it in sec["items"]:
                k += 1
                it["k"] = k
                m = it["m"]
                blocks.extend(mcq_plain(m, it["blocks"], k))
                items.append({"n": k, "scenario": sec["scenario"], "domain": it["domain"], "task": it["task"],
                              "kind": it["kind"], "ref": it["ref"], "source": it["label"], "answers": m["answers"]})
        cases = [s["scenario"] for s in f["sections"] if s["scenario"]]
        out.append({
            "index": first_index + len(out), "serial": f'Assessment {f["n"]}',
            "title": "Practice exam · case studies " + " & ".join(cases), "group": ASSESS_GROUP, "slug": f["slug"],
            "source": {"book": "content/assessments", "sheet": f'{f["slug"]}.json'}, "blocks": blocks,
            "workflows": [], "items": items, "form": f, "sort": (9, f["n"]), "mcqs": [],
        })
    return out


def assessment_html(p: dict, pages: list[dict], nav: str, config: dict, ver: str) -> str:
    """A practice exam: the format, a score bar, two case-study sections and the
    general questions, then results per domain and per section (app.js scores)."""
    f = p["form"]
    total = sum(len(s["items"]) for s in f["sections"])
    steps = {"count": 0, "linked": set(), "bad": []}
    toc: list[dict] = []
    hn = 0

    def heading(text: str, cls: str = "doc-h", level: int = 2) -> str:
        nonlocal hn
        hn += 1
        hid = heading_id(hn)
        toc.append({"id": hid, "text": text, "level": level})
        return f'<h2 id="{hid}" class="{cls}">{E(text)}</h2>'

    body = []
    ms = []
    for sec in f["sections"]:
        link = (f' <a class="assess-scn-link" href="{sec["page"]}.html">Read the case study ↗</a>' if sec["page"] else "")
        label = f'Case study {sec["scenario"]}: {sec["title"]}' if sec["scenario"] else sec["title"]
        body.append(heading(label, "doc-h assess-scn", 1))
        body.append(f'<p class="assess-scn-intro">{fmt(sec["intro"])}{link}</p>')
        for it in sec["items"]:
            m = {**it["m"], "k": it["k"], "total": total}
            ms.append(m)
            where = f'<a href="{it["href"]}">{E(it["label"])} ↗</a>' if it["href"] else E(it["label"])
            tpage = task_slug(it["task"])
            src = f'Domain {it["domain"]} · <a href="{tpage}.html">Skills {E(it["task"])}</a> · {where}'
            attrs = {"q": it["k"], "domain": it["domain"], "task": it["task"], "scenario": sec["num"], "kind": it["kind"]}
            body.append(render_mcq(m, it["blocks"], steps, lambda t, c="doc-h": heading(t, c, 2),
                                   stats=ASSESS_STATS, extra={"src": src, "attrs": attrs}))
            ASSESS_STATS["cards"] += 1
    bal: dict = {}
    ASSESS_STATS["warnings"].extend(mcq_balance(p["slug"], ms, bal))
    p["balance"] = bal
    dom_n = Counter(it["domain"] for s in f["sections"] for it in s["items"])
    rows_d = "".join(
        f'<tr data-row="d{d}"><th scope="row">{d}. {E(name)}</th><td>{dom_n[d]}</td>'
        f'<td data-v="answered">0</td><td data-v="correct">0</td><td data-v="pct">–</td></tr>'
        for d, name in DOMAINS.items())
    rows_s = "".join(
        f'<tr data-row="s{s["num"]}"><th scope="row">{E(("Case study " + s["scenario"] + ": ") if s["scenario"] else "")}'
        f'{E(s["title"])}</th><td>{len(s["items"])}</td>'
        f'<td data-v="answered">0</td><td data-v="correct">0</td><td data-v="pct">–</td></tr>'
        for s in f["sections"])
    head = "<thead><tr><th>{}</th><th>Items</th><th>Answered</th><th>Correct</th><th>Score</th></tr></thead>"
    result = (
        '<section class="assess-result" id="assess-result">' + heading("Your results", "doc-h", 1)
        + '<p class="assess-summary" data-v="summary">Answer a question to start your score.</p>'
        f'<div class="table-wrap"><table class="assess-table">{head.format("Domain")}<tbody>{rows_d}</tbody></table></div>'
        f'<div class="table-wrap"><table class="assess-table">{head.format("Section")}<tbody>{rows_s}</tbody></table></div>'
        '<p class="assess-missed" data-v="missed"></p>'
        f'<p class="assess-note">The real exam reports a scaled score from 1 to 1,000 and passes at {EXAM["pass"]}. '
        'This page shows the raw share of questions you got right on the first try; aim for 80% or more.</p></section>'
    )
    blueprint = "".join(f"<li><b>{dom_n[d]}</b> {E(name)}</li>" for d, name in DOMAINS.items())
    kinds = Counter(it["kind"] for s in f["sections"] for it in s["items"])
    intro = (
        '<div class="assess-intro">'
        f'<p>{total} questions weighted by domain like the real exam: two case studies first, then standalone '
        'questions. Pick an answer to see whether it’s right, with a reason under every option. A question that says '
        '“Pick 2 answers” needs both picks, then Check. Only your first answer counts; Try again lets you retry '
        'without changing the score. Your answers are saved in this browser.</p>'
        f'<ul class="assess-blueprint">{blueprint}</ul>'
        f'<p>The real exam mixes case studies with standalone questions and passes at {EXAM["pass"]} on a scaled score. '
        f'The timer here counts against {EXAM["minutes"]} minutes. '
        f'<a href="{A(EXAM["page"])}" target="_blank" rel="noopener">Official exam page ↗</a></p></div>'
    )
    bar = (
        f'<div class="assess-bar" id="assessBar" data-total="{total}" role="status" aria-live="polite">'
        f'<span class="assess-stat"><b data-v="answered">0</b> of {total} answered</span>'
        '<span class="assess-stat"><b data-v="correct">0</b> correct <span class="assess-pct" data-v="pct"></span></span>'
        f'<span class="assess-stat assess-time" title="Time since your first answer"><b data-v="time">0:00</b> of {EXAM["minutes"]}:00</span>'
        '<a class="assess-jump" href="#assess-result">Results ↓</a>'
        '<button class="assess-reset" type="button">Reset</button></div>'
    )
    toc_html = f'<details class="toc"><summary>On this page</summary>{render_toc(toc)}</details>'
    src = f'{kinds["site"]} questions from this site · {kinds["new"]} written for this exam'
    main = f"""<article class="doc assess" data-assess="{p["slug"]}">
  <p class="eyebrow">{E(p["group"])} <span class="sep">/</span> {p["index"]} of {len(pages)}</p>
  <h1 class="doc-title"><span class="serial-chip">{E(p["serial"])}</span>{E(p["title"])}</h1>
  <p class="source">Source: {src}</p>
  {intro}
  {toc_html}
  {bar}
  <div class="prose">{"".join(body)}</div>
  {result}
  {render_pager(p, pages)}
</article>"""
    return shell(p, pages, nav, config, ver, main, f'AZ-305 practice assessment {f["n"]}: {total} questions')


# ---------------------------------------------------------------- site-wide workflows

JOURNEY_STATS: dict = {"steps": 0, "linked": 0}


def journey_pages(first_index: int) -> list[dict]:
    out = []
    for j in JOURNEYS:
        blocks: list[dict] = [{"kind": "prose", "lines": [plain(j["summary"])], "rows": []}]
        for cid in j["choices"]:
            c = CHOICES.get(cid)
            if c:
                blocks.append({"kind": "heading", "lines": [f'Decision: {c["question"]}'], "rows": []})
                blocks.extend(decision_blocks(c))
        flows = []
        if j["lanes"]:
            flows.append({"id": j["slug"], "title": j["title"], "problem": j["problem"], "solution": j["solution"],
                          "lanes": j["lanes"], "step_count": j["step_count"]})
        out.append({"index": first_index + len(out), "serial": f'Workflow {j["n"]}', "title": j["title"],
                    "group": JOURNEY_GROUP, "slug": j["slug"], "source": {"book": "content", "sheet": "journeys.json"},
                    "blocks": blocks, "workflows": flows, "journey": j, "sort": (10, j["n"]), "mcqs": []})
    return out


def journey_html(p: dict, pages: list[dict], nav: str, config: dict, ver: str) -> str:
    """A site-wide workflow: the flow (every step opens its page), its decision
    trees and the pages on its path. The last one lists every decision by domain."""
    j = p["journey"]
    titles = {q["slug"]: f'{q["serial"]}: {q["title"]}' for q in pages if is_content(q)}
    toc: list[dict] = []
    hn = 0

    def next_id(text: str, level: int) -> str:
        nonlocal hn
        hn += 1
        toc.append({"id": heading_id(hn), "text": text, "level": level})
        return heading_id(hn)

    def heading(text: str, level: int = 1, cls: str = "doc-h") -> str:
        return f'<h2 id="{next_id(text, level)}" class="{cls}">{E(text)}</h2>'

    def question(text: str) -> str:
        return f'<h3 id="{next_id(text, 2)}" class="doc-h choice-q" style="--i:0">{E(text)}</h3>'

    body = []
    if j["lanes"]:
        w = {"title": f'{len(j["lanes"])} stages, {j["step_count"]} steps', "problem": j["problem"],
             "solution": j["solution"], "lanes": j["lanes"], "title_id": next_id("The flow", 1)}
        body.append(render_flow(w, kicker="Workflow", title_cls="doc-h", titles=titles))
        JOURNEY_STATS["steps"] += j["step_count"]
        JOURNEY_STATS["linked"] += sum(1 for lane in j["lanes"] for s in lane["steps"] if s.get("to") in titles)
        body.append(heading("Decisions on this path"))
        body.append('<p class="journey-note">The choices you meet along this flow: walk each check in order, '
                    'take the first Yes. Each answer opens the page that teaches it.</p>')
        body.extend(render_tree(CHOICES[cid], titles, question) for cid in j["choices"] if cid in CHOICES)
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
            st = [u for u in uses[q["slug"]] if u.startswith("step")]
            bits = []
            if st:
                bits.append(("steps " if len(st) > 1 else "step ") + ", ".join(u[5:] for u in st))
            if "decisions" in uses[q["slug"]]:
                bits.append("decisions")
            cards.append(f'<a class="card" href="{q["slug"]}.html"><span class="card-serial">{E(q["serial"])}</span>'
                         f'<span class="card-title">{E(q["title"])}</span>'
                         f'<span class="card-meta">{" · ".join(bits) or "the worked case study"}</span></a>')
        body.append(heading("Pages on this path"))
        body.append(f'<div class="card-grid journey-pages">{"".join(cards)}</div>')
    else:
        body.append('<p class="journey-note">Every decision on the site, grouped by domain. Walk the checks in '
                    'order and take the first Yes; each answer opens the page that teaches it.</p>')
        for d in [0, *DOMAINS]:
            cs = [CHOICES[cid] for cid in j["choices"] if CHOICES.get(cid, {}).get("domain") == d]
            if cs:
                body.append(heading("Foundations" if d == 0 else f"Domain {d}: {DOMAINS[d]}"))
                body.extend(render_tree(c, titles, question) for c in cs)
    toc_html = f'<details class="toc" open><summary>On this page</summary>{render_toc(toc)}</details>'
    src = f'content/journeys.json · {len(j["choices"])} decisions'
    if j["lanes"]:
        src += f' · {j["step_count"]} steps, each linked to the page that teaches it'
    main = f"""<article class="doc journey" data-journey="{p["slug"]}">
  <p class="eyebrow">{E(p["group"])} <span class="sep">/</span> {p["index"]} of {len(pages)}</p>
  <h1 class="doc-title"><span class="serial-chip">{E(p["serial"])}</span>{E(p["title"])}</h1>
  <p class="source">Source: {src}</p>
  <p class="journey-summary">{fmt(j["summary"])}</p>
  {toc_html}
  <div class="journey-body">{"".join(body)}</div>
  {render_pager(p, pages)}
</article>"""
    return shell(p, pages, nav, config, ver, main, f'AZ-305 workflow {j["n"]}: {j["title"]}')


# ---------------------------------------------------------------- cheat sheets and the Mindmap

ANTI_LANE = re.compile(r"^(Before|Anti-pattern|Mistake)$", re.I)
MINDMAP_STATS: dict = {}
SCENARIO_TASKS: dict[str, set[str]] = {}


SKILL_ANCHORS: dict[str, dict] = {}


def href_of(to: str) -> str:
    """A page link; "task-2-1#s3" points at the heading tagged with skill 3."""
    page, _, frag = to.partition("#")
    if re.fullmatch(r"s\d+", frag):
        frag = SKILL_ANCHORS.get(page, {}).get(int(frag[1:]), "")
    return f"{page}.html" + (f"#{frag}" if frag else "")


def decisions_for(slug: str) -> list[dict]:
    return [c for c in CHOICES.values() if any(o["to"] == slug for o in c["options"])]


def domain_pages(pages: list[dict], d: int) -> list[dict]:
    return [q for q in pages if is_content(q) and q["group"] != CASE_GROUP and q["domain"] == d]


def extra_pages(first_index: int) -> list[dict]:
    """A cheat sheet for Foundations and for each domain, then the Mindmap."""
    if not CONCEPTS:
        return []
    out = []
    for d in [0, *DOMAINS]:
        name = "Foundations" if d == 0 else f"Domain {d}: {DOMAINS[d]}"
        dom = CONCEPTS["domains"].get(d, {"summary": "", "lastHour": []})
        blocks = [{"kind": "prose", "rows": [], "lines": [plain(dom["summary"])]},
                  {"kind": "heading", "rows": [], "lines": ["Last-hour review"]},
                  {"kind": "prose", "rows": [], "lines": [plain(x) for x in dom["lastHour"]]}]
        for slug, t in CONCEPTS["tasks"].items():
            if (d == 0) != slug.startswith("found-") or (d and not slug.startswith(f"task-{d}-")):
                continue
            blocks.append({"kind": "heading", "rows": [], "lines": [slug_id(slug)]})
            blocks.append({"kind": "prose", "rows": [], "lines": [plain(c["text"]) for c in t["concepts"]]})
            blocks.append({"kind": "table", "lines": [], "rows": [["Mistake", "Why it fails", "Fix"]] + [
                [plain(a["mistake"]), plain(a["why"]), plain(a["fix"])] for a in t["antipatterns"]]})
            blocks.append({"kind": "prose", "rows": [], "lines": [f'{e["name"]}: {plain(e["note"])}' for e in t["exact"]]})
        out.append({"index": first_index + len(out), "serial": "Cheat sheet " + ("F" if d == 0 else str(d)),
                    "title": name, "group": CHEAT_GROUP, "slug": f"cheatsheet-{d}", "domain": d,
                    "source": {"book": "content", "sheet": "concepts.json"}, "blocks": blocks, "workflows": [],
                    "sort": (11, d), "mcqs": []})
    out.append({"index": first_index + len(out), "serial": "Mindmap", "title": "The whole exam on one map",
                "group": MINDMAP_GROUP, "slug": "mindmap", "sort": (12, 0), "mcqs": [],
                "source": {"book": "content", "sheet": "every page"},
                "blocks": [{"kind": "prose", "rows": [], "lines": [f"{slug_id(s)}: " + "; ".join(plain(c["text"]) for c in t["concepts"])]}
                           for s, t in CONCEPTS["tasks"].items()],
                "workflows": []})
    return out


class _Toc:
    def __init__(self) -> None:
        self.items: list[dict] = []

    def h(self, text: str, level: int, tag: str = "h2", cls: str = "doc-h", inner: str | None = None) -> str:
        hid = heading_id(len(self.items) + 1)
        self.items.append({"id": hid, "text": text, "level": level})
        return f'<{tag} id="{hid}" class="{cls}">{inner if inner is not None else E(text)}</{tag}>'


def _doc_shell(p: dict, pages: list[dict], config: dict, ver: str, nav: str, cls: str, src: str,
               lead: str, toc: list[dict], body: str, tools: str = "") -> str:
    toc_html = f'<details class="toc" open><summary>On this page</summary>{render_toc(toc)}</details>'
    main = f"""<article class="doc {cls}">
  <p class="eyebrow">{E(p["group"])} <span class="sep">/</span> {p["index"]} of {len(pages)}</p>
  <h1 class="doc-title"><span class="serial-chip">{E(p["serial"])}</span>{E(p["title"])}</h1>
  <p class="source">Source: {src}{tools}</p>
  <p class="journey-summary">{lead}</p>
  {toc_html}
  <div class="{cls}-body">{body}</div>
  {render_pager(p, pages)}
</article>"""
    return shell(p, pages, nav, config, ver, main, f'AZ-305 {p["serial"]}: {p["title"]}')


def cheat_html(p: dict, pages: list[dict], nav: str, config: dict, ver: str) -> str:
    """A printable cheat sheet: the last-hour review, then per page what to
    know, its decisions as compact yes/no trees (each ending in its trap),
    anti-patterns with fixes and exact names."""
    d = p["domain"]
    every = next((j for j in JOURNEYS if j["all_choices"]), None)
    toc = _Toc()
    dom = CONCEPTS["domains"].get(d, {"summary": "", "lastHour": []})
    body = ['<section class="cs-last cs-block">' + toc.h("Last-hour review", 1)
            + "<ol>" + "".join(f"<li>{fmt(x)}</li>" for x in dom["lastHour"]) + "</ol></section>"]
    n_items = 0
    serials = {q["slug"]: f'{q["serial"]}: {q["title"]}' for q in pages if is_content(q)}
    for q in domain_pages(pages, d):
        t = CONCEPTS["tasks"].get(q["slug"])
        if not t:
            continue
        n_items += len(t["concepts"])
        num = q["id"]
        head = toc.h(f'{num}: {q["title"]}', 1, cls="doc-h cs-h",
                     inner=f'<a href="{q["slug"]}.html"><span class="cs-num">{E(num)}</span>{E(q["title"])}</a>')
        know = "".join(f'<li><span class="cs-ref">{E(c["ref"].split(".")[-1])}</span>{fmt(c["text"])} '
                       f'<a class="cs-go" href="{href_of(c["to"])}" aria-label="Open the page">↗</a></li>'
                       for c in t["concepts"])
        boxes = [f'<div class="cs-box cs-know"><h3>Know</h3><ul>{know}</ul></div>']
        trees = decisions_for(q["slug"])
        if trees:
            ask = lambda text: f'<p class="choice-q tree-q" style="--i:0">{fmt(text)}</p>'
            drawn = "".join(render_tree(c, serials, ask, mini=True, here=q["slug"],
                                        full=f'{every["slug"]}.html#d-{c["id"]}' if every else "")
                            for c in trees)
            boxes.append('<div class="cs-box cs-use"><h3>Use when: yes / no</h3>'
                         '<p class="cs-use-how">Ask the checks in order; the first Yes is the answer. '
                         f'Answers for this page are marked.</p>{drawn}</div>')
        anti = "".join(f'<tr><td class="cs-bad">{fmt(a["mistake"])}<small>{fmt(a["why"])}</small></td>'
                       f'<td class="cs-fix">{fmt(a["fix"])} <a class="cs-go" href="{href_of(a["to"])}" '
                       'aria-label="Open the page">↗</a></td></tr>' for a in t["antipatterns"])
        boxes.append('<div class="cs-box cs-anti"><h3>Anti-pattern → fix</h3><table><thead><tr>'
                     f'<th>Mistake, and why it fails</th><th>Fix</th></tr></thead><tbody>{anti}</tbody></table></div>')
        exact = "".join(f'<li><code>{E(e["name"])}</code><span>{fmt(e["note"])}</span></li>' for e in t["exact"])
        boxes.append(f'<div class="cs-box cs-exact"><h3>Exact names</h3><ul>{exact}</ul></div>')
        body.append(f'<section class="cs-task cs-block" id="t-{q["slug"]}">{head}<div class="cs-grid">{"".join(boxes)}</div></section>')
    tools = ' <button class="cs-print" type="button">Print / save as PDF</button>'
    src = f"content/concepts.json · {n_items} items, each linked to the page that teaches it"
    return _doc_shell(p, pages, config, ver, nav, "cheat", src, fmt(dom["summary"]), toc.items, "".join(body), tools)


def mindmap_html(p: dict, pages: list[dict], nav: str, config: dict, ver: str) -> str:
    """The whole site as one tree: Foundations and the four domains, each page
    with its flow, concepts, anti-patterns and decisions, then the case studies."""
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
            out.append(f'<figure class="flow mm-flow{" has-labels" if labelled else ""}" aria-label="Flow: {A(w["title"])}">'
                       f'<figcaption class="flow-head"><span>{E(w["title"])}</span>'
                       '<button class="flow-replay" type="button">Replay ▶</button></figcaption>'
                       f'<div class="flow-lanes">{"".join(lanes)}</div></figure>')
        return "".join(out)

    def chips(q: dict) -> str:
        bits = []
        for c in decisions_for(q["slug"]):
            href = f'{every["slug"]}.html#d-{c["id"]}' if every else "#"
            bits.append(f'<a class="mm-chip mm-chip--decide" href="{href}">{E(c["question"])}</a>')
        if q["slug"] in CONCEPTS["tasks"]:
            bits.append(f'<a class="mm-chip mm-chip--sheet" href="cheatsheet-{q["domain"]}.html#t-{q["slug"]}">Cheat sheet</a>')
        return f'<p class="mm-chips">{"".join(bits)}</p>' if bits else ""

    content = [q for q in pages if is_content(q)]
    body = [f'<div class="mm-root"><b>{E(EXAM["code"])}: {E(EXAM["name"])}</b>'
            f'<span>Foundations · {len(DOMAINS)} domains · {sum(1 for q in content if q["slug"].startswith("task-"))} skill groups · '
            f'{sum(1 for q in content if q["group"] == CASE_GROUP)} case studies</span></div>']
    for d in [0, *DOMAINS]:
        name = "Foundations (prerequisites)" if d == 0 else DOMAINS[d]
        dom = CONCEPTS["domains"].get(d, {"summary": ""})
        dhead = toc.h(name if d == 0 else f"Domain {d}: {name}", 1, cls="doc-h mm-dom-h",
                      inner=f'<span class="mm-dnum">{"F" if d == 0 else "D" + str(d)}</span>{E(name)}'
                            + (f' <small>{E(DOMAIN_WEIGHTS[d])}</small>' if d else ""))
        tasks = []
        for q in domain_pages(pages, d):
            stats["tasks"] += 1
            t = CONCEPTS["tasks"].get(q["slug"], {"concepts": [], "antipatterns": []})
            head = toc.h(f'{q["id"]} {q["title"]}', 2, tag="h3", cls="doc-h mm-task-h",
                         inner=f'<a href="{q["slug"]}.html"><span class="mm-num">{E(q["id"])}</span>{E(q["title"])}</a>')
            concepts = "".join(f'<li><a href="{href_of(c["to"])}">{fmt(c["text"])}</a></li>' for c in t["concepts"])
            anti = "".join(f'<li><a href="{href_of(a["to"])}"><span class="mm-bad">{fmt(a["mistake"])}</span>'
                           f'<span class="mm-fix">{fmt(a["fix"])}</span></a></li>' for a in t["antipatterns"])
            branches = ""
            if concepts or anti:
                branches = ('<div class="mm-branches">'
                            + (f'<div class="mm-br mm-br--concepts"><h4>Concepts</h4><ul>{concepts}</ul></div>' if concepts else "")
                            + (f'<div class="mm-br mm-br--anti"><h4>Anti-patterns → fix</h4><ul>{anti}</ul></div>' if anti else "")
                            + "</div>")
            tasks.append(f'<section class="mm-task mm-block" id="m-{q["slug"]}">{head}{flow(q)}{branches}{chips(q)}</section>')
        body.append(f'<section class="mm-dom" style="--dc:var(--dom-{d})">{dhead}'
                    f'<p class="mm-sum">{fmt(dom["summary"])}</p><div class="mm-tasks">{"".join(tasks)}</div></section>')
    cases = []
    chead = toc.h("Case studies", 1, cls="doc-h mm-dom-h", inner='<span class="mm-dnum">S</span>Case studies')
    for q in content:
        if q["group"] != CASE_GROUP:
            continue
        head = toc.h(f'{q["serial"]}: {q["title"]}', 2, tag="h3", cls="doc-h mm-task-h",
                     inner=f'<a href="{q["slug"]}.html"><span class="mm-num">{E(q["id"])}</span>{E(q["title"])}</a>')
        tested = sorted(SCENARIO_TASKS.get(q["slug"], set()))
        tchips = "".join(f'<a class="mm-chip" href="mindmap.html#m-{task_slug(t)}">{E(t)}</a>' for t in tested)
        tline = f'<p class="mm-chips"><span class="mm-chips-label">Tests skills</span>{tchips}</p>' if tchips else ""
        cases.append(f'<section class="mm-task mm-block" id="m-{q["slug"]}">{head}{flow(q)}{tline}</section>')
    body.append('<section class="mm-dom mm-cases" style="--dc:var(--dom-s)">' + chead
                + '<p class="mm-sum">The case studies: each one\'s flow, and the exam skills its questions test.</p>'
                f'<div class="mm-tasks">{"".join(cases)}</div></section>')
    MINDMAP_STATS.update(stats)
    n_concepts = sum(len(t["concepts"]) for t in CONCEPTS["tasks"].values())
    n_anti = sum(len(t["antipatterns"]) for t in CONCEPTS["tasks"].values())
    lead = (f"Foundations, every domain, skill group and case study on one map, top to bottom. Each page shows its flow "
            f"(click a step to see it in the code), its concepts and its anti-patterns: {stats['steps']} steps, "
            f"{n_concepts} concepts, {n_anti} anti-patterns. Chips open its decisions and cheat sheet.")
    return _doc_shell(p, pages, config, ver, nav, "mindmap", "every content page, content/concepts.json and "
                      "content/journeys.json", E(lead), toc.items, f'<div class="mm">{"".join(body)}</div>')


# ---------------------------------------------------------------- main

def main() -> int:
    # --only=2.1,S3 checks just those pages; --check renders in memory and writes nothing.
    only = next((set(a.split("=", 1)[1].split(",")) for a in sys.argv if a.startswith("--only=")), None)
    check = "--check" in sys.argv or bool(only)
    pages, page_warn, pstats = load_pages(only)
    if not pages:
        print("no pages in content/pages")
        return 1
    content_slugs = {p["slug"] for p in pages}
    forms, assess_warn, assess_stats = load_assessments(pages)
    pages += assessment_pages(forms, len(pages) + 1)
    journey_warn = journey_warnings(JOURNEYS, CHOICES, content_slugs)
    pages += journey_pages(len(pages) + 1)
    concept_warn, concept_stats = concept_warnings(CONCEPTS, content_slugs)
    for f in forms:
        for s in f["sections"]:
            if s["page"]:
                for it in s["items"]:
                    SCENARIO_TASKS.setdefault(s["page"], set()).add(it["task"])
    pages += extra_pages(len(pages) + 1)
    config = ai_config(load_env())
    ver = asset_version()

    site = Site(SITE, {p["slug"]: p["title"] for p in pages}, item="domain", case="case-study", legacy_task_dir="domain")
    if not check:
        site.reset()
    rewrite = site.rewrite

    def write(path: Path, text: str) -> None:
        if not check:
            site.write(path, text)

    index_payload = [{"index": p["index"], "serial": p["serial"], "title": p["title"], "group": p["group"],
                      "slug": p["slug"], "href": site.path(p["slug"]),
                      "aliases": site.aliases(p["slug"]), "data": f'data/pages/{p["slug"]}.json'}
                     for p in pages]
    write(SITE / "data" / "index.json", json.dumps(index_payload, indent=2, ensure_ascii=False))
    # Content pages render first, so LINKED_STEPS is filled before the Mindmap and link checks.
    render = {ASSESS_GROUP: assessment_html, JOURNEY_GROUP: journey_html, CHEAT_GROUP: cheat_html,
              MINDMAP_GROUP: mindmap_html}
    for p in pages:
        nav = render_nav(pages, current=p["slug"])
        write(site.file(p["slug"]), rewrite(render.get(p["group"], page_html)(p, pages, nav, config, ver), p["slug"]))
        write(SITE / "data" / "pages" / f'{p["slug"]}.json', rewrite(json.dumps(page_payload(p), indent=2, ensure_ascii=False)))
    write(SITE / "index.html", rewrite(index_html(pages, render_nav(pages, None), ver)))
    if not check:
        print(f"redirects: {site.write_redirects()} (old addresses and section folders)")

    # ---- build report
    content = [p for p in pages if is_content(p)]
    groups = Counter(p["group"] for p in pages)
    print("pages: " + ", ".join(f"{g} {n}" for g, n in groups.items()))
    kinds = Counter(b["kind"] for p in content for b in p["blocks"])
    print(f"blocks: {sum(kinds.values())}  {dict(kinds)}")
    print(f"skills: {pstats['skills']}/{pstats['skills_total']} exam skills have a section; "
          f"code: {pstats['annotated']}/{pstats['code']} blocks annotated, {pstats['uncovered']} uncovered lines")
    print(f"explainers: on {sum(1 for p in content if p['workflows'])}/{len(content)} pages; "
          f"{STEP_STATS['linked']}/{STEP_STATS['steps']} flow steps linked to code")
    for b in STEP_STATS["bad"]:
        page_warn.append(f"step marker out of range: {b}")
    ms = MCQ_STATS
    print(f"mcq cards: {ms['cards']} ({ms['multi']} multiple response); {ms['reasons']} option reasons, "
          f"{ms['why_lines']} Why items; {ms['all_reasons']} cards with a reason under every option")

    def balance_line(label: str, bal: dict) -> None:
        r = bal.get("ratios", [])
        print(f"{label}: answers " + " / ".join(f"{k} {v}" for k, v in sorted(bal.get("letters", {}).items()))
              + f"; correct longest {bal.get('longest', 0)}/{len(r)}; median ratio {statistics.median(r or [0]):.2f}"
              + f"; giveaway words {bal.get('giveaways', 0)}")
        mb = bal.get("multi")
        if mb:
            mr = mb.get("ratios", [])
            print(f"  multiple response: {mb['cards']} cards; letters "
                  + " / ".join(f"{k} {v}" for k, v in sorted(mb["letters"].items()))
                  + f"; all-correct-longest {mb.get('longest', 0)}/{len(mr)}; median ratio {statistics.median(mr or [0]):.2f}")

    balance_line("mcq balance", ms["balance"])
    for w in page_warn + ms["warnings"]:
        print(f"  warning: {w}")
    if forms:
        st = assess_stats
        print(f"assessments: {len(forms)} forms, {st['site'] + st['new']} items ({st['site']} site, {st['new']} new), "
              f"{st['pending']} still to write; repeats {st['repeats']}")
        for f in forms:
            if f["pending"]:
                print(f"  {f['slug']}: pending, {f['pending']} to write")
                continue
            ap = next(p for p in pages if p["slug"] == f["slug"])
            its = [it for s in f["sections"] for it in s["items"]]
            dom = Counter(it["domain"] for it in its)
            print(f"  {f['slug']}: {len(its)} items; " + " ".join(f"D{d} {dom[d]}" for d in ASSESS_QUOTA)
                  + f" (want {' '.join(str(v) for v in ASSESS_QUOTA.values())}, total {ASSESS_TOTAL})")
            balance_line("    balance", ap["balance"])
        for w in assess_warn + ASSESS_STATS["warnings"]:
            print(f"  assessment warning: {w}")
    if JOURNEYS:
        for c in CHOICES.values():
            for o in c["options"]:
                if o["at"] and (not o["at"].startswith("step-") or int(o["at"][5:]) not in LINKED_STEPS.get(o["to"], set())):
                    journey_warn.append(f"{c['id']}: {o['name']!r} links to {o['to']}#{o['at']}, no marked step")
        print(f"workflows: {len(JOURNEYS)} pages, {JOURNEY_STATS['steps']} steps ({JOURNEY_STATS['linked']} linked), "
              f"{len(CHOICES)} decisions")
        for w in journey_warn:
            print(f"  workflow warning: {w}")
    if CONCEPTS:
        cs = concept_stats
        for slug, t in CONCEPTS["tasks"].items():
            for x in t["concepts"] + t["antipatterns"]:
                page, _, frag = x["to"].partition("#")
                if re.fullmatch(r"s\d+", frag):
                    if int(frag[1:]) not in SKILL_ANCHORS.get(page, {}):
                        concept_warn.append(f"{slug}: link {x['to']!r} lands on no skill heading")
                elif frag and (not frag.startswith("step-") or int(frag[5:]) not in LINKED_STEPS.get(page, set())):
                    concept_warn.append(f"{slug}: link {x['to']!r} lands on no marked step")
        print(f"concepts: {cs['tasks']} pages, {cs['covered']}/{cs['items']} exam skills covered, "
              f"{cs['found']} foundations concepts; anti-patterns {cs['antipatterns']}; exact names {cs['exact']}")
        for w in concept_warn:
            print(f"  concept warning: {w}")
        print(f"mindmap: {MINDMAP_STATS.get('tasks', 0)} pages, {MINDMAP_STATS.get('steps', 0)} steps "
              f"({MINDMAP_STATS.get('linked', 0)} linked to code)")
    print(f"assets: v{ver}")
    if config:
        print(f"WARNING: {config['provider']} key from .env baked into {len(pages)} pages - keep site/ private")
    if "--strict" in sys.argv:
        n = (len(page_warn) + len(ms["warnings"]) + len(assess_warn) + len(ASSESS_STATS["warnings"])
             + len(journey_warn) + len(concept_warn))
        if n:
            print(f"strict: {n} warnings")
            return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
