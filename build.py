"""Build edu.manzill.com into _site/.

    python build.py            build every library, assemble _site/, check links
    python build.py --strict   also fail on any builder warning (CI runs this)

Layout of _site/:
    /            index.html, CNAME (the institute homepage, from the repo root)
    /CCAF/       src/ccaf    (exam-task library merged with the course guide)
    /AZ-305/     src/az-305
    /AZ-700/     src/az-700

Each library's builder writes its own src/<lib>/site/ (index.html, a folder
per section such as task/3b.html, data/, assets/, and redirect pages for the
older flat addresses such as task-3b.html); this script copies those folders
into place, then checks the result: every internal link and #anchor resolves,
no link still uses pages/, .html or an old flat address, and no page has an
API key baked in.
"""
from __future__ import annotations

import html
import re
import shutil
import subprocess
import sys
from pathlib import Path
from urllib.parse import unquote, urlsplit

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "_site"
# (folder on the site, source folder, extra builder arguments in --strict mode)
LIBRARIES = [
    ("CCAF", ROOT / "src" / "ccaf", []),
    ("AZ-305", ROOT / "src" / "az-305", ["--strict"]),
    ("AZ-700", ROOT / "src" / "az-700", []),
]
HOME_FILES = ["index.html", "CNAME", ".nojekyll"]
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
ID = re.compile(r"""\sid=["']([^"']+)["']""")


def run_builders(strict: bool) -> list[str]:
    problems: list[str] = []
    for name, src, extra in LIBRARIES:
        args = [sys.executable, "build_site.py", *(extra if strict else [])]
        res = subprocess.run(args, cwd=src, capture_output=True, text=True, encoding="utf-8")
        report = res.stdout + res.stderr
        print(f"--- {name}\n{report.rstrip()}")
        if res.returncode:
            problems.append(f"{name}: build_site.py exited {res.returncode}")
        if strict:
            problems += [f"{name}: {line.strip()}" for line in report.splitlines() if WARNING.search(line)]
    return problems


def assemble() -> None:
    shutil.rmtree(OUT, ignore_errors=True)
    OUT.mkdir()
    for f in HOME_FILES:
        if (ROOT / f).exists():
            shutil.copy2(ROOT / f, OUT / f)
    for name, src, _ in LIBRARIES:
        shutil.copytree(src / "site", OUT / name)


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

    def ids_of(f: Path) -> set[str]:
        if f not in ids:
            ids[f] = {html.unescape(i) for i in ID.findall(f.read_text(encoding="utf-8"))}
        return ids[f]

    pages = sorted(OUT.rglob("*.html"))
    for f in pages:
        text = f.read_text(encoding="utf-8")
        rel = f.relative_to(OUT)
        if any(f'id="{k}"' in text for k in KEY_IDS):
            problems.append(f"{rel}: has a baked-in API key")
        for raw in HREF.findall(text):
            url = html.unescape(raw)
            parts = urlsplit(url)
            if parts.scheme or url.startswith("//"):
                continue  # external (https:, tel:, mailto:, data:)
            path, frag = unquote(parts.path), unquote(parts.fragment)
            if path.endswith(".html") or "/pages/" in f"/{path}" or OLD_ADDRESS.search(path):
                problems.append(f"{rel}: old-style link {url}")
            if path.endswith((".css", ".js")):
                asset = OUT / path.lstrip("/") if path.startswith("/") else (f.parent / path).resolve()
                if not asset.is_file():
                    problems.append(f"{rel}: missing asset {url}")
                continue
            target = f if not path else target_file(f, path)
            if target is None:
                problems.append(f"{rel}: broken link {url}")
            elif frag and frag not in ids_of(target):
                problems.append(f"{rel}: missing anchor {url}")
    print(f"links: {len(pages)} pages checked, {len(problems)} problems")
    return problems


def main() -> int:
    strict = "--strict" in sys.argv[1:]
    problems = run_builders(strict)
    assemble()
    problems += check_links()
    for p in problems[:200]:
        print("problem:", p)
    if len(problems) > 200:
        print(f"... and {len(problems) - 200} more")
    print(f"output: {OUT}")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
