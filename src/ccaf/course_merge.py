"""The course guide (course/, formerly the CCAF-2 site) merged into the task library.

The course is built from course/CCA-F_Course_Content_Guide.docx and its samples/
by course/build_site.py's `collect()`; this module only decides where each piece
goes and draws it in the task library's markup.

content/course-map.json says, for every lecture (`"1A.03"`):

- `to`: the task page that covers its topic (`task-1-1`). Every lecture has one,
  so links to a lecture (the lecture index, old deep links) land somewhere useful.
- `use`: which parts of the lecture the merged page shows, in a "From the course"
  section after the workbook content: any of `description`, `explainer`, `code`.
  Empty means the task page already covers it as well or better, so it is left out.
- `why`: the reason for the decision (a record; the build doesn't read it).

The course pages that are not modules (overview, syllabus, lecture index) are
handled by `reference_pages()`, per the map's `pages` entry.

`check()` fails the build when a lecture is missing from the map, mapped twice,
or sent to a page that doesn't exist, so a changed .docx can't silently drop content.
"""
from __future__ import annotations

import html
import importlib.util
import json
import sys
from pathlib import Path

HERE = Path(__file__).parent
COURSE = HERE / "course"
MAP = HERE / "content" / "course-map.json"
PARTS = ("description", "explainer", "code")
EXTRAS = "course-extras"  # the page for lectures that fit no task statement

E = lambda s: html.escape(s, quote=False)  # noqa: E731
A = lambda s: html.escape(s, quote=True)  # noqa: E731


def _course_module():
    """Import course/build_site.py under its own name (this folder has a build_site.py too)."""
    sys.path.insert(0, str(COURSE))
    spec = importlib.util.spec_from_file_location("course_build", COURSE / "build_site.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def load() -> dict:
    """Parse the course and group each lecture's blocks, keyed by lecture ref."""
    mod = _course_module()
    guide, pages, report = mod.collect()
    lectures: dict[str, dict] = {}
    other: dict[str, dict] = {}
    for p in pages:
        current = None
        for b in p["blocks"]:
            if b["kind"] == "lecture":
                current = {"ref": b["ref"], "title": b["title"], "duration": b["duration"], "id": b["id"],
                           "module": p["slug"], "module_title": p["title"], "lecture": b, "blocks": []}
                lectures[b["ref"]] = current
            elif b["kind"] in ("heading", "assessment"):
                current = None  # quiz lines and sub-headings close the lecture
            elif current is not None:
                current["blocks"].append(b)
        if not any(b["kind"] == "lecture" for b in p["blocks"]):
            other[p["slug"]] = p
    return {"mod": mod, "guide": guide, "pages": pages, "lectures": lectures, "other": other, "report": report}


def load_map() -> dict:
    return json.loads(MAP.read_text(encoding="utf-8"))


def check(course: dict, cmap: dict, slugs: set[str]) -> list[str]:
    warn = []
    mapped = cmap["lectures"]
    for ref in course["lectures"]:
        if ref not in mapped:
            warn.append(f"course warning: lecture {ref} is not in content/course-map.json")
    for ref, m in mapped.items():
        if ref not in course["lectures"]:
            warn.append(f"course warning: course-map lecture {ref} is not in the course guide")
        if m["to"] not in slugs:
            warn.append(f"course warning: {ref} maps to unknown page {m['to']}")
        bad = [u for u in m["use"] if u not in PARTS]
        if bad:
            warn.append(f"course warning: {ref} has unknown parts {bad}")
    return warn


def blocks_for(lec: dict, use: list[str]) -> list[dict]:
    """The lecture's blocks that the merged page shows, heading first.

    "No description provided in the course outline." (muted prose, `empty`) is
    never shown, and neither is a sample placeholder."""
    keep = {"description": ("prose", "note", "list", "table"), "explainer": ("explainer",), "code": ("code",)}
    kinds = {k for u in use for k in keep[u]}
    return [lec["lecture"]] + [b for b in lec["blocks"] if b["kind"] in kinds and not b.get("empty")]


def extras_page(index: int, group: str) -> dict:
    """One page for the lectures that teach something no task statement covers."""
    lead = ("These lectures from the course guide teach topics that sit next to the exam's task "
            "statements rather than inside one: prompt structure, personas, thinking and sampling, "
            "and keeping files out of Claude Code's reach. Each keeps its description, flow and sample code.")
    return {
        "index": index, "serial": "Extra", "title": "More from the course", "group": group, "slug": EXTRAS,
        "sort": (9, 0), "source": {"book": "course/CCA-F_Course_Content_Guide.docx", "sheet": "lectures beyond the task statements"},
        "blocks": [{"kind": "prose", "rows": [], "lines": [lead]}], "workflows": [],
    }


def attachments(course: dict, cmap: dict) -> dict[str, list[dict]]:
    """task slug -> the lectures shown on it, in course order."""
    out: dict[str, list[dict]] = {}
    for ref, lec in course["lectures"].items():
        m = cmap["lectures"].get(ref)
        if m and m["use"]:
            out.setdefault(m["to"], []).append({**lec, "use": m["use"], "shown": blocks_for(lec, m["use"])})
    return out


def sample_paths(lec: dict) -> list[str]:
    """Where a lecture's sample files are in its domain's project: samples/5A/5A.04.py -> course/5A/5A.04.py."""
    return ["course/" + b["file"].removeprefix("samples/") for b in lec["shown"] if b["kind"] == "code"]


def render_course(items: list[dict], comment_spans, explainer_html, standalone: bool = False) -> tuple[str, list[dict]]:
    """The "From the course" section of one task page, plus its toc entries.

    Code is drawn in the task library's markup (one .ln span per line), so Copy
    and the comment colours work as on the workbook's own code blocks.
    """
    if not items:
        return "", []
    # On a task page the section follows the workbook content; on the extras
    # page it is the whole page, so it needs no lead of its own.
    heading = "Lectures" if standalone else "From the course"
    out = [f'<section class="course-part{" is-standalone" if standalone else ""}" aria-labelledby="from-the-course">',
           f'<h2 id="from-the-course" class="doc-h course-h">{heading}</h2>']
    if not standalone:
        out.append('<p class="course-lead">Lectures from the course guide that add to this task: '
                   "their description, how the sample works, and the sample code.</p>")
    toc = [{"id": "from-the-course", "text": heading, "level": 1}]
    for lec in items:
        for b in lec["shown"]:
            k = b["kind"]
            if k == "lecture":
                toc.append({"id": b["id"], "text": f'{b["ref"]} · {b["title"]}', "level": 2})
                out.append(
                    f'<h3 id="{b["id"]}" class="doc-h lecture-h">'
                    f'<span class="lecture-ref">{E(b["ref"])}</span>'
                    f'<span class="lecture-title">{E(b["title"])}</span>'
                    f'<span class="lecture-dur">{E(b["duration"])}</span></h3>'
                    f'<p class="lecture-src">Course module {E(lec["module"].upper())} · {E(lec["module_title"])}</p>'
                )
            elif k == "prose":
                cls = ' class="is-empty"' if b.get("empty") else ""
                out.append(f"<p{cls}>" + "<br>".join(E(ln) for ln in b["lines"]) + "</p>")
            elif k == "note":
                out.append('<p class="course-note">' + "<br>".join(E(ln) for ln in b["lines"]) + "</p>")
            elif k == "list":
                out.append('<ul class="doc-list">' + "".join(f"<li>{E(ln)}</li>" for ln in b["lines"]) + "</ul>")
            elif k == "explainer":
                out.append(explainer_html(b))
            elif k == "code":
                spans = "".join(
                    f'<span class="ln" data-n="{n}">'
                    + "".join(f'<span class="c">{E(t)}</span>' if c else E(t) for t, c in segs)
                    + "</span>"
                    for n, segs in enumerate(comment_spans(b["lines"]), 1)
                )
                name = b["file"].split("/")[-1]
                out.append(
                    f'<figure class="code course-code"><figcaption class="code-label">'
                    f'<span class="code-file">{E(name)}</span><span class="code-lang">{E(b["lang"])}</span>'
                    '<span class="code-tools"><button class="copy" type="button" aria-label="Copy code">Copy</button>'
                    f'</span></figcaption><pre><code>{spans}</code></pre></figure>'
                )
    out.append("</section>")
    return "\n".join(out), toc


# ---------------------------------------------------------------- reference pages

SYLLABUS, LECTURES = "syllabus", "lectures"
# The library's domain numbers (the exam guide's, and the course modules'), found
# by name: the course description lists the same domains in another order.
DOMAIN_KEYS = [(1, "agentic"), (2, "tool design"), (3, "claude code"), (4, "prompt"), (5, "context")]


def domain_of(name: str) -> int | None:
    low = name.lower()
    return next((n for n, key in DOMAIN_KEYS if key in low), None)


def _weights(course: dict) -> list[dict]:
    """Domain name and weight from the course guide's overview table, in library order."""
    page = course["other"].get("overview")
    if not page:
        return []
    table = next((b for b in page["blocks"] if b["kind"] == "table"), None)
    out = []
    for row in (table["rows"][1:] if table else []):
        n = domain_of(row[0])
        if n:
            out.append({"n": n, "name": row[0], "weight": row[1]})
    return sorted(out, key=lambda d: d["n"])


def exam_box(course: dict) -> str:
    """"Exam at a glance" for the library home: format, then each domain's weight
    with its cheat sheet (from the course guide's overview)."""
    rows = "".join(
        f'<li><span class="glance-n">D{d["n"]}</span><span class="glance-name">{E(d["name"])}</span>'
        f'<span class="glance-w">{E(d["weight"])}</span>'
        f'<a class="glance-link" href="cheatsheet-{d["n"]}.html">Cheat sheet</a></li>'
        for d in _weights(course)
    )
    if not rows:
        return ""
    return (
        '<section class="glance" aria-labelledby="glance-title">'
        '<h2 id="glance-title" class="glance-title">Exam at a glance</h2>'
        '<p class="glance-format">60 questions · two hours · five domains, weighted as below.</p>'
        f'<ol class="glance-list">{rows}</ol>'
        f'<p class="glance-more">The <a href="{SYLLABUS}.html">course topic checklist</a> lists what each domain '
        f'covers; the <a href="{LECTURES}.html">lecture finder</a> shows where every course lecture now lives.</p>'
        "</section>"
    )


def _task_label(slug: str) -> str:
    if slug.startswith("task-"):
        return "Task " + slug[5:].replace("-", ".")
    if slug == EXTRAS:
        return "More from the course"
    return slug


def reference_pages(course: dict, cmap: dict, first_index: int, group: str) -> list[dict]:
    """The course topic checklist and the lecture finder, as pages with ready HTML."""
    pages = []
    syl = course["other"].get("syllabus")
    if syl:
        weights = {d["n"]: d["weight"] for d in _weights(course)}
        sections: dict[int, dict] = {}
        current = None
        for b in syl["blocks"]:
            if b["kind"] == "heading":
                n = domain_of(b["lines"][0])
                name = b["lines"][0].rsplit(" (", 1)[0]
                current = sections.setdefault(n, {"name": name, "topics": [], "notes": []})
            elif current is not None and b["kind"] == "list":
                current["topics"] += b["lines"]
            elif current is not None and b["kind"] == "note":
                current["notes"] += b["lines"]
        parts, toc, blocks = [], [], []
        lead = ("Topic areas from the course description, grouped by exam domain. Use them as a revision "
                "checklist; the Task entries of the menu follow the exam guide's own task statements.")
        parts.append(f"<p>{E(lead)}</p>")
        blocks.append({"kind": "prose", "rows": [], "lines": [lead]})
        for n in sorted(k for k in sections if k):
            s = sections[n]
            head = f'Domain {n}: {s["name"]}' + (f' ({weights[n]})' if n in weights else "")
            toc.append({"id": f"d{n}", "text": head, "level": 1})
            parts.append(f'<h2 id="d{n}" class="doc-h">{E(head)}</h2>')
            parts.append('<ul class="doc-list syllabus-list">' + "".join(f"<li>{E(t)}</li>" for t in s["topics"]) + "</ul>")
            parts += [f'<p class="course-note">{E(x)}</p>' for x in s["notes"]]
            parts.append(f'<p class="syllabus-go"><a href="cheatsheet-{n}.html">Domain {n} cheat sheet</a></p>')
            blocks += [{"kind": "heading", "rows": [], "lines": [head]},
                       {"kind": "prose", "rows": [], "lines": s["topics"] + s["notes"]}]
        foot = ("The course description lists the domains in another order (Claude Code second, Tool Design "
                "fourth); this library numbers them as the exam guide and the course modules do.")
        parts.append(f'<p class="course-note">{E(foot)}</p>')
        pages.append({
            "serial": "Topics", "title": "Course topic checklist by domain", "slug": SYLLABUS,
            "source": {"book": "course/CCA-F_Course_Content_Guide.docx", "sheet": "syllabus"},
            "html": '<div class="course-part is-standalone">' + "\n".join(parts) + "</div>", "toc": toc, "blocks": blocks,
        })

    # Lecture finder: every course lecture, A-Z, and where it lives now.
    lecs = sorted(course["lectures"].values(), key=lambda x: x["title"].lower())
    rows, blocks = [], []
    for lec in lecs:
        m = cmap["lectures"].get(lec["ref"], {"to": "", "use": []})
        to = m["to"]
        if m["use"]:
            now = f'<a href="{to}.html#{lec["id"]}">{E(_task_label(to))}</a>'
            plain = _task_label(to)
        elif to.startswith("task-"):
            now = f'Covered by <a href="{to}.html">{E(_task_label(to))}</a>'
            plain = f"Covered by {_task_label(to)}"
        else:
            now = '<span class="is-empty">No study content</span>'
            plain = "No study content"
        rows.append(f'<tr><td>{E(lec["title"])}</td><td class="num">{E(lec["ref"])}</td>'
                    f'<td class="num">{E(lec["duration"])}</td><td>{now}</td></tr>')
        blocks.append({"kind": "prose", "rows": [], "lines": [f'{lec["ref"]} {lec["title"]} ({lec["duration"]}): {plain}']})
    mods: dict[str, dict] = {}
    for lec in course["lectures"].values():
        md = mods.setdefault(lec["module"], {"title": lec["module_title"], "n": 0, "to": []})
        md["n"] += 1
        to = cmap["lectures"].get(lec["ref"], {}).get("to", "")
        if to.startswith("task-") or to == EXTRAS:
            if to not in md["to"]:
                md["to"].append(to)
    mod_rows = "".join(
        f'<tr><td class="num">{E(k.upper())}</td><td>{E(v["title"])}</td><td class="num">{v["n"]}</td><td>'
        + (", ".join(f'<a href="{t}.html">{E(_task_label(t))}</a>' for t in sorted(v["to"])) or "—")
        + "</td></tr>"
        for k, v in mods.items()
    )
    lead = ("Every lecture of the course guide, A to Z, and where it lives in this library now: under the task "
            "that teaches the same topic (a link opens the lecture's sample code), or covered by that task's own program.")
    html_ = (
        f"<p>{E(lead)}</p>"
        '<h2 id="by-lecture" class="doc-h">By lecture</h2>'
        '<div class="table-wrap"><table class="lecture-table"><thead><tr><th>Lecture</th><th>Ref</th>'
        f'<th>Length</th><th>Now on</th></tr></thead><tbody>{"".join(rows)}</tbody></table></div>'
        '<h2 id="by-module" class="doc-h">By course module</h2>'
        '<div class="table-wrap"><table class="lecture-table"><thead><tr><th>Module</th><th>Title</th>'
        f'<th>Lectures</th><th>Now on</th></tr></thead><tbody>{mod_rows}</tbody></table></div>'
    )
    pages.append({
        "serial": "Finder", "title": "Lecture finder", "slug": LECTURES,
        "source": {"book": "course/CCA-F_Course_Content_Guide.docx", "sheet": "lecture index"},
        "html": '<div class="course-part is-standalone">' + html_ + "</div>",
        "toc": [{"id": "by-lecture", "text": "By lecture", "level": 1}, {"id": "by-module", "text": "By course module", "level": 1}],
        "blocks": [{"kind": "prose", "rows": [], "lines": [lead]}] + blocks,
    })
    for i, p in enumerate(pages):
        p.update({"index": first_index + i, "group": group, "sort": (9, i + 1), "workflows": []})
    return pages
