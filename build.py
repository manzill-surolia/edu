"""Build the CCAF site into _site/CCAF/.

    python build.py            build the library and the code pages, assemble _site/, check links
    python build.py --strict   also fail on any builder warning (CI runs this)

GitHub Pages serves this repo at manzill-surolia.github.io/CCAF/, so _site/ stands for the whole host and only
_site/CCAF/ is published. Layout of _site/CCAF/:
    /            src/ccaf    (home page and practice assessments)
    /<scenario title>/live-example<N>, /<exercise title>/exercise<N>
                 runnable code for the exam's 6 scenarios and 4 hands-on exercises,
                 built by src/ccaf-live/build_live.py (which runs every script and checks its output)
    /<domain name>/live-domain<N>, /<domain name>/<task name>/task<X><letter>
                 the same builder: each domain as one project with a program per task statement, and each
                 task's own page showing only its program (checked against the workbooks)
    /404.html    sends a mistyped address on to its page

Each builder writes its own src/<folder>/site/ (index.html, a folder per page such as
full-syllabus/assessment1.html (see URLS.md), data/, assets/); this script copies those folders
into place, then checks the result: every internal link and #anchor resolves,
no link uses pages/, .html or an old flat address, and no page has an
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
SITE = OUT / "CCAF"  # what is published
LIBRARY = ROOT / "src" / "ccaf"
# Runnable code for the scenarios, tasks and exercises, published inside /CCAF/.
CCAF_LIVE = ROOT / "src" / "ccaf-live"
# The homepage, on the same host but in its own repo (Climb-to-be-certified), so its file isn't here to check.
HOMEPAGE = "/Climb-to-be-certified/"
# The id the builder uses for a baked-in AI key; it may not reach the public site.
KEY_ID = "ccaf-config"
# Builder report lines that mean something needs fixing.
WARNING = re.compile(r"warning:|Traceback")

# The flat address forms (task-3b, scenario-1, ...): no page lives there now,
# so nothing may link to one.
OLD_ADDRESS = re.compile(
    r"(?:^|\.\./|^/[^/]+/)(?:task-\d+(?:-\d+|[a-z])|scenario-\d+|found-\d+|assessment-\d+|workflow-\d+"
    r"|cheatsheet-\d+)$"
)

HREF = re.compile(r"""\s(?:href|src)=["']([^"']*)["']""")
DATA_HREF = re.compile(r'"href":\s*"(/CCAF/[^"]+)"')  # the exam tasks a live page links to, in its JSON
PROJECT = re.compile(r'<script[^>]*id="explorer-data"[^>]*>(.*?)</script>', re.S)  # a code page's files, opened with #/<path>
ID = re.compile(r"""\sid=["']([^"']+)["']""")


def run_builders(strict: bool) -> list[str]:
    problems: list[str] = []
    for name, src, script in (("ccaf", LIBRARY, "build_site.py"), ("ccaf-live", CCAF_LIVE, "build_live.py")):
        res = subprocess.run([sys.executable, script], cwd=src, capture_output=True, text=True, encoding="utf-8")
        report = res.stdout + res.stderr
        print(f"--- {name}\n{report.rstrip()}")
        if res.returncode:
            problems.append(f"{name}: {script} exited {res.returncode}")
        if strict:
            problems += [f"{name}: {line.strip()}" for line in report.splitlines() if WARNING.search(line)]
    return problems


def assemble() -> None:
    shutil.rmtree(OUT, ignore_errors=True)
    shutil.copytree(LIBRARY / "site", SITE)
    # The code pages share folders with the library's pages and folder indexes.
    shutil.copytree(CCAF_LIVE / "site", SITE, dirs_exist_ok=True)


NOT_FOUND = r"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Page not found · Climb to be certified</title><meta name="robots" content="noindex">
<script>
// GitHub Pages serves this page for any address it can't find. Send the reader on when a mistyped
// form (a trailing slash, .html, other letter case) names a page, keeping the #anchor.
(function () {
  var MAP = __MAP__;
  var path = location.pathname, rest = path.replace(/^\/[^\/]*\/*/, "");
  // For a while this repo published every library: /CCAF/CCAF/..., /CCAF/AZ-305/..., /CCAF/AZ-700/...
  var nested = rest.match(/^(ccaf|az-305|az-700)(\/.*)?$/i);
  if (nested) return location.replace("/" + nested[1].toUpperCase() + (nested[2] || "/") + location.search + location.hash);
  rest = rest.replace(/\/+$/, "").replace(/\.html$/i, "").toLowerCase();
  var to = rest === "" || rest === "index" ? "" : MAP[rest];
  if (to === undefined) return;
  var url = "/CCAF/" + to;
  if (url !== path) location.replace(url + location.search + location.hash);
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
  <li><a href="/Climb-to-be-certified/">Climb to be certified: home</a></li>
  <li><a href="/CCAF/">CCAF-Architect and CCAF-Associate</a></li>
</ul>
</main></body></html>
"""


def write_not_found() -> None:
    """_site/CCAF/404.html, with every page's address under its lowercase form."""
    index = json.loads((SITE / "data" / "index.json").read_text(encoding="utf-8"))
    pages = [p["href"] for p in index]
    pages += [f.relative_to(CCAF_LIVE / "site").with_suffix("").as_posix()
              for f in (CCAF_LIVE / "site").rglob("*.html") if f.name != "index.html"]
    names = {href.lower(): href for href in pages}
    (SITE / "404.html").write_text(
        NOT_FOUND.replace("__MAP__", json.dumps(names, separators=(",", ":"), sort_keys=True)), encoding="utf-8"
    )


# What marks a redirect page (sitekit.redirect_page): a folder that leads to its page.
REDIRECT = '<meta http-equiv="refresh"'


def is_redirect(f: Path) -> bool:
    return f.suffix == ".html" and REDIRECT in f.read_text(encoding="utf-8")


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
        """Does this code page (a live project) hold a file or folder of this name?"""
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
        redirect_page = REDIRECT in text
        if f'id="{KEY_ID}"' in text:
            problems.append(f"{rel}: has a baked-in API key")
        for raw in HREF.findall(text) + (DATA_HREF.findall(text) if 'id="explorer-data"' in text else []):
            url = html.unescape(raw)
            parts = urlsplit(url)
            if parts.scheme or url.startswith("//"):
                continue  # external (https:, tel:, mailto:, data:)
            if url == HOMEPAGE:
                continue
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
    print(f"output: {SITE}")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
