"""Build edu.manzill.com into _site/.

    python build.py            build every library, assemble _site/, check links
    python build.py --strict   also fail on any builder warning (CI runs this)

Layout of _site/:
    /            index.html, CNAME (the institute homepage, from the repo root)
    /CCAF/       src/ccaf    (exam-task library merged with the course guide)
    /AZ-305/     src/az-305
    /AZ-700/     src/az-700
    /project-kickoff   how to run a project with Claude, step by step, from src/project-workflow
    /ccaf-code   CCAF Code Explorer: the exam syllabus as an example repo (tree | code | contents),
                 built by src/ccaf-code/build_viewer.py
    /CCAF/<scenario title>/live-example<N>, /CCAF/<exercise title>/exercise<N>
                 runnable code for the exam's 6 scenarios and 4 hands-on exercises,
                 built by src/ccaf-live/build_live.py (which runs every script and checks its output)
    /CCAF/<scenario title>/live-case-studies<N>, /CCAF/<domain name>/live-domain<N>
                 the same builder: each scenario's case studies as one project per case study, and each
                 domain as one project with a program per task statement (checked against the workbooks)

Each library's builder writes its own src/<lib>/site/ (index.html, a folder
per page such as custom-slash-commands-and-skills/task3b.html (see URLS.md),
data/, assets/, and redirect pages at earlier addresses such as task-3b.html
and task/3b.html); this script copies those folders
into place, then checks the result: every internal link and #anchor resolves,
no link still uses pages/, .html or an old flat address, and no page has an
API key baked in.
"""
from __future__ import annotations

import html
import json
import posixpath
import re
import shutil
import subprocess
import sys
from pathlib import Path
from urllib.parse import unquote, urlsplit

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "_site"
sys.path.insert(0, str(ROOT / "src"))
from sitekit import flat_slug  # noqa: E402
# (folder on the site, source folder, extra builder arguments in --strict mode)
LIBRARIES = [
    ("CCAF", ROOT / "src" / "ccaf", []),
    ("AZ-305", ROOT / "src" / "az-305", ["--strict"]),
    ("AZ-700", ROOT / "src" / "az-700", []),
]
HOME_FILES = ["index.html", "CNAME", ".nojekyll"]
# The project workflow, a page to read before starting a project. Only its link leads to it.
PROJECT_WORKFLOW = ROOT / "src" / "project-workflow" / "index.html"
# The CCAF Code Explorer: every syllabus topic as a file in an example repo, browsed in three panes.
CODE_EXPLORER = ROOT / "src" / "ccaf-code"
# Runnable code for the CCAF scenarios and exercises, published inside /CCAF/.
CCAF_LIVE = ROOT / "src" / "ccaf-live"
# The ids a builder uses for a baked-in AI key; none may reach the public site.
KEY_IDS = ("ccaf-config", "az-config", "az700-config")
# Builder report lines that mean something needs fixing.
WARNING = re.compile(r"warning:|Traceback")

# Addresses used before section folders (task-3b, scenario-1, ...): only the
# redirect pages may still exist there, and nothing may link to them.
OLD_ADDRESS = re.compile(
    r"(?:^|\.\./|^/[^/]+/)(?:task-\d+(?:-\d+|[a-z])|scenario-\d+|found-\d+|assessment-\d+|workflow-\d+"
    r"|cheatsheet-\d+|course-extras|syllabus|lectures)$"
)

HREF = re.compile(r"""\s(?:href|src)=["']([^"']*)["']""")
DATA_HREF = re.compile(r'"href":\s*"(/CCAF/[^"]+)"')  # the exam tasks a live page links to, in its JSON
PROJECT = re.compile(r'<script[^>]*id="explorer-data"[^>]*>(.*?)</script>', re.S)  # a code page's files, opened with #/<path>
ID = re.compile(r"""\sid=["']([^"']+)["']""")


def run_builders(strict: bool) -> list[str]:
    problems: list[str] = []
    builders = [(name, src, [sys.executable, "build_site.py", *(extra if strict else [])]) for name, src, extra in LIBRARIES]
    builders.append(("ccaf-code", CODE_EXPLORER, [sys.executable, "build_viewer.py"]))
    builders.append(("ccaf-live", CCAF_LIVE, [sys.executable, "build_live.py"]))
    for name, src, args in builders:
        res = subprocess.run(args, cwd=src, capture_output=True, text=True, encoding="utf-8")
        report = res.stdout + res.stderr
        print(f"--- {name}\n{report.rstrip()}")
        if res.returncode:
            problems.append(f"{name}: {Path(args[1]).name} exited {res.returncode}")
        if strict:
            problems += [f"{name}: {line.strip()}" for line in report.splitlines() if WARNING.search(line)]
    return problems


def kickoff_page() -> str:
    """The project guide, inside the CCAF library's frame: the library's left menu, taken from its built home
    page so it never goes stale, goes where the guide has its <!-- CCAF-NAV --> marker. The menu's links are
    relative to /CCAF/, so they become absolute, and the guide's own entry (Guides group) is marked current."""
    page = PROJECT_WORKFLOW.read_text(encoding="utf-8")
    home = (ROOT / "src" / "ccaf" / "site" / "index.html").read_text(encoding="utf-8")
    m = re.search(r'<nav class="rail rail-left"[^>]*>\s*<div class="rail-inner">(.*?)</div>\s*</nav>', home, re.S)
    if not m or "<!-- CCAF-NAV -->" not in page:
        sys.exit("error: cannot put the CCAF menu into the project guide (menu or marker not found)")
    nav = re.sub(r'href="(?!/|https?:|#|mailto:)([^"]*)"', r'href="/CCAF/\1"', m.group(1))
    nav = nav.replace('class="nav-link" href="/project-kickoff/"', 'class="nav-link is-current" aria-current="page" href="/project-kickoff/"')
    return page.replace("<!-- CCAF-NAV -->", nav)


def assemble() -> None:
    shutil.rmtree(OUT, ignore_errors=True)
    OUT.mkdir()
    for f in HOME_FILES:
        if (ROOT / f).exists():
            shutil.copy2(ROOT / f, OUT / f)
    for name, src, _ in LIBRARIES:
        shutil.copytree(src / "site", OUT / name)
    (OUT / "project-kickoff").mkdir()
    (OUT / "project-kickoff" / "index.html").write_text(kickoff_page(), encoding="utf-8")
    shutil.copytree(CODE_EXPLORER / "site", OUT / "ccaf-code")
    # A scenario's folder already holds its page, so the live example goes in beside it.
    shutil.copytree(CCAF_LIVE / "site", OUT / "CCAF", dirs_exist_ok=True)


NOT_FOUND = """<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Page not found · AI Education</title><meta name="robots" content="noindex">
<script>
// GitHub Pages serves this page for any address it can't find. Send the reader on
// when the address names a page the libraries publish: an old or mistyped form
// (task-3-2, pages/task-3-2.html, task-3b, task/3b, a trailing slash, other
// letter case, an out-of-date page name before /skill3c) goes to its current
// address, keeping the #anchor.
(function () {
  var MAP = __MAP__;
  var path = location.pathname, parts = path.replace(/^\/+/, "").split("/");
  var lib = parts.shift() || "", key = null;
  for (var k in MAP) if (k.toLowerCase() === lib.toLowerCase()) key = k;
  if (!key) return;
  var rest = parts.join("/").replace(/\/+$/, "").replace(/\.html$/i, "").replace(/^pages\//i, "").toLowerCase();
  var to = rest === "" || rest === "index" ? "" : MAP[key][rest];
  // A page name that is out of date: find the page by its last part (skill3c,
  // case-study5, or 3c from the older <name>/d3/3c form).
  var last = rest.split("/").pop();
  if (to === undefined && rest.indexOf("/") > 0) to = MAP[key]["id:" + last];
  if (to === undefined) return;
  var url = "/" + key + "/" + to;
  if (url !== path) location.replace(url.indexOf("#") < 0 ? url + location.search + location.hash : url);
})();
</script>
<style>
  :root { color-scheme: light dark; --bg: #f6f7fb; --ink: #1c2140; --soft: #545b7a; --accent: #0f766e; }
  @media (prefers-color-scheme: dark) { :root { --bg: #0f1115; --ink: #e8eaed; --soft: #a3adba; --accent: #4fd1c0; } }
  body { margin: 0; min-height: 100vh; display: grid; place-items: center; background: var(--bg); color: var(--ink);
         font: 17px/1.6 system-ui, -apple-system, "Segoe UI", Roboto, sans-serif; }
  main { max-width: 34rem; padding: 32px 24px; }
  h1 { font-size: 1.8rem; margin: 0 0 8px; }
  p { color: var(--soft); margin: 0 0 20px; }
  ul { list-style: none; padding: 0; margin: 0; display: flex; flex-wrap: wrap; gap: 8px 20px; }
  a { color: var(--accent); font-weight: 600; text-decoration: none; }
  a:hover { text-decoration: underline; }
</style>
</head><body><main>
<h1>Page not found</h1>
<p>This address doesn't match a page. Pick up from one of these:</p>
<ul>
  <li><a href="/">AI Education home</a></li>
  <li><a href="/CCAF/">CCAF</a></li>
  <li><a href="/AZ-305/">AZ-305</a></li>
  <li><a href="/AZ-700/">AZ-700</a></li>
</ul>
</main></body></html>
"""


OLD_TOPIC = re.compile(r"/(?:d\d+|foundations)/([^/]+)$")  # <name>/d3/3c, <name>/foundations/f5


def write_not_found() -> None:
    """_site/404.html, with every page's current address under its older names."""
    names: dict[str, dict[str, str]] = {}
    for name, _, _ in LIBRARIES:
        index = json.loads((OUT / name / "data" / "index.json").read_text(encoding="utf-8"))
        m = names[name] = {}
        for p in index:
            for old in (p["slug"], flat_slug(p["slug"]), p["href"], *p.get("aliases", [])):
                m[old.lower()] = p["href"]
            # <page name>/skill3c: found by its last part even if the name part is out of date
            if "/" in p["href"] and not p["href"].startswith("course/"):
                m["id:" + p["href"].split("/")[-1]] = p["href"]
            for old in p.get("aliases", []):
                if "/live-" in p["href"] and "/" in old:  # a page that a code page replaced: also by its last part (task5a)
                    m["id:" + old.split("/")[-1].lower()] = p["href"]
                topic = OLD_TOPIC.search(old)
                if topic:
                    m["id:" + topic.group(1)] = p["href"]
    for f in (CCAF_LIVE / "site").rglob("*.html"):
        if f.name != "index.html":
            href = f.relative_to(CCAF_LIVE / "site").with_suffix("").as_posix()
            names["CCAF"][href.lower()] = names["CCAF"]["id:" + f.stem.lower()] = href
    (OUT / "404.html").write_text(
        NOT_FOUND.replace("__MAP__", json.dumps(names, separators=(",", ":"), sort_keys=True)), encoding="utf-8"
    )


def is_redirect(f: Path) -> bool:
    return f.suffix == ".html" and "<title>Moved</title>" in f.read_text(encoding="utf-8")


def target_file(base: Path, path: str) -> Path | None:
    """The file a link points at, the way GitHub Pages resolves it."""
    p = (OUT / path.lstrip("/")) if path.startswith("/") else (base.parent / path)
    candidates = [p / "index.html"] if path.endswith("/") or path in ("", ".", "./") else [p, p.with_name(p.name + ".html"), p / "index.html"]
    for c in candidates:
        c = c.resolve()
        if c.is_file() and OUT in c.parents:
            return c
    return None


def check_links() -> list[str]:
    problems: list[str] = []
    ids: dict[Path, set[str]] = {}
    projects: dict[Path, tuple[str, ...]] = {}

    def has_file(f: Path, name: str) -> bool:
        """Does this code page (a live project or the Code Explorer) hold a file or folder of this name?"""
        if f not in projects:
            data = PROJECT.search(f.read_text(encoding="utf-8"))
            projects[f] = tuple(json.loads(data[1])["files"]) if data else ()
        return any(x == name or x.startswith(name.rstrip("/") + "/") for x in projects[f])

    def ids_of(f: Path) -> set[str]:
        if f not in ids:
            ids[f] = {html.unescape(i) for i in ID.findall(f.read_text(encoding="utf-8"))}
        return ids[f]

    pages = sorted(OUT.rglob("*.html"))
    for f in pages:
        text = f.read_text(encoding="utf-8")
        rel = f.relative_to(OUT)
        redirect_page = "<title>Moved</title>" in text
        if any(f'id="{k}"' in text for k in KEY_IDS):
            problems.append(f"{rel}: has a baked-in API key")
        for raw in HREF.findall(text) + (DATA_HREF.findall(text) if 'id="explorer-data"' in text else []):
            url = html.unescape(raw)
            parts = urlsplit(url)
            if parts.scheme or url.startswith("//"):
                continue  # external (https:, tel:, mailto:, data:)
            path, frag = unquote(parts.path), unquote(parts.fragment)
            if path.endswith(".html") or "/pages/" in f"/{path}" or OLD_ADDRESS.search(posixpath.normpath(path) if path else ""):
                problems.append(f"{rel}: old-style link {url}")
            if path.endswith((".css", ".js")):
                asset = OUT / path.lstrip("/") if path.startswith("/") else (f.parent / path).resolve()
                if not asset.is_file():
                    problems.append(f"{rel}: missing asset {url}")
                continue
            target = f if not path else target_file(f, path)
            if target is None:
                problems.append(f"{rel}: broken link {url}")
            elif target != f and not redirect_page and target.name != "index.html" and is_redirect(target):
                problems.append(f"{rel}: links to a redirect page {url}")
            elif frag.startswith("/"):
                if not has_file(target, frag[1:]):
                    problems.append(f"{rel}: no such file in that project {url}")
            elif frag and frag not in ids_of(target):
                problems.append(f"{rel}: missing anchor {url}")
    print(f"links: {len(pages)} pages checked, {len(problems)} problems")
    return problems


def main() -> int:
    strict = "--strict" in sys.argv[1:]
    problems = run_builders(strict)
    assemble()
    write_not_found()
    problems += check_links()
    for p in problems[:200]:
        print("problem:", p)
    if len(problems) > 200:
        print(f"... and {len(problems) - 200} more")
    print(f"output: {OUT}")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
