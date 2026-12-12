"""Shared URL rules for every library built into edu.manzill.com.

The rules are written up for people in URLS.md at the repo root; keep the two
in step. In short, each builder keeps its own internal slugs (task-3-2, found-5,
scenario-1, ...) because the content files refer to pages by them, and only the
published addresses follow the pattern:

    task-X-Y      -> <page name>/d<X>/<X><letter>   task-3-1 "Backup and disaster recovery"
                                                     -> backup-and-disaster-recovery/d3/3a
    found-N       -> <page name>/foundations/f<N>   found-5 "Microsoft Cloud Adoption Framework"
                                                     -> microsoft-cloud-adoption-framework/foundations/f5
    scenario-N    -> case-study/N
    assessment-N  -> assessment/N
    workflow-N    -> workflow/N
    cheatsheet-N  -> cheat-sheet/N                  (cheatsheet-0, the foundations sheet -> cheat-sheet/f)
    course-extras -> course/extras, syllabus -> course/topics, lectures -> course/lectures
    mindmap       -> mindmap

The page name is the page's title in lowercase, `&` read as "and", and every run
of other characters turned into one hyphen (`name_slug`).

Internal links have no .html, so the address bar shows the clean address (GitHub
Pages serves backup-and-disaster-recovery/d3/3a.html for it; serve.py does the
same locally). Links are relative, so a page three folders down reaches assets
and other pages through ../../../.

Addresses published earlier (task-3a beside index.html, then task/3a, skill/3a,
domain/3a, foundation/5) are each page's `aliases`: they get redirect pages, so
old bookmarks still land on the page.
"""
from __future__ import annotations

import html
import re
import shutil
import unicodedata
from pathlib import Path

TASK = re.compile(r"^task-(\d+)-(\d+)$")
FOUNDATION = re.compile(r"^found-(\d+)$")
NUMBERED = {  # internal prefix -> published folder
    "scenario": "case-study",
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


def letter(n: int) -> str:
    """The minor number as a letter: 1 -> a, 2 -> b."""
    if not 1 <= n <= 26:
        raise SystemExit(f"sitekit: task number {n} has no letter (1-26)")
    return chr(96 + n)


def name_slug(title: str) -> str:
    """A page title as a lowercase address part:
    "Design network solutions" -> design-network-solutions,
    "Configure CLAUDE.md Files ... Scoping, and ..." -> configure-claude-md-files-...-scoping-and-...,
    "Multi-Step Workflows with Enforcement & Handoff Patterns" -> ...-enforcement-and-handoff-patterns."""
    s = unicodedata.normalize("NFKD", title).encode("ascii", "ignore").decode()
    s = re.sub(r"[^a-z0-9]+", "-", s.lower().replace("&", " and ")).strip("-")
    if not s:
        raise SystemExit(f"sitekit: title {title!r} gives an empty page name")
    return s


# Top-level names a topic page's name may not take: the fixed sections, the
# library's own folders and files, and the folders of earlier addresses.
RESERVED = {"case-study", "assessment", "workflow", "cheat-sheet", "course", "mindmap", "assets", "data",
            "index", "pages", "task", "skill", "domain", "foundation", "foundations"}


def topic_name(title: str) -> str:
    name = name_slug(title)
    if name in RESERVED or re.fullmatch(r"d\d+|(task|scenario|found|assessment|workflow|cheatsheet)-.*", name):
        raise SystemExit(f"sitekit: page name {name!r} clashes with a reserved address; retitle the page")
    return name


def flat_slug(slug: str) -> str:
    """The address a page had first, beside index.html: task-3-2 -> task-3b, others unchanged."""
    m = TASK.match(slug)
    return f"task-{m.group(1)}{letter(int(m.group(2)))}" if m else slug


def published(slug: str, title: str) -> str:
    """The page's address inside its library, e.g. task-3-1 -> backup-and-disaster-recovery/d3/3a."""
    m = TASK.match(slug)
    if m:
        return f"{topic_name(title)}/d{m.group(1)}/{m.group(1)}{letter(int(m.group(2)))}"
    m = FOUNDATION.match(slug)
    if m:
        return f"{topic_name(title)}/foundations/f{m.group(1)}"
    if slug in NAMED:
        return NAMED[slug]
    prefix, _, n = slug.rpartition("-")
    if prefix in NUMBERED and n.isdigit():
        return f"{NUMBERED[prefix]}/{n}"
    return slug


def aliases(slug: str, legacy_task_dir: str) -> list[str]:
    """Addresses this page was published at before (12 Dec 2026): flat (task-3a,
    scenario-1, found-5, ...) and then section folders (task/3a, skill/3a or
    domain/3a by library, foundation/5). The current address is not included."""
    out = [flat_slug(slug)]
    m = TASK.match(slug)
    if m:
        out.append(f"{legacy_task_dir}/{m.group(1)}{letter(int(m.group(2)))}")
    m = FOUNDATION.match(slug)
    if m:
        out.append(f"foundation/{m.group(1)}")
    return out


class Site:
    """One library's output folder (site/) and the URL rules for its pages."""

    def __init__(self, root: Path, titles: dict[str, str], legacy_task_dir: str):
        """titles: every page's internal slug -> its title. legacy_task_dir: the
        folder this library's task pages had before d<N>/ (task, skill or domain)."""
        self.root = root
        self.paths = {s: published(s, t) for s, t in titles.items()}
        if len(set(self.paths.values())) != len(self.paths):
            raise SystemExit("sitekit: two pages publish to the same address")
        self.old = {s: [a for a in aliases(s, legacy_task_dir) if a != self.paths[s]] for s in titles}
        names = "|".join(re.escape(s) for s in sorted(titles, key=len, reverse=True))
        # A link the builder wrote: task-3-2.html, pages/task-3-2.html, ../pages/task-3-2.html
        self._page = re.compile(rf"""(?<=["'])(?:\.\./)?(?:pages/)?({names})\.html(?=[#"'?])""")
        self._home = re.compile(r"""(?<=href=["'])(?:\.\./)?index\.html(?=[#"'])""")
        self._asset = re.compile(r"""(?:(?<=href=["'])|(?<=src=["']))(?:\.\./)?assets/""")

    def path(self, slug: str) -> str:
        return self.paths[slug]

    def aliases(self, slug: str) -> list[str]:
        return self.old[slug]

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
        """Redirect pages for every alias (task-3a, task/3a -> <name>/d3/3a) and for
        each folder on its own: a folder holding one page (backup-and-disaster-recovery/,
        backup-and-disaster-recovery/d3/) leads to it, any other folder (case-study/,
        task/) to the library home. Returns how many were written."""
        n = 0
        for slug, new in self.paths.items():
            for old in self.old[slug]:
                f = self.root / f"{old}.html"
                if not f.exists():
                    self.write(f, redirect_page("../" * old.count("/") + new))
                    n += 1
        for d in sorted(p for p in self.root.rglob("*") if p.is_dir()):
            rel = d.relative_to(self.root)
            if rel.parts[0] in ("assets", "data") or (d / "index.html").exists():
                continue
            inside = [p[len(rel.as_posix()) + 1:] for p in self.paths.values() if p.startswith(rel.as_posix() + "/")]
            self.write(d / "index.html", redirect_page(inside[0] if len(inside) == 1 else "../" * len(rel.parts)))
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
