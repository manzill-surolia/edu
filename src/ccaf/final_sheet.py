"""The Final Cheat Sheet: the whole CCAF exam layer on one printable page.

Published at /CCAF/final-cheat-sheet, listed in the left menu and on the home
page as its own group, after the practice assessments. Memorise first:

1. Exam at a glance: format, domain weights, the six scenarios.
2. Memorise: the exact names, once each, grouped by the domain that first
   uses them, with every task that uses them.
3. Exam answer vs today: where the exam's answer is not today's behaviour.
4. Last-hour review: eight lines per domain.
5. Anti-pattern -> fix: every one, a table per domain.

Everything comes from content/concepts.json (one source of truth); the
weights come from the course guide (course_merge._weights). build_site.py
calls page() to add the page and render() to draw its body, which it puts
in the frame the other pages share (_doc_shell).
"""

from __future__ import annotations

import html
import json
import re
from pathlib import Path
from typing import Callable

HERE = Path(__file__).parent
GROUP = "Final Cheat Sheet"
SLUG = "final-cheat-sheet"
SCENARIOS = HERE / "content" / "assessments" / "scenarios.json"

# Facts about the real exam that the library already states elsewhere
# (course_merge.exam_box and the practice assessments' results note).
QUESTIONS = 60
MINUTES = 120
PASS_MARK = "720 on a scale of 100 to 1,000"
SCENARIOS_DRAWN = 4
DOT = " \u00b7 "  # between task tags: 1.1 · 2.1

# A name to memorise, merged over every task that lists it.
#   name   the exact spelling, shown in <code>
#   note   what it means (the first task's wording)
#   tasks  every task tag that lists it, "1.1", "2.1", ...
ExactName = dict

# The parts of the library a row's `to` may point at.
#   live_page  "live-domain1" -> {"href": ...} or None
#   code_href  "task-1-1" / "scenario-3" -> the code page's address or None
LivePage = Callable[[str], "dict | None"]
CodeHref = Callable[[str], "str | None"]

E = lambda s: html.escape(s, quote=False)  # noqa: E731
A = lambda s: html.escape(s, quote=True)  # noqa: E731


# ---------------------------------------------------------------- data


def task_tag(slug: str) -> str:
    """task-1-5 -> "1.5"."""
    return slug[5:].replace("-", ".")


def domain_of(slug: str) -> int:
    """task-1-5 -> 1."""
    return int(slug.split("-")[1])


def tasks_in(concepts: dict, d: int) -> list[tuple[str, dict]]:
    """The tasks of domain d, in the file's order (task order)."""
    return [(slug, t) for slug, t in concepts["tasks"].items() if domain_of(slug) == d]


def exact_names(concepts: dict) -> dict[int, list[ExactName]]:
    """Every exact name once, under the domain of the first task that lists
    it. Several tasks repeat a name (stop_reason, tool_choice, ...); the
    reader learns it once and sees every task that uses it."""
    seen: dict[str, ExactName] = {}
    by_domain: dict[int, list[ExactName]] = {}
    for slug, t in concepts["tasks"].items():
        for e in t["exact"]:
            known = seen.get(e["name"])
            if known:
                if task_tag(slug) not in known["tasks"]:
                    known["tasks"].append(task_tag(slug))
                continue
            entry = {"name": e["name"], "note": e["note"], "tasks": [task_tag(slug)]}
            seen[e["name"]] = entry
            by_domain.setdefault(domain_of(slug), []).append(entry)
    return by_domain


def scenarios() -> list[dict]:
    """The six exam scenarios, numbered, from the practice assessments."""
    if not SCENARIOS.exists():
        return []
    raw = json.loads(SCENARIOS.read_text(encoding="utf-8"))["scenarios"]
    return [{"n": int(n), "title": s["title"]} for n, s in sorted(raw.items(), key=lambda kv: int(kv[0]))]


def link_for(to: str, live_page: LivePage, code_href: CodeHref) -> str | None:
    """Where a row's ↗ leads, or None. Only code pages that stay: a file of a
    live example, exercise or domain project, or a task or scenario's code
    page. The case-studies projects and the old study pages are being
    removed, so a row that points there gets no link rather than a dead one."""
    page, _, frag = to.partition("#")
    if page.startswith("live-case-studies"):
        return None
    if g := live_page(page):
        return g["href"] + (f"#{frag}" if frag else "")
    if re.fullmatch(r"task-\d+-\d+|scenario-\d+", page):
        return code_href(page)  # a #step-n belongs to the old study page: dropped
    return None


# ---------------------------------------------------------------- the page dict


def page(concepts: dict, domains: dict[int, str], weights: list[dict], index: int) -> dict:
    """The page as build_site lists it. `blocks` hold its text as plain
    blocks, so "Ask about this page" can read it."""
    names = exact_names(concepts)
    n_names = sum(len(v) for v in names.values())
    n_anti = sum(len(t["antipatterns"]) for t in concepts["tasks"].values())
    n_vs = sum(len(t["versus"]) for t in concepts["tasks"].values())
    return {
        "index": index, "serial": "Final", "title": "Final cheat sheet: what to memorise",
        "group": GROUP, "slug": SLUG, "sort": (13, 0),
        "source": {"book": "content", "sheet": "concepts.json"},
        "blocks": _blocks(concepts, domains, names), "workflows": [],
        "weights": {w["n"]: w["weight"] for w in weights},
        "meta": f"{n_names} exact names \u00b7 {n_vs} exam traps \u00b7 {n_anti} anti-patterns",
        "search": "final cheat sheet memorise exact names anti-patterns last-hour review traps print",
    }


def _blocks(concepts: dict, domains: dict[int, str], names: dict[int, list[ExactName]]) -> list[dict]:
    def text(lines: list[str]) -> dict:
        return {"kind": "prose", "rows": [], "lines": lines}

    def head(line: str) -> dict:
        return {"kind": "heading", "rows": [], "lines": [line]}

    out = [head("Memorise: exact names")]
    for d, name in domains.items():
        out += [head(f"Domain {d}: {name}"),
                text([f'{e["name"]}: {e["note"]} ({DOT.join(e["tasks"])})' for e in names.get(d, [])])]
    out.append(head("Exam answer vs Claude today"))
    out.append({"kind": "table", "lines": [], "rows": [["The exam's answer", "Today"]] + [
        [v["exam"], v["today"]] for t in concepts["tasks"].values() for v in t["versus"]]})
    out.append(head("Last-hour review"))
    for d in domains:
        out.append(text(concepts["domains"].get(d, {}).get("lastHour", [])))
    out.append(head("Anti-pattern \u2192 fix"))
    for d in domains:
        out.append({"kind": "table", "lines": [], "rows": [["Mistake", "Why it fails", "Fix", "Task"]] + [
            [a["mistake"], a["why"], a["fix"], task_tag(slug)] for slug, t in tasks_in(concepts, d)
            for a in t["antipatterns"]]})
    return out


# ---------------------------------------------------------------- rendering


class _Toc:
    """The "On this page" entries; each heading names its own id, so the
    addresses (#memorise-d1, #anti-d3) stay the same whatever comes before."""

    def __init__(self) -> None:
        self.items: list[dict] = []

    def h(self, hid: str, text: str, level: int, tag: str = "h2", inner: str | None = None) -> str:
        self.items.append({"id": hid, "text": text, "level": level})
        return f'<{tag} id="{hid}" class="doc-h fc-h{level}">{inner if inner is not None else E(text)}</{tag}>'


def _go(href: str | None) -> str:
    if not href:
        return ""
    return f' <a class="cs-go" href="{A(href)}" aria-label="Open the code">\u2197</a>'


def _tags(tasks: list[str]) -> str:
    return f'<span class="fc-tag">{E(DOT.join(tasks))}</span>'


def _domain_title(d: int, name: str, weight: str) -> str:
    w = f' <span class="fc-w">{E(weight)}</span>' if weight else ""
    return f'<span class="cs-num">D{d}</span>{E(name)}{w}'


def _glance(p: dict, concepts: dict, domains: dict[int, str], names: dict, quota: dict[int, int]) -> str:
    weights = p["weights"]
    rows = "".join(
        f'<tr><th scope="row"><span class="cs-num">D{d}</span>{E(name)}</th>'
        f'<td class="fc-n">{E(weights.get(d, ""))}</td><td class="fc-n">{quota.get(d, "")}</td>'
        f'<td class="fc-n">{len(names.get(d, []))}</td>'
        f'<td class="fc-n">{sum(len(t["antipatterns"]) for _, t in tasks_in(concepts, d))}</td></tr>'
        for d, name in domains.items()
    )
    scen = "".join(f'<li><span class="cs-ref">{s["n"]}</span>{E(s["title"])}</li>' for s in scenarios())
    facts = (f"<li><b>{QUESTIONS}</b> multiple-choice questions</li>"
             f"<li><b>{MINUTES // 60} hours</b> ({MINUTES} minutes), about 2 minutes a question</li>"
             f"<li><b>{len(domains)} domains</b>, weighted as in the table</li>"
             f"<li><b>{len(scenarios())} scenarios</b>; your exam draws {SCENARIOS_DRAWN} of them</li>"
             f"<li>Pass mark: <b>{E(PASS_MARK)}</b> (a scaled score)</li>")
    return (
        '<div class="cs-grid fc-glance">'
        f'<div class="cs-box"><h3>Format</h3><ul class="fc-facts">{facts}</ul></div>'
        f'<div class="cs-box"><h3>The {len(scenarios())} scenarios</h3><ul class="fc-scen">{scen}</ul></div>'
        '<div class="cs-box fc-wide"><h3>Where the marks are</h3><div class="table-wrap"><table>'
        '<thead><tr><th>Domain</th><th class="fc-n">Weight</th><th class="fc-n">\u2248 Questions</th>'
        '<th class="fc-n">Names</th><th class="fc-n">Anti-patterns</th></tr></thead>'
        f'<tbody>{rows}</tbody></table></div></div></div>'
    )


def _memorise(toc: _Toc, p: dict, domains: dict[int, str], names: dict) -> str:
    out = []
    for d, name in domains.items():
        rows = "".join(
            f'<tr><td class="fc-name"><code>{E(e["name"])}</code></td><td>{E(e["note"])}</td>'
            f'<td class="fc-t">{_tags(e["tasks"])}</td></tr>'
            for e in names.get(d, [])
        )
        head = toc.h(f"memorise-d{d}", f"D{d} \u00b7 {name}", 2, "h3",
                     inner=_domain_title(d, name, p["weights"].get(d, "")))
        out.append(f'<section class="fc-dom" id="d-{d}">{head}'
                   '<div class="cs-box fc-names"><div class="table-wrap"><table><thead><tr><th>Name</th>'
                   f'<th>What it is</th><th class="fc-t">Tasks</th></tr></thead><tbody>{rows}</tbody></table>'
                   '</div></div></section>')
    return "".join(out)


def _versus(concepts: dict, link: Callable[[str], "str | None"]) -> str:
    rows = "".join(
        f'<tr><td class="cs-exam">{E(v["exam"])}</td><td>{E(v["today"])}{_go(link(v["to"]))}</td>'
        f'<td class="fc-t">{_tags([task_tag(slug)])}</td></tr>'
        for slug, t in concepts["tasks"].items() for v in t["versus"]
    )
    return ('<div class="cs-box cs-vs"><p class="fc-rule">On the exam, give the exam\'s answer.</p>'
            '<div class="table-wrap"><table><thead><tr><th>The exam\'s answer</th><th>Today</th>'
            f'<th class="fc-t">Task</th></tr></thead><tbody>{rows}</tbody></table></div></div>')


def _last_hour(concepts: dict, domains: dict[int, str]) -> str:
    out = []
    for d, name in domains.items():
        lines = concepts["domains"].get(d, {}).get("lastHour", [])
        out.append(f'<div class="fc-last-dom"><h3 class="fc-sub">{_domain_title(d, name, "")}</h3>'
                   "<ol>" + "".join(f"<li>{E(x)}</li>" for x in lines) + "</ol></div>")
    return f'<div class="cs-last fc-last">{"".join(out)}</div>'


def _anti(toc: _Toc, p: dict, concepts: dict, domains: dict[int, str], link: Callable[[str], "str | None"]) -> str:
    out = []
    for d, name in domains.items():
        rows = "".join(
            f'<tr><td class="cs-bad">{E(a["mistake"])}<small>{E(a["why"])}</small></td>'
            f'<td class="cs-fix">{E(a["fix"])}{_go(link(a["to"]))}</td>'
            f'<td class="fc-t">{_tags([task_tag(slug)])}</td></tr>'
            for slug, t in tasks_in(concepts, d) for a in t["antipatterns"]
        )
        head = toc.h(f"anti-d{d}", f"D{d} \u00b7 {name}", 2, "h3",
                     inner=_domain_title(d, name, p["weights"].get(d, "")))
        out.append(f'<section class="fc-dom">{head}<div class="cs-box cs-anti"><div class="table-wrap"><table>'
                   '<thead><tr><th>Mistake, and why it fails</th><th>Fix</th><th class="fc-t">Task</th></tr></thead>'
                   f'<tbody>{rows}</tbody></table></div></div></section>')
    return "".join(out)


def render(p: dict, concepts: dict, domains: dict[int, str], quota: dict[int, int],
           live_page: LivePage, code_href: CodeHref) -> tuple[str, str, list[dict], str]:
    """The page's source line, lead, "On this page" entries and body."""
    names = exact_names(concepts)
    link = lambda to: link_for(to, live_page, code_href)  # noqa: E731
    n_names = sum(len(v) for v in names.values())
    n_vs = sum(len(t["versus"]) for t in concepts["tasks"].values())
    n_anti = sum(len(t["antipatterns"]) for t in concepts["tasks"].values())
    n_last = sum(len(concepts["domains"].get(d, {}).get("lastHour", [])) for d in domains)
    toc = _Toc()
    sections = [
        ("exam", "Exam at a glance", _glance(p, concepts, domains, names, quota)),
        ("memorise", f"Memorise: {n_names} exact names", _memorise(toc, p, domains, names)),
        ("versus", f"Exam answer vs Claude today ({n_vs} traps)", _versus(concepts, link)),
        ("last-hour", f"Last-hour review ({n_last} lines)", _last_hour(concepts, domains)),
        ("anti", f"Anti-pattern \u2192 fix ({n_anti})", _anti(toc, p, concepts, domains, link)),
    ]
    # The level-2 headings were drawn first (inside the sections), so the
    # TOC is put back in reading order: each section, then its domains.
    subs = {s: [t for t in toc.items if t["id"].startswith(f"{s}-d")] for s, _, _ in sections}
    toc_items, body = [], []
    for sid, title, html_ in sections:
        toc_items.append({"id": sid, "text": title, "level": 1})
        toc_items += subs[sid]
        body.append(f'<section class="fc-sec" aria-labelledby="{sid}">'
                    f'<h2 id="{sid}" class="doc-h fc-h1">{E(title)}</h2>{html_}</section>')
    src = (f"content/concepts.json \u00b7 {n_names} names, {n_vs} traps, {n_last} last-hour lines, "
           f"{n_anti} anti-patterns, each in our own words")
    lead = ("Memorise the names first, then the traps where the exam's answer differs from today's tools. "
            "Read the last-hour lines just before the exam; skim the anti-patterns, since most wrong options are one.")
    return src, E(lead), toc_items, f'<div class="fc">{"".join(body)}</div>'
