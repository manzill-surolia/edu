"""Build the CCAF live examples (6 exam scenarios) and hands-on exercises (4) into site/.

    python build_live.py                      build all ten pages
    python build_live.py --only scenarios/1   check and build one (what an author runs)
    python build_live.py --sync               copy common/ into every repo/ first

Reads, for each scenarios/N/ and exercises/N/:
    pages.json    title, intro, links, moved, and per page: id, title, files, run, tasks, problem, solution, lanes, topics,
                  trap
    repo/         the example project (real files in real folders; also the download)
  and briefs.json the exam guide's own text of every scenario and exercise, shown word for word
      tasks.json  the exam guide's 30 task statements, each with the library page that teaches it
      live.html   the page template
      common/     .env.example, claude_env.py and explain.py: every repo/ holds the same copies, because each
                  repo/ must work on its own once downloaded
      ../ccaf/site/assets/app.css   the animated flow's styles, taken from there so both always match
      ../ccaf-code/toc.json         the syllabus topics that pages link to, and the domains' weights

Writes site/<page name>/live-example<N>.html or exercise<N>.html, and a .zip of repo/ beside it. build.py
(repo root) copies site/ into _site/CCAF/.

Every page's program is run here, offline, the way a reader runs it (python -m folder.module), and its output is
saved in the page (shown when the browser can't run Python). The project's tests are run too. The link between
flow, code and output is one convention, checked below:
    - the page's files have a comment "# Step n: why" for every step n of the flow;
    - the run prints at least one line that starts with "[n]" for every step n, and above the first of them
      1-3 comment lines ("# ...") that say why the step happens (explain.py).
AUTHORING.md has the rules for the project's folders, READMEs and exam headers, which are checked here as well.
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
FIELDS = ("id", "title", "files", "tasks", "problem", "solution", "lanes", "topics", "trap")
PACKAGES = {"anthropic": "anthropic", "claude_agent_sdk": "claude-agent-sdk", "mcp": "mcp", "jsonschema": "jsonschema"}  # import: name on PyPI
DOMAINS = {1: "Agentic Architecture & Orchestration", 2: "Tool Design & MCP Integration", 3: "Claude Code Configuration & Workflows",
           4: "Prompt Engineering & Structured Output", 5: "Context Management & Reliability"}  # the exam guide's order
SECTIONS = ("WHAT THE EXAM TESTS", "KEY IDEAS", "RUN")
TAKEN = set(sys.stdlib_module_names) | {"mcp", "anthropic", "claude_agent_sdk", "pydantic", "jsonschema"}  # not for folders
# The offline run must work in the browser too, where these don't exist: importing one fails the build.
RUNNER = """
import runpy, sys, asyncio
for name in ("anthropic", "claude_agent_sdk", "mcp", "pydantic", "subprocess", "requests"):
    sys.modules[name] = None
def no_loop(*a, **k):
    raise RuntimeError("asyncio.run does not work in the browser: keep it behind --live")
asyncio.run = no_loop
sys.argv = sys.argv[1:]
sys.path[0] = __import__("os").getcwd()  # what "python -m" does
runpy.run_module(sys.argv[0], run_name="__main__", alter_sys=True)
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
    for rel in page["files"]:
        lines = files[rel].splitlines()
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


def run_offline(repo: Path, seed: str, *args: str) -> tuple[int, str, str]:
    """Run a module the way a reader does, offline, in a throwaway copy: exit code, output, error output."""
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp) / "repo"
        shutil.copytree(repo, work, ignore=shutil.ignore_patterns(*SKIP_DIRS))
        env = {k: v for k, v in os.environ.items() if not k.startswith(("ANTHROPIC_", "CLAUDE_"))}
        env |= {"PYTHONHASHSEED": seed, "PYTHONDONTWRITEBYTECODE": "1", "PYTHONUTF8": "1"}
        try:
            res = subprocess.run([sys.executable, "-c", RUNNER, *args], cwd=work, env=env, timeout=30,
                                 capture_output=True, text=True, encoding="utf-8", stdin=subprocess.DEVNULL)
        except subprocess.TimeoutExpired:
            return 1, "", "ran for more than 30 seconds"
    return res.returncode, res.stdout, res.stderr


def run_page(repo: Path, page: dict) -> tuple[str, list[str]]:
    """Run the page's program twice. Returns its output and any problems."""
    outs = []
    for seed in ("1", "2"):
        code, out, err = run_offline(repo, seed, page["module"])
        if code:
            return out, [f"{page['id']}: python -m {page['module']} exited {code}\n{err.strip()[-1500:]}"]
        outs.append(out)
    return outs[0], [] if outs[0] == outs[1] else [f"{page['id']}: two runs printed different output (random, time, or set order)"]


def run_tests(repo: Path, where: str, least: int) -> list[str]:
    code, _, err = run_offline(repo, "1", "unittest")
    ran = re.search(r"^Ran (\d+) test", err, re.M)
    if code or not ran:
        return [f"{where}: python -m unittest failed\n{err.strip()[-1500:]}"]
    return [] if int(ran[1]) >= least else [f"{where}: {ran[1]} tests; write at least {least} (one or more per page)"]


def check_header(page: dict, files: dict[str, str], weights: dict[str, int]) -> list[str]:
    """The exam notes at the top of the page's program, in the Code Explorer's format, and the page's id on its other files."""
    problems = []
    for rel in page["files"]:
        if not rel.endswith(".py"):
            continue
        doc = re.match(r'\s*(?:r?"""\\?\n?)(.*?)"""', files[rel], re.S)
        lines = doc[1].splitlines() if doc else [""]
        if rel != page["run"]:
            if not lines[0].startswith(f"{page['id']} · "):
                problems.append(f"{rel}: its docstring should start with '{page['id']} · ' and what the file does")
            continue
        if lines[0] != f"{page['id']} · {page['title']}":
            problems.append(f"{rel}: its docstring should start with '{page['id']} · {page['title']}'")
        m = re.fullmatch(r"Domain (\d) · (.+) \((\d+)%\)", lines[1] if len(lines) > 1 else "")
        if not m or DOMAINS.get(int(m[1])) != m[2] or weights[m[2]] != int(m[3]):
            problems.append(f"{rel}: line 2 should be one of: " + ", ".join(f"'Domain {n} · {d} ({weights[d]}%)'" for n, d in DOMAINS.items()))
        elif m[1] != page["tasks"][0].split(".")[0]:
            problems.append(f"{rel}: line 2 says Domain {m[1]}, but the page's first task in pages.json is {page['tasks'][0]}")
        if long := [x for x in lines if len(x) > 76]:
            problems.append(f"{rel}: keep the exam header's lines within 76 characters, so they don't wrap in the code pane: {long[0]!r}")
        at = [lines.index(x) if x in lines else -1 for x in SECTIONS]
        if -1 in at or at != sorted(at):
            problems.append(f"{rel}: the exam header needs these lines, in this order: {', '.join(SECTIONS)}")
        elif not any("Distractor: " in x for x in lines[at[1]:at[2]]) or not any(f"python -m {page['module']}" in x for x in lines[at[2]:]):
            problems.append(f"{rel}: KEY IDEAS needs at least one 'Distractor: ' (a usual wrong answer, and why), RUN needs 'python -m {page['module']}'")
    return [f"{page['id']}: {p}" for p in problems]


def check_project(files: dict[str, str], pages: list[dict]) -> list[str]:
    """A project, not a pile of scripts: code in folders, and a README that explains each folder."""
    problems = [f"repo/{f} belongs in a folder" for f in files if "/" not in f and f.endswith(".py") and not (COMMON / f).is_file()]
    folders = sorted({"/".join(f.split("/")[:i]) for f in files for i in range(1, f.count("/") + 1)})
    for d in folders:
        if any(part.startswith(".") for part in d.split("/")):
            continue  # Claude Code would read a README there as a command, rule or agent
        if "/" not in d and d in TAKEN:
            problems.append(f"repo/{d}/ has the name of a Python module; imports would find the wrong one")
        above = files.get("/".join([*d.split("/")[:-1], "README.md"]), "")
        if f"{d}/README.md" not in files and ("/" not in d or d.split("/")[-1] + "/" not in above):
            problems.append(f"repo/{d}/ has no README.md (a sub-folder may instead be explained, as `{d.split('/')[-1]}/`, in the README above it)")
    if ".env" not in files.get(".gitignore", "").split():
        problems.append("repo/.gitignore must list .env, where the reader's key goes")
    listed = set(re.findall(r"^[\w-]+", files.get("requirements.txt", ""), re.M))
    used = {PACKAGES[m] for f, text in files.items() if f.endswith(".py") for m in re.findall(r"^\s*(?:from|import) (\w+)", text, re.M) if m in PACKAGES}
    if used != listed:
        problems.append(f"repo/requirements.txt lists {sorted(listed)}, the code imports {sorted(used)}")
    for page in pages:
        for i in range(1, page["run"].count("/") + 1):
            if (init := "/".join(page["run"].split("/")[:i]) + "/__init__.py") not in files:
                problems.append(f"repo/{init} is missing (without it an installed package of the same name would win)")
    return sorted(set(problems))


def text_links(text: str, links: dict[str, str], pages: list[dict], files: dict[str, str]) -> tuple[list[dict], list[str]]:
    """The scenario's text cut into plain and linked parts. A link's target is a page id or a path in repo/."""
    first = {p["id"]: p["files"][0] for p in pages}
    owner = {f: p["id"] for p in reversed(pages) for f in p["files"]}
    problems, spans = [], []
    for words, to in links.items():
        path = first.get(to, to).rstrip("/")
        if text.count(words) != 1:
            problems.append(f"links: {words!r} is in the exam's text {text.count(words)} times, not once")
        elif path not in files and not any(f.startswith(path + "/") for f in files):
            problems.append(f"links: {to!r} is neither a page id nor a path in repo/")
        else:
            spans.append((text.index(words), text.index(words) + len(words), path))
    spans.sort()
    problems += [f"links: {text[a[0]:a[1]]!r} and {text[b[0]:b[1]]!r} overlap" for a, b in zip(spans, spans[1:]) if b[0] < a[1]]
    reached = {owner.get(path) for _, _, path in spans}
    problems += [f"links: no words of the exam's text lead to {p['id']}" for p in pages if p["id"] not in reached]
    parts, at = [], 0
    for start, end, path in spans:
        parts += [{"words": text[at:start]}, {"words": text[start:end], "to": path, "page": owner.get(path)}]
        at = end
    return [p for p in [*parts, {"words": text[at:]}] if p["words"]], problems


def check_notes(out: str) -> list[str]:
    """The run explains itself: comment lines right above the first line of every step, and nowhere else."""
    problems, seen, notes = [], set(), []
    for line in [*out.splitlines(), ""]:
        if line.startswith("#"):
            notes.append(line)
            continue
        step = re.match(r"\[(\d+)\]", line)
        first = step and step[1] not in seen
        if first:
            seen.add(step[1])
        if first and not 1 <= len(notes) <= 3:
            problems.append(f"the run prints {len(notes)} comment lines above the first [{step[1]}] (want 1-3, see explain.py)")
        elif notes and not first:
            problems.append(f"printed line {notes[-1]!r} starts with '#', but isn't above the first line of a step")
        problems += [f"comment line over 48 characters: {n!r}" for n in notes if len(n) > 48 or not n.startswith("# ")]
        notes = []
    return problems


def check_page(page: dict, kind: str, files: dict[str, str], out: str, topics: dict, weights: dict) -> list[str]:
    pid = page["id"]
    problems = [f"{pid}: pages.json has no {f!r}" for f in FIELDS if not page.get(f)]
    if problems:
        return problems
    problems += check_header(page, files, weights)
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
            problems.append(f"{pid}: no '# Step {n}:' comment in {', '.join(page['files'])}")
        elif not found[n]["text"]:
            problems.append(f"{pid}: 'Step {n}:' has no explanation")
        if n not in printed:
            problems.append(f"{pid}: the run prints no line starting with [{n}]")
    problems += [f"{pid}: [{n}] or 'Step {n}:' has no step in the flow" for n in sorted((printed | set(found)) - set(range(1, total + 1)))]
    problems += [f"{pid}: {p}" for p in check_notes(out)]
    problems += [f"{pid}: topic {t} is not in ccaf-code/toc.json" for t in page["topics"] if t not in topics]
    if kind == "exercises" and not re.search(r"^PASS\b", out, re.M):
        problems.append(f"{pid}: the run prints no PASS line")
    if re.search(r"^FAIL\b", out, re.M):
        problems.append(f"{pid}: the run prints a FAIL line")
    # "live" in pages.json: false when the page never calls Claude, or a sentence when --live needs explaining.
    own = "\n".join(files[f] for f in {*page["files"], page["run"]})
    for m in set(re.findall(r"^\s*(?:from|import) ([\w.]+)(?: import (\w+))?", own, re.M)):  # and the modules they use
        own += "".join(files.get(f"{x}.py", "") for x in (m[0].replace(".", "/"), "/".join(m).replace(".", "/")) if x not in ("claude_env", "explain"))
    if page.get("live", True) is not False and not re.search(r"get_client\(|\bLIVE\b|require_key\(", own):
        problems.append(f"{pid}: this page never calls Claude: say \"live\": false in pages.json")
    longest = max((len(x) for x in out.splitlines()), default=0)
    if longest > 140 or out.count("\n") > 90:
        problems.append(f"{pid}: output is too big for the terminal pane ({out.count(chr(10))} lines, longest {longest}; limits 90 and 140)")
    page["steps"] = {str(n): s for n, s in sorted(found.items())}
    return problems


def build(kind: str, n: int, pool: ThreadPoolExecutor, tasks: dict, topics: dict, weights: dict, brief: dict, template: str) -> tuple[list[str], str]:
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
        page.setdefault("run", (page.get("files") or [""])[0])
        if missing := [f for f in [page["run"], *page.get("files", [])] if f not in files]:
            problems.append(f"{want}: files or run: not found in repo/: {', '.join(map(repr, missing))}")
        elif not page["run"].endswith(".py"):
            problems.append(f"{want}: run must be a Python file: {page['run']}")
        else:
            page["module"] = page["run"][:-3].replace("/", ".")
            ok.append(page)
        if kind == "exercises" and page.get("problem") != brief["steps"][i - 1]:
            problems.append(f"{want}: problem is not the exercise's own text (copy it from briefs.json)")
    if data["title"] != brief["title"]:
        problems.append(f"{where}: title is not the exam's: {brief['title']}")
    problems += [f"{where}: {p}" for p in check_project(files, ok)]
    tests = pool.submit(run_tests, repo, where, spec["pages"])
    for page, (out, bad) in zip(ok, pool.map(lambda p: run_page(repo, p), ok)):
        page["output"] = out
        problems += bad or check_page(page, kind, files, out, topics, weights)
        problems += [f"{page['id']}: task {t} is not in tasks.json" for t in page["tasks"] if t not in tasks]
        page["tasks"] = [{"id": t, **tasks[t]} for t in page["tasks"] if t in tasks]
        page["topics"] = [topics[t] for t in page.get("topics", []) if t in topics]
    problems += tests.result()
    data["brief"] = dict(brief)
    if kind == "scenarios" and len(ok) == spec["pages"]:
        data["brief"]["text"], bad = text_links(brief["text"], data.get("links", {}), ok, files)
        problems += [f"{where}: {p}" for p in bad]
    problems += [f"{where}: moved: {old!r} leads to {new!r}, which is not in repo/" for old, new in data.setdefault("moved", {}).items() if new not in files]
    problems += [f"{where}: moved: {old!r} still exists in repo/, so its address works as it is" for old in data["moved"] if (repo / old).exists()]
    if problems:
        return problems, ""

    name, leaf = name_slug(data["title"]), f"{spec['label']}{n}"
    folder = SITE / name
    folder.mkdir(parents=True, exist_ok=True)
    label = "Scenario" if kind == "scenarios" else "Exercise"
    ids = [p["id"] for p in pages if p.get("live", True) is not False]
    data["liveIds"] = f"Pages that do call Claude: {', '.join(ids)}." if ids else ""
    data |= {"kind": kind, "n": n, "label": f"{label} {n}", "root": f"ccaf-{leaf}", "files": files,
             "domains": brief["domains"],
             "zip": f"/CCAF/{name}/{leaf}.zip", "library": f"/CCAF/{name}/scenario{n}" if kind == "scenarios" else "/CCAF/"}
    html = template
    for key, value in {"__TITLE__": data["title"], "__LABEL__": data["label"], "__KIND__": label, "__STEP__": "page" if kind == "scenarios" else "step", "__INTRO__": data["intro"].replace('"', "&quot;"),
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
    weights = {d["title"]: d["weight"] for d in toc["domains"]}
    tasks = json.loads((HERE / "tasks.json").read_text(encoding="utf-8"))
    briefs = json.loads((HERE / "briefs.json").read_text(encoding="utf-8"))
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
            bad, line = build(k, n, pool, tasks, topics, weights, briefs[f"{k}/{n}"], template)
            problems += bad
            if line:
                print(line)
    for p in problems:
        print("error:", p)
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
