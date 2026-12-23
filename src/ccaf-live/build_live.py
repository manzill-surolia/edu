"""Build the CCAF live examples (6 exam scenarios) and hands-on exercises (4) into site/.

    python build_live.py                      build all ten pages
    python build_live.py --only scenarios/1   check and build one (what an author runs)
    python build_live.py --sync               copy common/ into every repo/ first

Reads, for each scenarios/N/ and exercises/N/:
    pages.json    title, intro, and per code page: id, title, path, run, problem, solution, lanes, topics, trap
    repo/         the example repository (real files; also the download)
  and live.html   the page template
      common/     .env.example, .gitignore, claude_env.py, requirements.txt: every repo/ holds the same copies,
                  because each repo/ must work on its own once downloaded
      ../ccaf/site/assets/app.css   the animated flow's styles, taken from there so both always match
      ../ccaf-code/toc.json         the syllabus topics that pages link to

Writes site/<page name>/live-example<N>.html or exercise<N>.html, and a .zip of repo/ beside it. build.py
(repo root) copies site/ into _site/CCAF/.

Every code page is run here, offline, and its output is saved in the page (shown when the browser can't run
Python). The link between flow, code and output is one convention, checked below:
    - the code has a comment "# Step n: why" for every step n of the flow;
    - the run prints at least one line that starts with "[n]" for every step n.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from sitekit import name_slug, redirect_page  # noqa: E402

SITE = HERE / "site"
COMMON = HERE / "common"
KINDS = {"scenarios": {"label": "live-example", "count": 6, "pages": 6, "prefix": "S"},
         "exercises": {"label": "exercise", "count": 4, "pages": 5, "prefix": "E"}}
SKIP_DIRS = {"__pycache__", ".pytest_cache", ".venv"}
ZIP_TIME = (2026, 1, 1, 0, 0, 0)
KEY = re.compile(r"sk-ant-[A-Za-z0-9_-]{8,}")
LEFTOVER = re.compile(r'/home/user/|/root/|/tmp/claude|"(machineID|userID|sessionId)"')  # written by a test run, not by an author
STEP = re.compile(r"^\s*(#|//|<!--)\s*Step (\d+):\s*(.*)$")
FIELDS = ("id", "title", "path", "run", "problem", "solution", "lanes", "topics", "trap")
# The offline run must work in the browser too, where these don't exist: importing one fails the build.
RUNNER = """
import runpy, sys, asyncio
for name in ("anthropic", "claude_agent_sdk", "mcp", "pydantic", "subprocess", "requests"):
    sys.modules[name] = None
def no_loop(*a, **k):
    raise RuntimeError("asyncio.run does not work in the browser: keep it behind --live")
asyncio.run = no_loop
sys.argv = sys.argv[1:]
sys.path[0] = __import__("os").path.dirname(__import__("os").path.abspath(sys.argv[0]))
runpy.run_path(sys.argv[0], run_name="__main__")
"""


def repo_files(repo: Path) -> list[Path]:
    return [p for p in sorted(repo.rglob("*")) if p.is_file() and not SKIP_DIRS.intersection(p.relative_to(repo).parts)]


def embed(data: object) -> str:
    """JSON safe inside <script>, and with no quote marks build.py's link scanner could read as attributes."""
    s = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
    return s.replace("<", "\\u003c").replace(">", "\\u003e").replace("'", "\\u0027").replace("&", "\\u0026")


def find_steps(files: dict[str, str], page: dict) -> tuple[dict[int, dict], list[str]]:
    """Where each flow step happens: {n: {file, from, to, text}}. A step's block is its comment and the code under
    it, up to the first blank line."""
    steps: dict[int, dict] = {}
    problems = []
    for rel, body in files.items():
        if rel != page["path"] and not rel.startswith(page["path"] + "/"):
            continue
        lines = body.splitlines()
        for i, line in enumerate(lines):
            m = STEP.match(line)
            if not m:
                continue
            mark, n, words = m.group(1), int(m.group(2)), [m.group(3)]
            if n in steps:
                problems.append(f"{page['id']}: 'Step {n}:' appears twice ({steps[n]['file']}:{steps[n]['from']} and {rel}:{i + 1})")
                continue
            j = i + 1
            while mark != "<!--" and j < len(lines) and lines[j].strip().startswith(mark) and not STEP.match(lines[j]):
                words.append(lines[j].strip()[len(mark):].strip())
                j += 1
            while j < len(lines) and lines[j].strip() and not STEP.match(lines[j]):
                j += 1
            steps[n] = {"file": rel, "from": i + 1, "to": j, "text": " ".join(w for w in words if w).replace("-->", "").strip()}
    return steps, problems


def run_page(repo: Path, page: dict) -> tuple[str, list[str]]:
    """Run the page offline, twice, in throwaway copies. Returns its output and any problems."""
    outs, problems = [], []
    for seed in ("1", "2"):
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp) / "repo"
            shutil.copytree(repo, work, ignore=shutil.ignore_patterns(*SKIP_DIRS))
            env = {k: v for k, v in os.environ.items() if not k.startswith(("ANTHROPIC_", "CLAUDE_"))}
            env |= {"PYTHONHASHSEED": seed, "PYTHONDONTWRITEBYTECODE": "1", "PYTHONUTF8": "1"}
            try:
                res = subprocess.run([sys.executable, "-c", RUNNER, page["run"]], cwd=work, env=env, timeout=30,
                                     capture_output=True, text=True, encoding="utf-8", stdin=subprocess.DEVNULL)
            except subprocess.TimeoutExpired:
                return "", [f"{page['id']}: {page['run']} ran for more than 30 seconds"]
            if res.returncode:
                return res.stdout, [f"{page['id']}: {page['run']} exited {res.returncode}\n{res.stderr.strip()[-1500:]}"]
            outs.append(res.stdout)
    if outs[0] != outs[1]:
        problems.append(f"{page['id']}: two runs printed different output (random, time, or set order)")
    return outs[0], problems


def check_page(page: dict, kind: str, files: dict[str, str], out: str, topics: dict) -> list[str]:
    pid = page["id"]
    problems = [f"{pid}: pages.json has no {f!r}" for f in FIELDS if not page.get(f)]
    if problems:
        return problems
    lanes = page["lanes"]
    if not 1 <= len(lanes) <= 4 or any(not 1 <= len(l["steps"]) <= 6 for l in lanes):
        problems.append(f"{pid}: a flow has 1-4 lanes of 1-6 steps")
    for l in lanes:
        if len(l.get("label", "")) > 24 or (len(lanes) > 1 and not l.get("label")):
            problems.append(f"{pid}: every lane needs a label of at most 24 characters: {l.get('label')!r}")
        problems += [f"{pid}: flow step over 42 characters: {s!r}" for s in l["steps"] if len(s) > 42]
    total = sum(len(l["steps"]) for l in lanes)
    found, dup = find_steps(files, page)
    problems += dup
    printed = {int(m) for m in re.findall(r"^\[(\d+)\]", out, re.M)}
    for n in range(1, total + 1):
        if n not in found:
            problems.append(f"{pid}: no '# Step {n}:' comment in {page['path']}")
        elif not found[n]["text"]:
            problems.append(f"{pid}: 'Step {n}:' has no explanation")
        if n not in printed:
            problems.append(f"{pid}: the run prints no line starting with [{n}]")
    problems += [f"{pid}: [{n}] or 'Step {n}:' has no step in the flow" for n in sorted((printed | set(found)) - set(range(1, total + 1)))]
    problems += [f"{pid}: topic {t} is not in ccaf-code/toc.json" for t in page["topics"] if t not in topics]
    if kind == "exercises" and not re.search(r"^PASS\b", out, re.M):
        problems.append(f"{pid}: the run prints no PASS line")
    if re.search(r"^FAIL\b", out, re.M):
        problems.append(f"{pid}: the run prints a FAIL line")
    # "live" in pages.json: false when the page never calls Claude, or a sentence when --live needs explaining.
    own = "\n".join(b for r, b in files.items() if r == page["path"] or r.startswith(page["path"] + "/"))
    own += "".join(files.get(f"{m}.py", "") for m in re.findall(r"^\s*(?:from|import) (\w+)", own, re.M) if m != "claude_env")
    if page.get("live", True) is not False and not re.search(r"get_client\(|\bLIVE\b|require_key\(", own):
        problems.append(f"{pid}: this page never calls Claude: say \"live\": false in pages.json")
    longest = max((len(x) for x in out.splitlines()), default=0)
    if longest > 140 or out.count("\n") > 90:
        problems.append(f"{pid}: output is too big for the terminal pane ({out.count(chr(10))} lines, longest {longest}; limits 90 and 140)")
    page["steps"] = {str(n): s for n, s in sorted(found.items())}
    return problems


def build(kind: str, n: int, pool: ThreadPoolExecutor, topics: dict, template: str) -> tuple[list[str], str]:
    spec, src = KINDS[kind], HERE / kind / str(n)
    repo, where = src / "repo", f"{kind}/{n}"
    if not (src / "pages.json").is_file():
        return [f"{where}: no pages.json"], ""
    data = json.loads((src / "pages.json").read_text(encoding="utf-8"))
    problems = []
    for f in COMMON.iterdir():
        if f.is_file() and (not (repo / f.name).is_file() or (repo / f.name).read_bytes() != f.read_bytes()):
            problems.append(f"{where}: repo/{f.name} differs from common/{f.name} (run build_live.py --sync)")
    paths = repo_files(repo)
    files = {}
    for p in paths:
        rel = p.relative_to(repo).as_posix()
        if p.name == ".env":
            problems.append(f"{where}: repo/{rel} must not exist here (it is where a key goes)")
            continue
        files[rel] = p.read_text(encoding="utf-8")
        if KEY.search(files[rel]):
            problems.append(f"{where}: repo/{rel} has something that looks like a real API key")
        if LEFTOVER.search(files[rel]):
            problems.append(f"{where}: repo/{rel} looks like a leftover of a test run (local paths or machine ids)")
    if "README.md" not in files:
        problems.append(f"{where}: repo/README.md is missing")
    pages = data.get("pages", [])
    if len(pages) != spec["pages"]:
        problems.append(f"{where}: {len(pages)} pages, expected {spec['pages']}")
    ok = []
    for i, page in enumerate(pages, 1):
        want = f"{spec['prefix']}{n}.{i}"
        if page.get("id") != want:
            problems.append(f"{where}: page {i} should have id {want}")
        if page.get("run") not in files or not (page.get("path") in files or any(f.startswith(f"{page.get('path')}/") for f in files)):
            problems.append(f"{want}: path {page.get('path')!r} or run {page.get('run')!r} not found in repo/")
        else:
            ok.append(page)
    for page, (out, bad) in zip(ok, pool.map(lambda p: run_page(repo, p), ok)):
        page["output"] = out
        problems += bad or check_page(page, kind, files, out, topics)
        page["topics"] = [topics[t] for t in page.get("topics", []) if t in topics]
    if problems:
        return problems, ""

    name, leaf = name_slug(data["title"]), f"{spec['label']}{n}"
    folder = SITE / name
    folder.mkdir(parents=True, exist_ok=True)
    label = "Scenario" if kind == "scenarios" else "Exercise"
    ids = [p["id"] for p in pages if p.get("live", True) is not False]
    data["liveIds"] = f"Pages that do call Claude: {', '.join(ids)}." if ids else ""
    data |= {"kind": kind, "n": n, "label": f"{label} {n}", "root": f"ccaf-{leaf}", "files": files,
             "zip": f"/CCAF/{name}/{leaf}.zip", "library": f"/CCAF/{name}/scenario{n}" if kind == "scenarios" else "/CCAF/"}
    html = template
    for key, value in {"__TITLE__": data["title"], "__LABEL__": data["label"], "__INTRO__": data["intro"].replace('"', "&quot;"),
                       "__ZIP__": data["zip"], "__LIBRARY__": data["library"], "__DATA__": embed(data)}.items():
        html = html.replace(key, value)
    (folder / f"{leaf}.html").write_text(html, encoding="utf-8")
    if kind == "exercises":  # the folder on its own leads to its page, as in the libraries
        (folder / "index.html").write_text(redirect_page(leaf), encoding="utf-8")
    with zipfile.ZipFile(folder / f"{leaf}.zip", "w", zipfile.ZIP_DEFLATED) as z:
        for p in paths:
            info = zipfile.ZipInfo(f"ccaf-{leaf}/{p.relative_to(repo).as_posix()}", ZIP_TIME)
            info.external_attr = (0o755 if p.suffix == ".sh" else 0o644) << 16
            info.compress_type = zipfile.ZIP_DEFLATED
            z.writestr(info, p.read_bytes())
    lines = sum(t.count("\n") for t in files.values())
    return [], f"{where}: {len(pages)} pages · {len(files)} files · {lines} lines -> {name}/{leaf}"


def main() -> int:
    args = sys.argv[1:]
    only = args[args.index("--only") + 1] if "--only" in args else None
    todo = [(k, n) for k, s in KINDS.items() for n in range(1, s["count"] + 1) if only in (None, f"{k}/{n}")]
    if not todo:
        print(f"error: --only takes scenarios/1..6 or exercises/1..4, not {only!r}")
        return 1
    if "--sync" in args:
        for k, n in todo:
            for f in COMMON.iterdir():
                if f.is_file():
                    shutil.copy2(f, HERE / k / str(n) / "repo" / f.name)
    toc = json.loads((HERE.parent / "ccaf-code" / "toc.json").read_text(encoding="utf-8"))
    topics = {t["id"]: {"id": t["id"], "title": t["title"], "path": f"{d['path']}/{t['path']}"} for d in toc["domains"] for t in d["topics"]}
    css = (HERE.parent / "ccaf" / "site" / "assets" / "app.css").read_text(encoding="utf-8")
    flow = re.search(r"/\* -+ explainers \*/\n(.*?)\n/\* -+ site-wide workflows \*/", css, re.S)
    if not flow:
        print("error: the flow styles were not found in ccaf/site/assets/app.css")
        return 1
    template = (HERE / "live.html").read_text(encoding="utf-8").replace("/*__FLOW_CSS__*/", flow.group(1))
    if only is None:
        shutil.rmtree(SITE, ignore_errors=True)
    problems = []
    with ThreadPoolExecutor(max_workers=min(8, os.cpu_count() or 4)) as pool:
        for k, n in todo:
            bad, line = build(k, n, pool, topics, template)
            problems += bad
            if line:
                print(line)
    for p in problems:
        print("error:", p)
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
