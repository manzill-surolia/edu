"""Build the CCAF live examples (6 exam scenarios) and hands-on exercises (4) into site/.

    python build_live.py                      build all ten pages
    python build_live.py --only scenarios/1   check and build one (what an author runs)
    python build_live.py --sync               copy common/ into every repo/ first

Reads, for each scenarios/N/ and exercises/N/:
    pages.json    title, intro, links, moved, about (how the project works, shown under the exam's text), and per page
                  (one program): id, title, files, run, tasks, live
    repo/         the example project (real files in real folders; also the download)
  and briefs.json the exam guide's own text of every scenario and exercise, shown word for word, one point per sentence
      tasks.json  the exam guide's 30 task statements; a page names the ones it practises
      live.html   the page template
      common/     .env.example, claude_env.py and explain.py: every repo/ holds the same copies, because each
                  repo/ must work on its own once downloaded
      ../ccaf-code/toc.json         the domains' weights, for the exam headers

Writes site/<page name>/live-example<N>.html or exercise<N>.html, and a .zip of repo/ beside it. build.py
(repo root) copies site/ into _site/CCAF/.

Every page's program is run here, offline, the way a reader runs it (python -m folder.module), and its output is
saved in the page (shown when the browser can't run Python). The project's tests are run too. The link between
code and output is one convention, checked below:
    - the page's files have the comments "# Step 1: why", "# Step 2: why" and so on;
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
FIELDS = ("id", "title", "files", "tasks")
SENTENCE = re.compile(r"(?<=[.!?]) (?=[A-Z])")  # where the exam's text is broken down into points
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
    """Where each step happens: {n: {file, from, to, text}}. A step's block is its comment and the code under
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


def tree_paths(tree: str) -> set[str]:
    """The paths an annotated ├──/└── tree shows: each entry is the first word on its line, under the folder one level up."""
    paths, stack = set(), []
    for line in tree.splitlines()[1:]:
        m = re.match(r"^((?:[│ ]   )*)[├└]── (\S+)", line)
        if not m:
            continue
        depth = len(m[1]) // 4
        stack[depth:] = [m[2]]
        paths.add("".join(stack))
    return paths


def check_readme(text: str, files: dict[str, str], pages: list[dict]) -> list[str]:
    """The project's README opens first, so it starts with how to set the project up, then an annotated tree of it."""
    heads = re.findall(r"^## (.+)$", text, re.M)
    if heads[:2] != ["Set up on your computer", "Project structure"]:
        return [f"repo/README.md: its first two sections must be '## Set up on your computer' and '## Project structure', not {heads[:2]}"]
    setup = text.split("## Set up on your computer", 1)[1].split("\n## ", 1)[0]
    problems = [f"repo/README.md: '## Set up on your computer' should mention {w}" for w in ("3.10", "pip install -r requirements.txt", "python -m unittest")
                if w not in setup]
    if not re.search(r"(?<![\w.])\.env(?!\w|\.\w)", setup):
        problems.append("repo/README.md: '## Set up on your computer' should say where the key goes (.env)")
    part = text.split("## Project structure", 1)[1].split("\n## ", 1)[0]
    tree = re.search(r"```text\n(.*?)```", part, re.S)
    if not tree:
        return problems + ["repo/README.md: '## Project structure' needs the annotated tree in a ```text block"]
    shown = tree_paths(tree[1])
    top = sorted({f.split("/")[0] + "/" for f in files if "/" in f})
    problems += [f"repo/README.md: the tree under '## Project structure' doesn't show {d}" for d in top if d not in shown]
    listed = sorted({f for p in pages for f in p["files"]})
    problems += [f"repo/README.md: the tree doesn't show {f}, a file of a page" for f in listed if f not in shown]
    problems += [f"repo/README.md: a tree line is over 100 characters: {x[:60]!r}" for x in tree[1].splitlines() if len(x) > 100]
    return problems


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
    problems += check_readme(files.get("README.md", ""), files, pages)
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


def check_about(about: object, files: dict[str, str]) -> list[str]:
    """"How this project works", under the exam's text: what the project is, its backend, one request step by step, and
    what each top-level folder holds. A `path` in backticks becomes a link, so it must exist."""
    if not isinstance(about, dict) or set(about) != {"project", "backend", "flow", "structure"}:
        return ['pages.json needs "about" with exactly "project", "backend", "flow" and "structure" (see AUTHORING.md)']
    problems = []
    folders = {"/".join(f.split("/")[:i]) for f in files for i in range(1, f.count("/") + 1)}
    words = lambda t: len(t.split())
    for key, most in (("project", 70), ("backend", 70)):
        if not isinstance(about[key], str) or not 8 <= words(about[key]) <= most:
            problems.append(f'about.{key}: one paragraph of 8 to {most} words')
    flow = about["flow"]
    if not isinstance(flow, list) or not 3 <= len(flow) <= 8 or not all(isinstance(x, str) and 4 <= words(x) <= 45 for x in flow):
        problems.append("about.flow: 3 to 8 steps of one request, each 4 to 45 words")
        flow = []
    structure = about["structure"] if isinstance(about["structure"], dict) else {}
    top = {f.split("/")[0] + "/" for f in files if "/" in f}
    if set(structure) != top:
        problems.append(f"about.structure: one entry per top-level folder, written 'name/': missing {sorted(top - set(structure))}, "
                        f"not folders {sorted(set(structure) - top)}")
    problems += [f"about.structure[{k!r}]: 3 to 30 words" for k, v in structure.items() if not isinstance(v, str) or not 3 <= words(v) <= 30]
    texts = [about["project"], about["backend"], *flow, *structure.values()] if not problems else []
    for t in texts:
        for code in re.findall(r"`([^`]+)`", t):
            path = code.rstrip("/")
            looks = "/" in code or re.search(r"\.(py|md|json|jsonl|ya?ml|txt|toml|sh|ts|tsx|js)$", code)
            if looks and " " not in code and path not in files and path not in folders:
                problems.append(f"about: `{code}` looks like a path but is not in repo/ (a link to it would lead nowhere)")
    return problems


COMMENTABLE = {".md": "md", ".yml": "#", ".yaml": "#", ".toml": "#", ".sh": "#", ".ts": "//", ".tsx": "//", ".js": "//"}


def purpose_header(rel: str, text: str, pid: str) -> str:
    """Every key file that can hold a comment starts with one, of three lines or more, that begins with the page id and
    says what the file is for, who loads it or how to call it, and what its parts do. In Markdown the comment is a
    `# ...` block in the YAML frontmatter or an <!-- ... --> block, never a heading, which would reach Claude.
    Returns a problem, or ''."""
    kind = COMMENTABLE.get(Path(rel).suffix)
    if not kind:
        return ""  # JSON can't hold a comment: its folder README and the page's program explain it
    lines = text.splitlines()
    want = f"{pid} · "
    def block(start: int, mark: str) -> int:  # how many comment lines run on from lines[start]
        n = 0
        while start + n < len(lines) and lines[start + n].strip().startswith(mark):
            n += 1
        return n
    found = 0
    if kind == "md":
        if lines and lines[0] == "---":
            end = next((i for i in range(1, len(lines)) if lines[i] == "---"), 0)
            at = next((i for i in range(1, end) if lines[i].lstrip("# ").startswith(want) and lines[i].lstrip().startswith("#")), 0)
            found = block(at, "#") if at else 0
            rest = end + 1
        else:
            rest = 0
        if not found:
            while rest < len(lines) and not lines[rest].strip():
                rest += 1
            if rest < len(lines) and lines[rest].strip().startswith("<!--"):
                close = next((i for i in range(rest, len(lines)) if "-->" in lines[i]), rest)
                body = [x.replace("<!--", "").strip() for x in lines[rest:close + 1]]
                if any(x.startswith(want) for x in body):
                    found = close - rest + 1
    else:
        at = next((i for i, x in enumerate(lines[:30]) if x.lstrip().startswith(kind) and x.lstrip()[len(kind):].strip().startswith(want)), -1)
        if at < 0 and kind == "//":  # or a /* ... */ block
            at = next((i for i, x in enumerate(lines[:30]) if x.lstrip().startswith(("/*", "*")) and x.lstrip("/* ").startswith(want)), -1)
            found = block(at, "*") + 1 if at >= 0 else 0
        else:
            found = block(at, kind) if at >= 0 else 0
    if found >= 3:
        return ""
    how = "a '# ...' block in the frontmatter or an <!-- ... --> block at the top" if kind == "md" else f"'{kind} ...' lines at the top"
    return f"{rel}: start it with a comment of 3 lines or more ({how}) that begins '{want}' and says what the file is for, how it is used, and what its parts do"


def text_links(text: str, links: dict[str, str], pages: list[dict], files: dict[str, str]) -> tuple[list[list[dict]], list[str]]:
    """The scenario's sentences, each cut into plain and linked parts. A link's target is a page id or a path in repo/."""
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
    out, at = [], 0
    for sentence in SENTENCE.split(text):
        parts, stop = [], at + len(sentence)
        for start, end, path in [s for s in spans if at <= s[0] < stop]:
            if end > stop:
                problems.append(f"links: {text[start:end]!r} runs over the end of a sentence")
            parts += [{"words": text[at:start]}, {"words": text[start:end], "to": path}]
            at = end
        out.append([p for p in [*parts, {"words": text[at:stop]}] if p["words"]])
        at = stop + 1
    return out, problems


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


def check_page(page: dict, kind: str, files: dict[str, str], out: str, weights: dict) -> list[str]:
    pid = page["id"]
    problems = [f"{pid}: pages.json has no {f!r}" for f in FIELDS if not page.get(f)]
    if problems:
        return problems
    problems += check_header(page, files, weights)
    problems += [f"{pid}: {p}" for p in (purpose_header(f, files[f], pid) for f in page["files"] if not f.endswith(".py")) if p]
    found, dup = find_steps(files, page)
    problems += dup
    printed = {int(m) for m in re.findall(r"^\[(\d+)\]", out, re.M)}
    if not found:
        problems.append(f"{pid}: no '# Step 1:' comment in {', '.join(page['files'])}")
    for n in range(1, max(printed | set(found), default=0) + 1):
        if n not in found:
            problems.append(f"{pid}: no '# Step {n}:' comment in {', '.join(page['files'])}")
        elif not found[n]["text"]:
            problems.append(f"{pid}: 'Step {n}:' has no explanation")
        if n not in printed:
            problems.append(f"{pid}: the run prints no line starting with [{n}]")
    problems += [f"{pid}: {p}" for p in check_notes(out)]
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


def build(kind: str, n: int, pool: ThreadPoolExecutor, tasks: dict, weights: dict, brief: dict, template: str) -> tuple[list[str], str]:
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
    if data["title"] != brief["title"]:
        problems.append(f"{where}: title is not the exam's: {brief['title']}")
    problems += [f"{where}: {p}" for p in check_project(files, ok)]
    problems += [f"{where}: {p}" for p in check_about(data.get("about"), files)]
    tests = pool.submit(run_tests, repo, where, spec["pages"])
    for page, (out, bad) in zip(ok, pool.map(lambda p: run_page(repo, p), ok)):
        page["output"] = out
        problems += bad or check_page(page, kind, files, out, weights)
        problems += [f"{page['id']}: task {t} is not in tasks.json" for t in page["tasks"] if t not in tasks]
    problems += tests.result()
    shown = {"domains": brief["domains"]}  # the exam's text, broken down
    if kind == "exercises":
        shown |= {"objective": brief["objective"], "steps": [{"to": p["files"][0], "lines": SENTENCE.split(s)} for p, s in zip(ok, brief["steps"])]}
    elif len(ok) == spec["pages"]:
        shown["text"], bad = text_links(brief["text"], data.get("links", {}), ok, files)
        problems += [f"{where}: {p}" for p in bad]
    problems += [f"{where}: moved: {old!r} leads to {new!r}, which is not in repo/" for old, new in data.setdefault("moved", {}).items() if new not in files]
    problems += [f"{where}: moved: {old!r} still exists in repo/, so its address works as it is" for old in data["moved"] if (repo / old).exists()]
    if problems:
        return problems, ""

    name, leaf = name_slug(data["title"]), f"{spec['label']}{n}"
    folder = SITE / name
    folder.mkdir(parents=True, exist_ok=True)
    label = "Scenario" if kind == "scenarios" else "Exercise"
    live = [p["run"] for p in pages if p.get("live", True) is not False]
    zip_path, library = f"/CCAF/{name}/{leaf}.zip", f"/CCAF/{name}/scenario{n}" if kind == "scenarios" else "/CCAF/"
    shared = {"kind": kind, "title": data["title"], "label": f"{label} {n}", "root": f"ccaf-{leaf}", "files": files, "moved": data["moved"], "brief": shown,
              "about": data["about"],
              "livePrograms": f"Programs that do call Claude: {', '.join(live)}." if live else "",
              "pages": [{k: p[k] for k in ("files", "run", "module", "steps", "output", "live") if k in p} for p in pages]}
    html = template
    for key, value in {"__TITLE__": data["title"], "__LABEL__": shared["label"], "__KIND__": label, "__INTRO__": data["intro"].replace('"', "&quot;"),
                       "__ZIP__": zip_path, "__LIBRARY__": library, "__DATA__": embed(shared)}.items():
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
    return [], f"{where}: {len(pages)} programs · {len(files)} files · {lines} lines -> {name}/{leaf}"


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
    weights = {d["title"]: d["weight"] for d in toc["domains"]}
    tasks = json.loads((HERE / "tasks.json").read_text(encoding="utf-8"))
    briefs = json.loads((HERE / "briefs.json").read_text(encoding="utf-8"))
    template = (HERE / "live.html").read_text(encoding="utf-8")
    if only is None:
        shutil.rmtree(SITE, ignore_errors=True)
    problems = []
    with ThreadPoolExecutor(max_workers=min(8, os.cpu_count() or 4)) as pool:
        for k, n in todo:
            bad, line = build(k, n, pool, tasks, weights, briefs[f"{k}/{n}"], template)
            problems += bad
            if line:
                print(line)
    for p in problems:
        print("error:", p)
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
