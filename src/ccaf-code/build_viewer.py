"""Build the CCAF Code Explorer into site/.

    python build_viewer.py

Reads:
    toc.json      the exam syllabus: 5 domains -> 55 topics, each pointing at a file or folder in repo/
    repo/         the example repository (real files you can open in VS Code)
    viewer.html   the three-pane page (file tree | code | table of contents)

Writes:
    site/index.html          viewer.html with the toc and every repo file embedded as JSON
    site/ccaf-examples.zip   repo/ as a zip, for opening in an editor

build.py (repo root) runs this and copies site/ to _site/ccaf-code/. Standard library only.
Exits 1 if a topic points at a path that doesn't exist, the syllabus doesn't have 55 topics, or a file
holds exam notes (WHAT THE EXAM TESTS, KEY IDEAS, a Distractor) or a topic id: the examples are real code.
"""
from __future__ import annotations

import json
import re
import sys
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE / "repo"
SITE = HERE / "site"
TOPICS = 55
TEXT_TYPES = {".py", ".md", ".json", ".jsonl", ".yml", ".yaml", ".sh", ".txt", ".toml", ".cfg", ".ini", ""}
SKIP_DIRS = {"__pycache__", ".pytest_cache", ".mypy_cache"}
ZIP_ROOT = "ccaf-examples"
# The examples are real code: the exam's notes and topic ids live in the library (cheat sheets, assessments), once.
EXAM_TEXT = re.compile(r"WHAT THE EXAM TESTS|KEY IDEAS|Distractor:|^\s*Topic \d\.\d+ \u00b7 |^\s*Domain \d \u00b7 .*\(\d+%\)", re.M)
ZIP_TIME = (2026, 1, 1, 0, 0, 0)  # fixed, so the zip only changes when a file does


def repo_files() -> list[Path]:
    files = []
    for p in sorted(REPO.rglob("*")):
        rel = p.relative_to(REPO)
        if p.is_file() and not SKIP_DIRS.intersection(rel.parts) and not p.name.endswith((".pyc", ".pyo")):
            files.append(p)
    return files


def embed(data: object) -> str:
    """JSON safe to sit inside <script>: no '<' (so no </script>), and no quote marks that
    build.py's href/src/id scanner could read as attributes of the page."""
    text = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
    return text.replace("<", "\\u003c").replace(">", "\\u003e").replace("'", "\\u0027").replace("&", "\\u0026")


def main() -> int:
    toc = json.loads((HERE / "toc.json").read_text(encoding="utf-8"))
    problems: list[str] = []
    files = repo_files()
    paths = {f.relative_to(REPO).as_posix() for f in files}
    folders = {"/".join(p.split("/")[:i]) for p in paths for i in range(1, p.count("/") + 1)}

    count = 0
    for d in toc["domains"]:
        if d["path"] not in folders:
            problems.append(f"domain {d['id']}: folder {d['path']} not found in repo/")
        for t in d["topics"]:
            count += 1
            t["path"] = f"{d['path']}/{t['path']}"
            t["kind"] = "file" if t["path"] in paths else "folder" if t["path"] in folders else None
            if t["kind"] is None:
                problems.append(f"topic {t['id']}: {t['path']} not found in repo/")
    if count != TOPICS:
        problems.append(f"syllabus has {count} topics, expected {TOPICS}")

    embedded: dict[str, str] = {}
    for f in files:
        rel = f.relative_to(REPO).as_posix()
        if f.suffix.lower() in TEXT_TYPES:
            embedded[rel] = f.read_text(encoding="utf-8")
            if m := EXAM_TEXT.search(embedded[rel]):
                problems.append(f"repo/{rel}:{embedded[rel].count(chr(10), 0, m.start()) + 1}: exam text or a topic id in the code ({m[0].strip()!r})")
        else:
            embedded[rel] = f"(binary file, {f.stat().st_size} bytes: download the repo to open it)"

    if problems:
        for p in problems:
            print("error:", p)
        return 1

    SITE.mkdir(exist_ok=True)
    page = (HERE / "viewer.html").read_text(encoding="utf-8")
    page = page.replace("__DATA__", embed({"toc": toc, "files": embedded, "zip": f"/ccaf-code/{ZIP_ROOT}.zip"}))
    (SITE / "index.html").write_text(page, encoding="utf-8")

    with zipfile.ZipFile(SITE / f"{ZIP_ROOT}.zip", "w", zipfile.ZIP_DEFLATED) as z:
        for f in files:
            info = zipfile.ZipInfo(f"{ZIP_ROOT}/{f.relative_to(REPO).as_posix()}", ZIP_TIME)
            info.external_attr = (0o755 if f.suffix == ".sh" else 0o644) << 16
            info.compress_type = zipfile.ZIP_DEFLATED
            z.writestr(info, f.read_bytes())

    lines = sum(t.count("\n") + 1 for t in embedded.values())
    print(f"topics: {count} · files: {len(files)} · lines: {lines} · folders: {len(folders)}")
    print(f"wrote {SITE / 'index.html'} and {ZIP_ROOT}.zip")
    return 0


if __name__ == "__main__":
    sys.exit(main())
