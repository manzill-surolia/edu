"""Shared URL rules for every library built into edu.manzill.com.

Each builder keeps its own internal slugs (task-3-2, scenario-1, ...) because the
content files refer to pages by them. Only the published addresses change: a
page is published under the name of its section, the way the index names it.

    task-3-2      -> task/3b         (CCAF "Task 3.2"; AZ-700 skill/3b; AZ-305 domain/3b)
    scenario-1    -> case-study/1
    found-5       -> foundation/5    (AZ-305 Foundations)
    assessment-2  -> assessment/2
    workflow-4    -> workflow/4
    cheatsheet-3  -> cheat-sheet/3   (AZ-305 cheatsheet-0, "Cheat sheet F" -> cheat-sheet/f)
    course-extras -> course/extras, syllabus -> course/topics, lectures -> course/lectures
    mindmap       -> mindmap

Internal links have no .html, so the address bar shows /CCAF/task/3b (GitHub
Pages serves task/3b.html for it; serve.py does the same locally). Links are
relative, so a page one folder down reaches assets and other pages through ../.

The addresses published before this layout (task-3b, scenario-1, ... beside
index.html) get small redirect pages, so old bookmarks still land on the page.
"""
from __future__ import annotations

import html
import re
import shutil
from pathlib import Path

TASK = re.compile(r"^task-(\d+)-(\d+)$")
NUMBERED = {  # internal prefix -> published folder
    "scenario": "case-study",
    "found": "foundation",
    "assessment": "assessment",
    "workflow": "workflow",
    "cheatsheet": "cheat-sheet",
}
NAMED = {
    "course-extras": "course/extras",
    "syllabus": "course/topics",
    "lectures": "course/lectures",
    "cheatsheet-0": "cheat-sheet/f",
}


def flat_slug(slug: str) -> str:
    """The address a page had before section folders: task-3-2 -> task-3b, others unchanged."""
    m = TASK.match(slug)
    return f"task-{m.group(1)}{chr(96 + int(m.group(2)))}" if m else slug


def published(slug: str, task_dir: str) -> str:
    """The page's address inside its library, e.g. task-3-2 -> task/3b."""
    m = TASK.match(slug)
    if m:
        return f"{task_dir}/{m.group(1)}{chr(96 + int(m.group(2)))}"
    if slug in NAMED:
        return NAMED[slug]
    prefix, _, n = slug.rpartition("-")
    if prefix in NUMBERED and n.isdigit():
        return f"{NUMBERED[prefix]}/{n}"
    return slug


class Site:
    """One library's output folder (site/) and the URL rules for its pages."""

    def __init__(self, root: Path, slugs: list[str], task_dir: str):
        self.root = root
        self.task_dir = task_dir
        self.paths = {s: published(s, task_dir) for s in slugs}
        if len(set(self.paths.values())) != len(self.paths):
            raise SystemExit("sitekit: two pages publish to the same address")
        names = "|".join(re.escape(s) for s in sorted(slugs, key=len, reverse=True))
        # A link the builder wrote: task-3-2.html, pages/task-3-2.html, ../pages/task-3-2.html
        self._page = re.compile(rf"""(?<=["'])(?:\.\./)?(?:pages/)?({names})\.html(?=[#"'?])""")
        self._home = re.compile(r"""(?<=href=["'])(?:\.\./)?index\.html(?=[#"'])""")
        self._asset = re.compile(r"""(?:(?<=href=["'])|(?<=src=["']))(?:\.\./)?assets/""")

    def path(self, slug: str) -> str:
        return self.paths[slug]

    def file(self, slug: str) -> Path:
        return self.root / f"{self.paths[slug]}.html"

    def rewrite(self, text: str, slug: str | None = None) -> str:
        """Point every link in text at the published addresses, relative to the
        page `slug` (None: relative to the library home, as in data/*.json)."""
        up = "../" * (self.paths[slug].count("/") if slug else 0)
        text = self._page.sub(lambda m: up + self.paths[m.group(1)], text)
        text = self._home.sub(up or "./", text)
        return self._asset.sub(up + "assets/", text)

    def reset(self) -> None:
        """Remove generated output (pages, folders, data), keeping site/assets."""
        for d in self.root.iterdir():
            if d.is_dir() and d.name != "assets":
                shutil.rmtree(d)
        for f in self.root.glob("*.html"):
            f.unlink()
        (self.root / "data" / "pages").mkdir(parents=True, exist_ok=True)

    @staticmethod
    def write(path: Path, text: str) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")

    def write_redirects(self) -> int:
        """Redirect pages for the old flat addresses (task-3b -> task/3b) and for
        each section folder on its own (task/ -> the library home). Returns how many."""
        n = 0
        for slug, new in self.paths.items():
            old = flat_slug(slug)
            if old != new and not (self.root / f"{old}.html").exists():
                self.write(self.root / f"{old}.html", redirect_page(new))
                n += 1
        for folder in {p.split("/")[0] for p in self.paths.values() if "/" in p}:
            index = self.root / folder / "index.html"
            if not index.exists():
                self.write(index, redirect_page("../"))
                n += 1
        return n


def redirect_page(to: str) -> str:
    """A page that sends the reader on to `to`, keeping any #anchor."""
    t = html.escape(to)
    return (
        '<!DOCTYPE html>\n<html lang="en"><head><meta charset="utf-8">\n'
        f'<title>Moved</title><meta name="robots" content="noindex">\n'
        f'<link rel="canonical" href="{t}">\n'
        f'<script>location.replace({to!r} + location.hash)</script>\n'
        f'<meta http-equiv="refresh" content="0; url={t}">\n'
        f'</head><body><p>This page has moved: <a href="{t}">{t}</a></p></body></html>\n'
    )
