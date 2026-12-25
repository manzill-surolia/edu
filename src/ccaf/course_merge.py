"""The course guide (course/, formerly the CCAF-2 site) merged into the task library.

The course is built from course/CCA-F_Course_Content_Guide.docx and its samples/
by course/build_site.py's `collect()`; this module only decides where each piece
goes. ../ccaf-live/build_live.py shows a task's lectures on its code page (their
samples are the project's course/ folder); build_site.py shows the domain weights
of the course overview on the home page (`exam_box()`).

content/course-map.json says, for every lecture (`"1A.03"`):

- `to`: the task statement that covers its topic (`task-1-1`), or "" when it fits none
  (then it is not shown anywhere).
- `use`: which parts of the lecture the task's code page shows: any of
  `description`, `explainer`, `code`. Empty means the task's own program already
  covers it as well or better, so it is left out.
- `why`: the reason for the decision (a record; the build doesn't read it).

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

E = lambda s: html.escape(s, quote=False)  # noqa: E731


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
        if m["to"] and m["to"] not in slugs:
            warn.append(f"course warning: {ref} maps to unknown page {m['to']}")
        bad = [u for u in m["use"] if u not in PARTS]
        if bad:
            warn.append(f"course warning: {ref} has unknown parts {bad}")
        if m["use"] and not m["to"]:
            warn.append(f"course warning: {ref} shows {m['use']} but goes to no task")
    return warn


def blocks_for(lec: dict, use: list[str]) -> list[dict]:
    """The lecture's blocks that the merged page shows, heading first.

    "No description provided in the course outline." (muted prose, `empty`) is
    never shown, and neither is a sample placeholder."""
    keep = {"description": ("prose", "note", "list", "table"), "explainer": ("explainer",), "code": ("code",)}
    kinds = {k for u in use for k in keep[u]}
    return [lec["lecture"]] + [b for b in lec["blocks"] if b["kind"] in kinds and not b.get("empty")]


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


# ---------------------------------------------------------------- the home page's exam box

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


def exam_box(course: dict, domain_href=None) -> str:
    """"Exam at a glance" for the library home: format, then each domain's weight
    (from the course guide's overview) with a link to its task statements
    (domain_href(n), the domain's code page)."""
    rows = "".join(
        f'<li><span class="glance-n">D{d["n"]}</span><span class="glance-name">{E(d["name"])}</span>'
        f'<span class="glance-w">{E(d["weight"])}</span>'
        + (f'<a class="glance-link" href="{domain_href(d["n"])}">Tasks</a>' if domain_href else "") + "</li>"
        for d in _weights(course)
    )
    if not rows:
        return ""
    return (
        '<section class="glance" aria-labelledby="glance-title">'
        '<h2 id="glance-title" class="glance-title">Exam at a glance</h2>'
        '<p class="glance-format">60 questions · two hours · five domains, weighted as below.</p>'
        f'<ol class="glance-list">{rows}</ol>'
        "</section>"
    )
