"""Shared URL rules for every library built into edu.manzill.com.

The rules are written up for people in URLS.md at the repo root; keep the two
in step. Each builder keeps its own internal slugs (task-3-2, found-5,
scenario-1, ...) because the content files refer to pages by them; only the
published addresses follow the pattern

    /<EXAM>/<page-name>/<label><number>

    task-X-Y      -> <name>/<item word><X><letter>   task-3-3 "Azure Front Door" (AZ-700)
                                                      -> azure-front-door/skill3c
    found-N       -> <name>/foundation<N>            microsoft-cloud-adoption-framework/foundation5
    scenario-N    -> <name>/<case word><N>           adventure-works-global-branches-with-virtual-wan/case-study5
    workflow-N    -> <name>/workflow<N>              build-a-hub-spoke-network/workflow1
    cheatsheet-N  -> <name>/cheat-sheet<N>           core-networking-infrastructure/cheat-sheet1
                     (the name drops "Domain N: "; cheatsheet-0, the foundations sheet -> foundations/cheat-sheetf)
    assessment-N  -> practice-exam/assessment<N>
    course-extras -> course/extras, syllabus -> course/topics, lectures -> course/lectures
    mindmap       -> mindmap

<item word> and <case word> are what the exam calls them (Site(item=..., case=...)):
AZ-305 domain / case-study, AZ-700 skill / case-study, CCAF task / scenario.

The page name is the page's title in lowercase, `&` read as "and", and every run
of other characters turned into one hyphen (`name_slug`).

Internal links have no .html, so the address bar shows the clean address (GitHub
Pages serves azure-front-door/skill3c.html for it; serve.py does the same
locally). Links are relative, so a page one folder down reaches assets and other
pages through ../.

Every address a page was published at before is one of its `aliases` and gets a
redirect page, so old bookmarks still land on the page.
"""
from __future__ import annotations

import html
import re
import shutil
import unicodedata
from pathlib import Path

TASK = re.compile(r"^task-(\d+)-(\d+)$")
FOUNDATION = re.compile(r"^found-(\d+)$")
NUMBERED = re.compile(r"^(scenario|assessment|workflow|cheatsheet)-(\d+)$")
FIXED = {  # pages with no number: published as they are
    "course-extras": "course/extras",
    "syllabus": "course/topics",
    "lectures": "course/lectures",
    "mindmap": "mindmap",
}
ASSESSMENT_NAME = "practice-exam"  # assessment titles list topics, so they share one name
DOMAIN_PREFIX = re.compile(r"^Domain \d+\s*[:·-]\s*", re.I)

# Top-level folders a page name may not take: the library's own folders and files,
# and the folders of earlier addresses that hold redirect pages.
RESERVED = {"assets", "data", "index", "pages", "course", "mindmap", "task", "skill", "domain", "foundation",
            "case-study", "assessment", "workflow", "cheat-sheet"}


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


def page_name(title: str) -> str:
    name = name_slug(title)
    if name in RESERVED or re.fullmatch(r"(task|scenario|found|assessment|workflow|cheatsheet)-.*", name):
        raise SystemExit(f"sitekit: page name {name!r} clashes with a reserved address; retitle the page")
    return name


def published(slug: str, title: str, item: str, case: str) -> str:
    """The page's address inside its library, e.g. task-3-3 "Azure Front Door" -> azure-front-door/skill3c.
    item / case: the words the exam uses for its domain items and case studies."""
    m = TASK.match(slug)
    if m:
        return f"{page_name(title)}/{item}{m.group(1)}{letter(int(m.group(2)))}"
    m = FOUNDATION.match(slug)
    if m:
        return f"{page_name(title)}/foundation{m.group(1)}"
    if slug in FIXED:
        return FIXED[slug]
    m = NUMBERED.match(slug)
    if m:
        kind, n = m.groups()
        if kind == "scenario":
            return f"{page_name(title)}/{case}{n}"
        if kind == "workflow":
            return f"{page_name(title)}/workflow{n}"
        if kind == "assessment":
            return f"{ASSESSMENT_NAME}/assessment{n}"
        return f"{page_name(DOMAIN_PREFIX.sub('', title))}/cheat-sheet{'f' if n == '0' else n}"
    return slug


def flat_slug(slug: str) -> str:
    """The first address a page had, beside index.html: task-3-2 -> task-3b, others unchanged."""
    m = TASK.match(slug)
    return f"task-{m.group(1)}{letter(int(m.group(2)))}" if m else slug


def aliases(slug: str, title: str, legacy_task_dir: str) -> list[str]:
    """Every address this page was published at before (all on 12 Dec 2026):
    1. flat, beside index.html: task-3c, scenario-1, found-5, assessment-1, syllabus, ...
    2. section folders: task/3c (skill/3c, domain/3c by library), foundation/5,
       case-study/1, assessment/1, workflow/1, cheat-sheet/1, cheat-sheet/f;
    3. <name>/d<X>/<X><letter> and <name>/foundations/f<N> for domain items and foundations.
    The caller drops any that equals the current address."""
    out = [flat_slug(slug)]
    m = TASK.match(slug)
    if m:
        xy = f"{m.group(1)}{letter(int(m.group(2)))}"
        out += [f"{legacy_task_dir}/{xy}", f"{name_slug(title)}/d{m.group(1)}/{xy}"]
    m = FOUNDATION.match(slug)
    if m:
        out += [f"foundation/{m.group(1)}", f"{name_slug(title)}/foundations/f{m.group(1)}"]
    m = NUMBERED.match(slug)
    if m:
        kind, n = m.groups()
        folder = {"scenario": "case-study", "cheatsheet": "cheat-sheet"}.get(kind, kind)
        out.append(f"{folder}/{'f' if kind == 'cheatsheet' and n == '0' else n}")
    return out


class Site:
    """One library's output folder (site/) and the URL rules for its pages."""

    def __init__(self, root: Path, titles: dict[str, str], item: str, case: str, legacy_task_dir: str):
        """titles: every page's internal slug -> its title. item / case: what the
        exam calls its domain items and case studies (URLS.md). legacy_task_dir:
        the folder this library's domain items had earlier (task, skill or domain)."""
        for word in (item, case):
            if not re.fullmatch(r"[a-z]+(-[a-z]+)*", word):
                raise SystemExit(f"sitekit: label {word!r} must be lowercase words joined by hyphens")
        self.root = root
        self.paths = {s: published(s, t, item, case) for s, t in titles.items()}
        if len(set(self.paths.values())) != len(self.paths):
            raise SystemExit("sitekit: two pages publish to the same address")
        self.old = {s: [a for a in dict.fromkeys(aliases(s, t, legacy_task_dir)) if a != self.paths[s]]
                    for s, t in titles.items()}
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
        """Redirect pages for every alias (task-3c, skill/3c, azure-front-door/d3/3c ->
        azure-front-door/skill3c) and for each folder on its own: a folder holding one
        page (azure-front-door/) leads to it, any other folder (case-study/, a name
        shared by a workflow and a cheat sheet) to the library home. Returns how many."""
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
