"""Build the CCAF live pages into site/: the 6 exam scenarios, the 4 hands-on exercises, the case studies of each
scenario's library page (cases/) and the task statements of each domain (domains/).

    python build_live.py                      build every page
    python build_live.py --only scenarios/1   check and build one (what an author runs); also cases/1, domains/1
    python build_live.py --sync               copy common/ into every project first

Reads, for each scenarios/N/, exercises/N/, cases/N/ and domains/N/:
    pages.json    title, intro, moved, and
                  scenarios, exercises, domains: about (how the project works, shown under the exam's text) and per page
                    (one program): id, title, files, run, tasks, live; scenarios also links, domains also covers
                  cases: projects, one per case study: folder, case, title, problem, about, page (its one program)
    repo/         the example project (real files in real folders; also the download). In cases/N/ it holds one
                  complete project per case study (repo/1-tool-ordering/ ...) under a short README.md
  and briefs.json the exam guide's own text of every scenario and exercise, shown word for word, one point per sentence
      tasks.json  the exam guide's 30 task statements, each with its Knowledge and Skills bullets word for word;
                  a page names the ones it practises, and a domain page shows the open one
      live.html   the page template
      common/     .env.example, claude_env.py and explain.py: every project holds the same copies, because each
                  must work on its own once downloaded
      ../ccaf-code/toc.json         the domains' weights, shown on a domain's page
      workbook.py                   the library's workbooks: what a case study or a task sheet says, word for word

Writes site/<page name>/live-example<N>.html, exercise<N>.html, live-case-studies<N>.html (beside the scenario's
pages) or site/<domain name>/live-domain<N>.html, and a .zip of repo/ beside it. build.py (repo root) copies site/
into _site/CCAF/.

Every page's program is run here, offline, the way a reader runs it (python -m folder.module), and its output is
saved in the page (shown when the browser can't run Python). The project's tests are run too. The link between
code and output is one convention, checked below:
    - the page's files have the comments "# Step 1: why", "# Step 2: why" and so on;
    - the run prints at least one line that starts with "[n]" for every step n, and above the first of them
      1-3 comment lines ("# ...") that say why the step happens (explain.py).
AUTHORING.md has the rules for the project's folders, READMEs and exam headers, which are checked here as well.
"""
from __future__ import annotations

import ast
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from sitekit import name_slug, redirect_page  # noqa: E402
import workbook  # noqa: E402
sys.path.append(str(HERE.parent / "ccaf"))
import course_merge  # noqa: E402  (which course lecture belongs to which task statement)

SITE = HERE / "site"
COMMON = HERE / "common"
# count: how many there are (None: as many as have a folder yet). pages: programs per project (None: counted
# from the workbook or tasks.json). word: what the page calls itself, in its pane header and its title.
KINDS = {"scenarios": {"label": "live-example", "count": 6, "pages": 6, "prefix": "S", "word": "Scenario"},
         "exercises": {"label": "exercise", "count": 4, "pages": 5, "prefix": "E", "word": "Exercise"},
         "cases": {"label": "live-case-studies", "count": None, "pages": 1, "prefix": "C", "word": "Case studies", "tab": "Cases"},
         "domains": {"label": "live-domain", "count": None, "pages": None, "prefix": "D", "word": "Domain"}}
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


PRACTICE = re.compile(r"(Good|Bad) practice:(.*)")


@lru_cache(maxsize=1)
def step_texts() -> dict[str, dict]:
    """What the right pane says about each step, by page id: {"D3.1": {"1": {action, means, fix, how}}}. It is kept in
    steps.json beside each pages.json, so the code itself carries only the step's number and its two practice lines."""
    found: dict[str, dict] = {}
    for f in sorted(HERE.glob("*/*/steps.json")):
        found |= json.loads(f.read_text(encoding="utf-8"))
    return found


def opening(text: str, at: int) -> int:
    """Where a step at line `at` (0-based) starts: the first line of its function (decorators and the comment above
    the def included) when the step opens the function's body, else the step's own line."""
    try:
        tree = ast.parse(text)
    except SyntaxError:
        return at
    lines = text.splitlines()
    inside = [n for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.lineno - 1 < at < n.end_lineno]
    if not inside:
        return at
    fn = max(inside, key=lambda n: n.lineno)
    body = fn.body[1:] if fn.body and isinstance(fn.body[0], ast.Expr) and isinstance(getattr(fn.body[0], "value", None), ast.Constant) \
        and isinstance(fn.body[0].value.value, str) else fn.body
    if body and at + 1 > body[0].lineno:
        return at
    first = min([fn.lineno] + [d.lineno for d in fn.decorator_list]) - 1
    while first > 0 and lines[first - 1].strip().startswith("#") and not PRACTICE.search(lines[first - 1]):
        first -= 1
    return first


def find_steps(files: dict[str, str], page: dict) -> tuple[dict[int, dict], list[str]]:
    """Where each step happens: {n: {file, from, to, action, means, fix, how, good, bad, notes, comment, text}}. In the
    code a step is its number and two practice lines, an empty line after each, right above where the step starts
    (above the def and its comment line when the step opens a function). In Markdown, which programs read as data, the
    three comment lines sit one under the other, with no empty lines:

        #   Good practice: send related bugs in one detailed message, ...

        #   Bad practice: sending related bugs one per message, ...

        # We define one_message(): it builds one repair request, ...
        def one_message(path, bugs, shared, reports):
            # Step 6:

            # For each bug in bugs, an f-string writes one line: ...
            text = "\\n".join(...)

    A comment line above each line of the step's code says what it does ("notes"). The step lights from Good practice
    to its last line: up to the next step, or to the end of its block (for a step at the top of a Python file, up to
    the next def or class). In Markdown and YAML the code under the step goes up to the first empty line. What the right
    pane says about the step (its action, what it means, the fix, how) is in steps.json (step_texts)."""
    steps: dict[int, dict] = {}
    problems = []
    told = step_texts().get(page["id"], {})
    for rel in page["files"]:
        text = files[rel]
        lines = text.splitlines()
        marks = [(i, STEP.match(line)) for i, line in enumerate(lines) if STEP.match(line)]
        found = []
        for i, m in marks:
            mark, n, rest = m.group(1), int(m.group(2)), m.group(3).replace("-->", "").strip()
            where = f"{page['id']}: {rel}:{i + 1} Step {n}"
            if n in steps or n in [x[1] for x in found]:
                problems.append(f"{page['id']}: 'Step {n}:' appears twice ({rel}:{i + 1})")
                continue
            if rest:
                problems.append(f"{where}: the step line is '{mark} Step {n}:' alone; what the step does is in steps.json")
            anchor = opening(text, i) if rel.endswith(".py") else i
            practice: dict[str, tuple[str, int]] = {}
            k = anchor - 1
            while k >= 0 and len(practice) < 2:
                line = lines[k].strip()
                if line and not line.startswith(mark):
                    break
                rule = PRACTICE.search(line)
                if rule:
                    practice[rule.group(1).lower()] = (rule.group(2).replace("-->", "").strip(), k)
                elif line and practice:
                    break
                k -= 1
            good, bad = practice.get("good", ("", -1)), practice.get("bad", ("", -1))
            if not good[0] or not bad[0]:
                problems.append(f"{where}: put '{mark}   Good practice:' and '{mark}   Bad practice:' lines right above where the step "
                                "starts (above the def when the step opens a function), an empty line after each")
            elif mark == "<!--" and not bad[1] == good[1] + 1 == anchor - 1:  # a Markdown file is read as data: no empty lines
                problems.append(f"{where}: in Markdown, the Good practice line, the Bad practice line and the step line, one under the other")
            elif mark != "<!--" and not (bad[1] == good[1] + 2 and not lines[good[1] + 1].strip() and bad[1] + 1 < len(lines) and not lines[bad[1] + 1].strip()):
                problems.append(f"{where}: Good practice, an empty line, Bad practice, an empty line")
            if rel.endswith(".py") and i + 1 < len(lines) and lines[i + 1].strip():
                problems.append(f"{where}: an empty line after '# Step {n}:'")
            found.append((i, n, mark, min(good[1], bad[1]) if good[0] and bad[0] else i, good[0], bad[0]))
        for x, (i, n, mark, first, good, bad) in enumerate(found):
            stop = found[x + 1][3] if x + 1 < len(found) else len(lines)
            indent = len(lines[i]) - len(lines[i].lstrip())
            j = i + 1
            if rel.endswith(".py"):
                while j < stop:
                    line = lines[j]
                    if line.strip() and (len(line) - len(line.lstrip()) < indent or
                                         (indent == 0 and re.match(r"(?:async\s+def|def|class)\s|@", line))):
                        break
                    j += 1
                while j > i + 1 and (not lines[j - 1].strip() or (indent == 0 and lines[j - 1].lstrip().startswith("#"))):
                    j -= 1
            else:
                while j < stop and not lines[j].strip():
                    j += 1
                while j < stop and lines[j].strip():
                    j += 1
            notes = [c.strip()[len(mark):].replace("-->", "").strip() for c in lines[i + 1:j] if c.strip().startswith(mark)]
            say = told.get(str(n), {})
            if not say:
                problems.append(f"{page['id']}: steps.json has no step {n} for this page: what the right pane says about it")
            action, means, fix, how = say.get("action", ""), say.get("means", ""), say.get("fix", ""), list(say.get("how", []))
            steps[n] = {"file": rel, "from": first + 1, "to": j, "action": action, "means": means, "fix": fix, "how": how,
                        "good": good, "bad": bad, "notes": notes, "comment": " ".join([action, means, fix, *how]),
                        "text": action + (" " + SENTENCE.split(means)[0] if means else "")}
    for n in told:
        if int(n) not in steps:
            problems.append(f"{page['id']}: steps.json has step {n}, which the code doesn't have")
    return steps, problems


def find_anchor(files: dict[str, str], path: str, at: str) -> tuple[int, int] | None:
    """The lines a link lights in a file (1-based, inclusive), the comment right above them included: a Python def,
    class or NAME = ("Manifest.save" for a method), whole; a Markdown heading and its section, or a key of its
    frontmatter; a YAML or JSON key, or a list item by its first line ("name: The run"), with what sits under it."""
    text = files.get(path, "")
    lines = text.splitlines()
    ext = path.rsplit(".", 1)[-1]

    def with_comment(first: int, mark: str = "#") -> int:  # 0-based first line, moved up over the comment above it
        while first > 0 and lines[first - 1].strip().startswith(mark) and not lines[first - 1].strip().startswith("---"):
            first -= 1
        return first

    if ext == "py":
        try:
            tree = ast.parse(text)
        except SyntaxError:
            return None
        *outer, name = at.split(".")
        scope = tree.body
        for part in outer:  # "Manifest.save": the method save of the class Manifest
            scope = next((n.body for n in scope if isinstance(n, ast.ClassDef) and n.name == part), [])
        for node in ast.walk(ast.Module(body=scope, type_ignores=[])) if not outer else scope:
            hit = (isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and node.name == name) or \
                  (isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id == name for t in node.targets)) or \
                  (isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name) and node.target.id == name)
            if hit:
                first = min([node.lineno] + [d.lineno for d in getattr(node, "decorator_list", [])]) - 1
                return with_comment(first) + 1, node.end_lineno
        return None

    def keyed(lo: int, hi: int) -> tuple[int, int] | None:  # a YAML-like key or list item between lines lo and hi
        for i in range(lo, hi):
            body = lines[i].strip()
            item = body[2:] if body.startswith("- ") else body
            if not (item == at or item.startswith((at + ":", f'"{at}":', at + " ")) or (":" in at and item.startswith(at))):
                continue
            indent = len(lines[i]) - len(lines[i].lstrip())
            end = i + 1
            for j in range(i + 1, hi):
                if lines[j].strip() and len(lines[j]) - len(lines[j].lstrip()) <= indent and not lines[j].strip().startswith(("]", "}")):
                    break
                end = j + 1
            while end > i + 1 and not lines[end - 1].strip():
                end -= 1
            return with_comment(i) + 1, end
        return None

    if ext == "md":
        top = 0
        if lines and lines[0].strip() == "---":  # frontmatter: its keys can be named too
            top = next((j for j in range(1, len(lines)) if lines[j].strip() == "---"), 0)
            span = keyed(1, top)
            if span:
                return span
            top += 1
        fence = False
        for i in range(top, len(lines)):
            if lines[i].lstrip().startswith("```"):
                fence = not fence
            m = None if fence else re.match(r"^(#+)\s+(.*?)\s*$", lines[i])
            if m and m.group(2) == at:
                level, end, inner = len(m.group(1)), len(lines), False
                for j in range(i + 1, len(lines)):
                    if lines[j].lstrip().startswith("```"):
                        inner = not inner
                    if not inner and re.match(rf"^#{{1,{level}}}\s", lines[j]):
                        end = j
                        break
                while end > i + 1 and not lines[end - 1].strip():
                    end -= 1
                return i + 1, end
        return None
    return keyed(0, len(lines))


def names_code(how: str, here: str, files: dict[str, str]) -> bool:
    """A How: line names real code: a function or class the project defines (`after_tool(name, args)`), a file of the
    project (`errors/error_form.py`, `SKILL.md`), or a `name` in backticks that the step's own file has."""
    for name in re.findall(r"([A-Za-z_][\w.]*)\(", how):
        last = name.split(".")[-1]
        if any(re.search(rf"^\s*(?:async\s+)?(?:def|class|function)\s+{re.escape(last)}\b|^\s*(?:export\s+)?(?:const|let|var)\s+{re.escape(last)}\b"
                         rf"|^{re.escape(last)}\s*=", t, re.M) for f, t in files.items() if not f.startswith("course/")):
            return True
    words = set(re.findall(r"[\w./-]+", how))
    if any(f in words or f.split("/")[-1] in words for f in files if "." in f.split("/")[-1] and f.split("/")[-1] != "__init__.py"):
        return True
    return any(x in files.get(here, "") for x in re.findall(r"`([^`\n]{2,})`", how))


def norm(text: str) -> str:
    """Text as compared for the guide's words: lower case, plain quotes and dashes, one space."""
    text = text.translate(str.maketrans({"\u2018": "'", "\u2019": "'", "\u201c": '"', "\u201d": '"', "\u2013": "-", "\u2014": "-"}))
    return " ".join(text.lower().split())


def is_phrase(words: str) -> bool:
    """Words worth tying a step to: two or more words (10 characters or more), or a name from the code (process_refund)."""
    return (len(words.split()) >= 2 and len(words) >= 10) or bool(re.fullmatch(r"[\w.]*[_.(][\w.()]*", words) and len(words) >= 6)


def check_said(pid: str, say: object, sources: list[str], steps: dict, tied: dict[int, list[str]]) -> tuple[dict, list[str]]:
    """The code says the guide's words: pages.json "say" ({"the guide's words": step or [steps]}) ties each step of the
    program to words of the text that the right pane shows for it (or of its task statements). Every phrase is in that
    text and in the step's comment, word for word; and every step's action (its first line) has one of its phrases.
    `tied` holds what else already ties a step (a domain bullet's "words"). Returns {step: [phrases]} and the problems."""
    problems, have = [], {str(n): list(v) for n, v in tied.items()}
    if not isinstance(say, dict):
        return have, [f'{pid}: pages.json needs "say": {{"words of the right pane": step, ...}}, so each step of the program '
                      "says the guide's words (AUTHORING.md)"]
    text = norm(" \n ".join(sources))
    for words, at in say.items():
        nums = at if isinstance(at, list) else [at]
        if not is_phrase(words):
            problems.append(f"{pid}: say: {words!r} is too short: two or more words, or a name from the code")
        elif norm(words) not in text:
            problems.append(f"{pid}: say: {words!r} is not in the text the right pane shows for this program, word for word")
        for n in nums:
            n = str(n) if isinstance(n, int) else None
            if n not in steps:
                problems.append(f"{pid}: say: {words!r} points at a step the program doesn't have: {at!r}")
            elif norm(words) not in norm(steps[n]["comment"]):
                problems.append(f"{pid}: say: {words!r} is not in the comment of Step {n} ({steps[n]['file']}:{steps[n]['from']})")
            else:
                have.setdefault(n, []).append(words)
    for n, st in steps.items():
        if not any(norm(w) in norm(st["action"]) for w in have.get(n, [])):
            problems.append(f"{pid}: {st['file']}:{st['from']} Step {n}: its first line says none of the guide's words; "
                            "tie it with \"say\" and put the words in the action")
    return have, problems


def plain_text(path: str, files: dict[str, str], pages: list[dict] = ()) -> str:
    """What a file (or a folder: its README) says, as norm() compares it: comment marks taken off each line. A JSON file
    can't hold a comment, so its folder's README speaks for it too; and what the right pane says about the steps of
    `pages` in that file (steps.json)."""
    path = path.rstrip("/")
    folder = path if path not in files else path.rsplit("/", 1)[0] if "/" in path else ""
    texts = [files.get(path, ""), files.get(f"{folder}/README.md" if folder else "README.md", "")]
    told = [st["comment"] for p in pages for st in p.get("steps", {}).values() if st["file"] == path]
    return norm(" ".join(told) + " " + " ".join(re.sub(r"^\s*(?:#+|//|\*|<!--|-->)\s?", "", line) for t in texts for line in t.splitlines()))


def statement_text(page: dict, tasks: dict) -> list[str]:
    """The exam guide's text of a program's task statements: titles, Knowledge and Skills bullets."""
    return [x for t in page.get("tasks", []) for x in [tasks.get(t, {}).get("title", ""), *tasks.get(t, {}).get("knowledge", []),
                                                       *tasks.get(t, {}).get("skills", [])]]


def check_step(pid: str, n: int, step: dict, files: dict[str, str] | None = None) -> list[str]:
    """What the right pane says about a step (steps.json): the guide's words, what they mean in plain English, the fix,
    and how the code does it, naming real code. In the code: the two practice lines, and a comment of at most 200
    characters above each line of the step's code (see find_steps). Neither practice line says "Claude": the model."""
    where, problems = f"{pid}: {step['file']}:{step['from']} Step {n}", []
    if not step["action"] or len(step["action"]) > 120:
        problems.append(f"{where}: steps.json: \"action\" is the guide's words, at most 120 characters ({len(step['action'])})")
    if not step["means"] or not step["fix"]:
        problems.append(f"{where}: steps.json: \"means\" (the guide's words in plain English) and \"fix\" (what the fix is), one sentence or two each")
    if not step["how"]:
        problems.append(f"{where}: steps.json: \"how\" says how the code does it, a line for each part of it")
    elif files is not None and not names_code(" ".join([step["fix"], *step["how"]]), step["file"], files):
        problems.append(f"{where}: steps.json: \"fix\" and \"how\" name no function (with its parameters), class or file of the project")
    for side in ("good", "bad"):
        rule = step[side]
        if rule and len(rule) > 220:
            problems.append(f"{where}: the '{side.title()} practice:' line is at most 220 characters ({len(rule)})")
        if re.search(r"\bClaude\b(?! Code)", rule):
            problems.append(f"{where}: the '{side.title()} practice:' line says \"the model\", not \"Claude\" (the product name Claude Code may stay)")
    problems += [f"{where}: a comment in the code is one line of at most 200 characters: {x[:50]!r}"
                 for x in step.pop("notes") if len(x) > 200][:1]
    return problems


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


EXAM_TEXT = re.compile(r"WHAT THE EXAM TESTS|KEY IDEAS|Distractor:|(?<![\w.])[SCDE][1-6]\.\d{1,2}(?!\.?\w)|^\s*Domain \d \u00b7 .*\(\d+%\)", re.M)


EXAM_NOTE = re.compile(r"\b(?:the )?exam(?:'s| guide| says| answer| names| uses)\b|\bof the exam\b|\(exam[:)]", re.I)


def exam_text(files: dict[str, str]) -> list[str]:
    """The code is a real project's code: no exam notes, no distractors, no page ids. The exam's text is in the right
    pane, the cheat sheets and the practice assessments, once."""
    problems = []
    for rel, text in files.items():
        if m := EXAM_TEXT.search(text):
            line = text.count("\n", 0, m.start()) + 1
            problems.append(f"repo/{rel}:{line}: exam text or a page id in the code ({m[0].strip()!r}); the code says only what it does")
        if rel.endswith(".md") and not rel.startswith("course/") and (m := EXAM_NOTE.search(text)):
            line = text.count("\n", 0, m.start()) + 1
            problems.append(f"repo/{rel}:{line}: '{m[0]}' in a README: where the exam's answer differs from today, "
                            "it goes in the cheat sheet (src/ccaf/content/concepts.json, `versus`), once")
    return problems


def check_header(page: dict, files: dict[str, str]) -> list[str]:
    """Every Python file of a page starts with a docstring that says what it does, in short lines. The program's
    also says how to run it."""
    problems = []
    for rel in page["files"]:
        if not rel.endswith(".py"):
            continue
        doc = re.match(r'\s*(?:r?"""\\?\n?)(.*?)"""', files[rel], re.S)
        lines = doc[1].splitlines() if doc else []
        if not lines or not lines[0].strip():
            problems.append(f"{rel}: start it with a docstring whose first line says what the file does")
            continue
        if long := [x for x in lines if len(x) > 76]:
            problems.append(f"{rel}: keep the docstring's lines within 76 characters, so they don't wrap in the code pane: {long[0]!r}")
        if rel == page["run"] and not any(f"python -m {page['module']}" in x for x in lines):
            problems.append(f"{rel}: the docstring should end with how to run it: 'Run:' and 'python -m {page['module']}'")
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


def check_about(about: object, files: dict[str, str], flow: bool = True) -> list[str]:
    """"How this project works", under the exam's text: what the project is, its backend, one request step by step, and
    what each top-level folder holds. A `path` in backticks becomes a link, so it must exist. A case study has no
    flow: its developer steps (the README's table) are the one telling of it."""
    keys = {"project", "backend", "flow", "structure"} if flow else {"project", "backend", "structure"}
    if not isinstance(about, dict) or set(about) != keys:
        return [f'pages.json needs "about" with exactly {", ".join(sorted(keys))} (see AUTHORING.md)']
    problems = []
    folders = {"/".join(f.split("/")[:i]) for f in files for i in range(1, f.count("/") + 1)}
    words = lambda t: len(t.split())
    for key, most in (("project", 70), ("backend", 70)):
        if not isinstance(about[key], str) or not 8 <= words(about[key]) <= most:
            problems.append(f'about.{key}: one paragraph of 8 to {most} words')
    flow = about.get("flow", [])
    if "flow" in keys and (not isinstance(flow, list) or not 3 <= len(flow) <= 8 or not all(isinstance(x, str) and 4 <= words(x) <= 45 for x in flow)):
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


def purpose_header(rel: str, text: str) -> str:
    """Every key file that can hold a comment starts with one, of three lines or more, that says what the file is for,
    who loads it or how to call it, and what its parts do. In Markdown the comment is a `# ...` block in the YAML
    frontmatter or an <!-- ... --> block, never a heading, which would reach Claude. Returns a problem, or ''."""
    kind = COMMENTABLE.get(Path(rel).suffix)
    if not kind:
        return ""  # JSON can't hold a comment: its folder README and the page's program explain it
    lines = text.splitlines()
    def block(start: int, mark: str) -> int:  # how many comment lines run on from lines[start]
        n = 0
        while start + n < len(lines) and lines[start + n].strip().startswith(mark):
            n += 1
        return n
    found = 0
    if kind == "md":
        rest = 0
        if lines and lines[0] == "---":
            end = next((i for i in range(1, len(lines)) if lines[i] == "---"), 0)
            at = next((i for i in range(1, end) if lines[i].lstrip().startswith("#")), 0)
            found = block(at, "#") if at else 0
            rest = end + 1
        if found < 3:
            while rest < len(lines) and not lines[rest].strip():
                rest += 1
            if rest < len(lines) and lines[rest].strip().startswith("<!--"):
                close = next((i for i in range(rest, len(lines)) if "-->" in lines[i]), rest)
                found = max(found, close - rest + 1)
    else:
        at = next((i for i, x in enumerate(lines[:30]) if x.lstrip().startswith(kind) and not x.startswith("#!")), -1)
        if at < 0 and kind == "//":  # or a /* ... */ block
            at = next((i for i, x in enumerate(lines[:30]) if x.lstrip().startswith("/*")), -1)
            found = block(at + 1, "*") + 1 if at >= 0 else 0
        else:
            found = block(at, kind) if at >= 0 else 0
    if found >= 3:
        return ""
    how = "a '# ...' block in the frontmatter or an <!-- ... --> block at the top" if kind == "md" else f"'{kind} ...' lines at the top"
    return f"{rel}: start it with a comment of 3 lines or more ({how}) that says what the file is for, how it is used, and what its parts do"


def text_links(text: str, links: dict[str, str], pages: list[dict], files: dict[str, str]) -> tuple[list[list[dict]], list[str]]:
    """The scenario's sentences, each cut into plain and linked parts. A link's target is a page id or a path in repo/."""
    first = {p["id"]: p["files"][0] for p in pages}
    owner = {f: p["id"] for p in reversed(pages) for f in p["files"]}
    problems, spans, lit = [], [], {}
    spot: dict[str, tuple[int, int]] = {}
    for words, to in links.items():
        to, _, anchor = to.partition("#")
        path = first.get(to, to).rstrip("/")
        if to not in first and path in files:  # a file: the link lights the lines that show the words
            span = find_anchor(files, path, anchor) if anchor else None
            if span:
                spot[words] = span
            else:
                problems.append(f"links: {words!r} leads to the file {path}: add #<function, class, heading or key> so its lines light up"
                                + (f" ({anchor!r} is not one)" if anchor else ""))
        if text.count(words) != 1:
            problems.append(f"links: {words!r} is in the exam's text {text.count(words)} times, not once")
        elif path not in files and not any(f.startswith(path + "/") for f in files):
            problems.append(f"links: {to!r} is neither a page id nor a path in repo/")
        else:
            spans.append((text.index(words), text.index(words) + len(words), path))
            if to in first:  # the code says these words too: in a step of that program, which the link lights
                i = next(k for k, p in enumerate(pages) if p["id"] == to)
                hit = [n for n, st in pages[i].get("steps", {}).items() if norm(words) in norm(st["comment"])]
                if hit:
                    lit[words] = (i, hit[0], pages[i]["steps"][hit[0]]["file"])
                else:
                    problems.append(f"links: {words!r} leads to {to}, but no step comment of {to} says these words")
            elif norm(words) not in plain_text(path, files, pages):
                problems.append(f"links: {words!r} leads to {path}, which doesn't say these words (its header or its folder's README)")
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
            part = {"words": text[at:start]}, {"words": text[start:end], "to": path}
            if text[start:end] in lit:
                part[1].update(zip(("page", "step", "to"), lit[text[start:end]]))
            elif text[start:end] in spot:
                part[1]["lines"] = list(spot[text[start:end]])
            parts += part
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
    problems += check_header(page, files)
    problems += [f"{pid}: {p}" for p in (purpose_header(f, files[f]) for f in page["files"] if not f.endswith(".py")) if p]
    found, dup = find_steps(files, page)
    problems += dup
    for n, st in found.items():
        problems += check_step(pid, n, st, files)
    printed = {int(m) for m in re.findall(r"^\[(\d+)\]", out, re.M)}
    if not found:
        problems.append(f"{pid}: no '# Step 1:' comment in {', '.join(page['files'])}")
    for n in range(1, max(printed | set(found), default=0) + 1):
        if n not in found:
            problems.append(f"{pid}: no '# Step {n}:' comment in {', '.join(page['files'])}")
        elif not found[n]["action"]:
            problems.append(f"{pid}: 'Step {n}:' has no action")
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


def read_repo(repo: Path, where: str) -> tuple[list[Path], dict[str, str], list[str]]:
    """Every file of repo/ as text, and what must not be in one: a key, a .env, a leftover of a test run."""
    paths, files, problems = repo_files(repo), {}, []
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
    return paths, files, problems


def check_programs(where: str, kind: str, root: Path, files: dict[str, str], pages: list[dict], about: object, ids: list[str],
                   pool: ThreadPoolExecutor, tasks: dict, weights: dict) -> tuple[list[dict], list[str]]:
    """One project: its programs are named, run and checked, its folders and READMEs are as AUTHORING.md says, and its
    tests pass. `files` are the project's own, by their path inside it. Returns the programs that ran, and the problems."""
    problems = [f"{where}: repo/{f.name} differs from common/{f.name} (run build_live.py --sync)" for f in COMMON.iterdir()
                if f.is_file() and (not (root / f.name).is_file() or (root / f.name).read_bytes() != f.read_bytes())]
    if "README.md" not in files:
        problems.append(f"{where}: repo/README.md is missing")
    if len(pages) != len(ids):
        problems.append(f"{where}: {len(pages)} pages, expected {len(ids)}")
    ok = []
    for i, (want, page) in enumerate(zip(ids, pages), 1):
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
    problems += [f"{where}: {p}" for p in check_project(files, ok)]
    problems += [f"{where}: {p}" for p in exam_text(files)]
    problems += [f"{where}: {p}" for p in check_about(about, files, flow=kind != "cases")]
    tests = pool.submit(run_tests, root, where, max(len(ids), 2))
    for page, (out, bad) in zip(ok, pool.map(lambda p: run_page(root, p), ok)):
        page["output"] = out
        problems += bad or check_page(page, kind, files, out, weights)
        problems += [f"{page['id']}: task {t} is not in tasks.json" for t in page["tasks"] if t not in tasks]
    problems += tests.result()
    return [p for p in ok if "steps" in p], problems


def check_problem(problem: object, lines: list[str], where: str) -> list[str]:
    """A case study's problem as the library's scenario page words it: paragraphs, {"list": [...]} and {"code": [...]},
    every line word for word from the sheet (workbook.py)."""
    shape = (f'{where}: "problem" is the case study\'s problem, word for word from the scenario page: a list of paragraphs, '
             '{"list": [lines]} or {"code": [lines]}')
    if not isinstance(problem, list) or not problem:
        return [shape]
    problems = []
    for item in problem:
        texts = [item] if isinstance(item, str) else (item.get("list") or item.get("code") or []) if isinstance(item, dict) and len(item) == 1 else []
        if not texts or not all(isinstance(t, str) for t in texts):
            return [shape]
        problems += [f"{where}: problem: not in the sheet's case study, word for word: {t[:80]!r}" for t in texts if not workbook.quoted(t, lines)]
    return problems


NUMBER_ONLY = re.compile(r"(?:MCQ\s+)?(?:Question|Case Study|Step|Scenario)\s*#?[\dA-Z.]*:?", re.I)


def check_covers(page: dict, task: str) -> list[str]:
    """A domain page's program names what it covers of its task statement's library page: the titles of case studies,
    questions or steps there, each with the step of the program that shows it."""
    covers, pid, heads = page.get("covers"), page["id"], workbook.task_headings(task)
    if not isinstance(covers, list) or len(covers) < 2 or not all(isinstance(c, dict) and set(c) == {"name", "step"} for c in covers):
        return [f'{pid}: "covers" lists 2 or more things of Task {task}\'s library page that the program shows: '
                '[{"name": a case study or question title there, "step": the step that shows it}]']
    problems = []
    for c in covers:
        if NUMBER_ONLY.fullmatch(workbook.clean(str(c["name"]))) or len(str(c["name"])) < 10 or not workbook.quoted(str(c["name"]), heads):
            problems.append(f"{pid}: covers: {c['name']!r} is not the title of a case study, question or step on Task {task}'s page")
        if str(c["name"]).rstrip().endswith("?"):  # no question of the library is repeated on a code page
            problems.append(f"{pid}: covers: {c['name']!r} is a question; name the case study, title or step instead")
        if str(c["step"]) not in page.get("steps", {}):
            problems.append(f"{pid}: covers: {c['name']!r} points at step {c['step']}, which the program doesn't have")
    return problems


def developer_steps(readme: str, files: dict[str, str], where: str, program: dict | None) -> tuple[list[dict], list[str]]:
    """A case study's developer steps, in the case study's order: the README's table "The case study's step | Where it is
    in this project | Steps in the run", which the right pane shows as one timeline. Every step names at least one file
    or folder; the third column lists the program's steps (# Step n:) that carry it out, or '–'. Every step of the
    program belongs to one row."""
    table = re.search(r"^\|[^\n]*step[^\n]*\|\n\|[-:| ]+\|\n((?:\|.*\|(?:\n|$))+)", readme, re.M | re.I)
    if not table:
        return [], [f"{where}: README.md needs the table \"The case study's step | Where it is in this project | Steps in the run\""]
    folders = {"/".join(f.split("/")[:i]) for f in files for i in range(1, f.count("/") + 1)}
    have = set((program or {}).get("steps", {}))
    steps, problems, used = [], [], []
    for row in table[1].strip().splitlines():
        cells = [c.strip() for c in row.strip().strip("|").split("|")]
        if len(cells) != 3:
            problems.append(f"{where}: README.md: the developer steps' table has 3 columns (step, where, steps in the run): {row[:90]!r}")
            continue
        if not any(c.rstrip("/") in files or c.rstrip("/") in folders for c in re.findall(r"`([^`]+)`", cells[1])):
            problems.append(f"{where}: README.md: this step names no file of the project, so it can't be opened: {row[:90]!r}")
            continue
        nums = re.findall(r"\d+", cells[2])
        if not nums and cells[2] not in ("–", "-"):
            problems.append(f"{where}: README.md: 'Steps in the run' is step numbers (3, 4) or '–': {row[:90]!r}")
        if program and (bad := [x for x in nums if x not in have]):
            problems.append(f"{where}: README.md: the program has no step {', '.join(bad)}: {row[:90]!r}")
        used += nums
        steps.append({"do": re.sub(r"^\d+\.\s+", "", cells[0]), "where": cells[1], "steps": nums})
    if program and (missing := sorted(have - set(used), key=int)):
        problems.append(f"{where}: README.md: no developer step lists the program's step {', '.join(missing)} under 'Steps in the run'")
    return steps, problems


@lru_cache(maxsize=1)
def course() -> tuple[dict[str, list[dict]], dict[str, dict]]:
    """The course guide's lectures per task statement (task-5-1), and each task's explainer (its problem and the fix)."""
    guide = course_merge.load()
    specs = json.loads((course_merge.HERE / "content" / "workflows.json").read_text(encoding="utf-8"))["workflows"]
    specs = specs.values() if isinstance(specs, dict) else specs
    return course_merge.attachments(guide, course_merge.load_map()), {p: s for s in specs for p in s["pages"]}


def lecture_out(lec: dict) -> dict:
    """What the right pane shows of a lecture: its description, the problem, the solution, the flow and its sample files."""
    show = next((b for b in lec["shown"] if b["kind"] == "explainer"), {})
    return {"ref": lec["ref"], "title": lec["title"], "about": [x for b in lec["shown"] if b["kind"] in ("prose", "note", "list") for x in b["lines"]],
            "problem": show.get("problem", ""), "solution": show.get("solution", ""),
            "flow": [{"label": lane["label"], "loop": bool(lane.get("loop")), "steps": [s["text"] for s in lane["steps"]]} for lane in show.get("lanes", [])],
            "files": course_merge.sample_paths(lec)}


def course_folder(lectures: dict[str, list[dict]]) -> dict[str, str]:
    """The course/ folder of a domain's project: the samples of its tasks' lectures (from ../ccaf/course/samples), a README."""
    files, rows, needs = {}, [], set()
    for task, lecs in lectures.items():
        for lec in lecs:
            paths = course_merge.sample_paths(lec)
            for path in paths:
                files[path] = (course_merge.COURSE / "samples" / path.removeprefix("course/")).read_text(encoding="utf-8")
                needs |= set(re.findall(r"^\s*(?:from|import) (anthropic|claude_agent_sdk|mcp|pydantic|jsonschema)\b", files[path], re.M))
            rows.append(f"| Task {task} | {lec['ref']} {lec['title']} | " + ", ".join(f"`{p.removeprefix('course/')}`" for p in paths) + " |")
    pip = " ".join(sorted(x.replace("_", "-") for x in needs))
    files["course/README.md"] = f"""# course/

The samples of the course lectures that belong to this domain's tasks, one folder per course module. Each file starts
with the problem and how the code solves it; the page's right pane has the same lectures under their task.

They are separate from the project: each file runs on its own, and the Python files call real Claude.

1. `pip install {pip}`
2. Set your key in the terminal: `set ANTHROPIC_API_KEY=your-key` (Windows cmd), `export ANTHROPIC_API_KEY=your-key` (Mac/Linux)
3. For example: `python {next(p for p in files if p.endswith('.py'))}`

| Task | Lecture | Files here |
| --- | --- | --- |
""" + "\n".join(rows) + "\n"
    return files


def imported_folders(top: str, files: dict) -> list[str]:
    """The other top-level folders a task folder's Python imports from, and theirs in turn: its own page shows them."""
    tops = {p.split("/")[0] for p in files if "/" in p}
    seen, todo = set(), [top]
    while todo:
        here = todo.pop()
        for path, text in files.items():
            if path.startswith(here + "/") and path.endswith(".py"):
                for name in re.findall(r"^\s*(?:from|import)\s+([A-Za-z_]\w*)", text, re.M):
                    if name in tops and name != top and name not in seen:
                        seen.add(name)
                        todo.append(name)
    return sorted(seen)


def row_at(text: str, line: int, python: bool) -> tuple[int, int, str] | None:
    """A row of an explanation, for the code that starts at `line` (0-based): the lines it lights (1-based, inclusive, the
    comment right above included) and the code as the page shows it, copied from the file. A statement is shown whole; a
    def, an if or a loop by its own line, and an if lights the part that runs when it is true. A line inside a statement
    of several lines (an entry of a list or a dict, a named argument) is a row too: the part that starts there, whole.
    None for a line that holds no code."""
    lines = text.splitlines()
    if not python:
        return line + 1, line + 1, lines[line].strip()
    tree = ast.parse(text)
    starts = [n for n in ast.walk(tree) if isinstance(n, ast.stmt) and n.lineno - 1 == line]
    if not starts:
        if not lines[line].strip() or lines[line].strip().startswith("#"):
            return None
        # A part of a longer statement: what starts at the line's first character, with a dict key's value.
        col, ends = len(lines[line]) - len(lines[line].lstrip()), [line]
        for n in ast.walk(tree):
            ends += [v.end_lineno - 1 for k, v in zip(n.keys, n.values) if k and (k.lineno - 1, k.col_offset) == (line, col)] if isinstance(n, ast.Dict) else []
            ends += [n.end_lineno - 1] if isinstance(n, (ast.expr, ast.keyword)) and (n.lineno - 1, n.col_offset) == (line, col) else []
        first, last = line, max(ends)
        while lines[first - 1].strip().startswith("#"):
            first -= 1
        return first + 1, last + 1, "\n".join([lines[line].strip()] + ["    " + more.strip() for more in lines[line + 1:last + 1]])
    node, first, last = starts[0], line, starts[0].end_lineno - 1
    shown = last
    if hasattr(node, "body"):  # a def, an if, a loop: its own line, up to the colon
        shown = next(i for i in range(first, last + 1) if lines[i].split("#")[0].rstrip().endswith(":"))
        last = node.body[-1].end_lineno - 1 if isinstance(node, ast.If) else shown
    while first > 0 and lines[first - 1].strip().startswith("#") and not PRACTICE.search(lines[first - 1]) and not STEP.match(lines[first - 1]):
        first -= 1
    # A statement over several lines keeps its lines; the ones after the first start four spaces in, whatever their
    # indent in the file, so a narrow pane doesn't wrap them into empty-looking rows.
    return first + 1, last + 1, "\n".join([lines[line].strip()] + ["    " + more.strip() for more in lines[line + 1:shown + 1]])


def needs_row(source: str, lo: int, hi: int) -> list[int]:
    """The lines (1-based) of lo..hi that an explanation must have a row for: every def, if, loop and return. One that
    only writes to the log needs none, and a return right under an if is told with that if."""
    logs = lambda n: isinstance(n, ast.Expr) and isinstance(n.value, ast.Call) and ast.unparse(n.value.func).split(".")[-1] in ("log", "print", "say")  # noqa: E731
    tree = ast.parse(source)
    under_if = {id(c) for n in ast.walk(tree) if isinstance(n, ast.If) for c in [*n.body, *n.orelse]}
    need = []
    for n in ast.walk(tree):
        if not isinstance(n, ast.stmt) or not lo <= n.lineno <= hi:
            continue
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) or (isinstance(n, ast.Return) and id(n) not in under_if) or \
                (isinstance(n, (ast.If, ast.For, ast.AsyncFor, ast.While)) and not all(map(logs, [*n.body, *n.orelse]))):
            need.append(n.lineno)
    return sorted(need)


def check_explain(g: dict, at: str, files: dict, problems: list[str], lit: tuple[str, int, int] | None = None, output: str = "",
                  others: dict[str, str] | None = None) -> dict:
    """A bullet's explanation, shown under it when it is clicked: only the code that the bullet lights, and proof that it
    does what the exam's line says. "explain": {"rule": what the exam's bullet means, "lines": [{"code", "does"}],
    "proof": {"say", "run"}}. A row's "code" is the start of a lit line; the page shows that line copied from the file, so
    it can't differ from the code. The rows are in the lit lines (`lit`: file, from, to), in their order, and every def, if,
    loop and return there has one (needs_row). "does" says what the line does and which part of the rule it shows. "run"
    are lines that the program prints (`output`), in their order; "say" says what they show. When the task's own program
    never runs the lit code, "program" names the project's program that does (`others`: its output by its file). The explanation says the
    bullet's own "words". A backticked path is a file or folder of the project (the page makes it a link), a backticked
    name() a function of it. Pages not rewritten yet have rule and how alone, 4 sentences in all."""
    e = g.get("explain")
    if "why" in g:
        problems.append(f"{at}: \"why\" is gone: say it in \"explain\" (rule, lines, proof)")
    full = isinstance(e, dict) and "lines" in e
    said = lambda v: isinstance(v, str) and bool(v.strip())  # noqa: E731
    ok = isinstance(e, dict) and set(e) == ({"rule", "lines", "proof"} if full else {"rule", "how"}) and said(e["rule"]) and (full or said(e["how"]))
    if ok and full:
        p = e["proof"]
        ok = isinstance(e["lines"], list) and 1 <= len(e["lines"]) <= 10 \
            and all(isinstance(r, dict) and set(r) == {"code", "does"} and all(map(said, r.values())) for r in e["lines"]) \
            and isinstance(p, dict) and set(p) - {"program"} == {"say", "run"} and said(p["say"]) \
            and isinstance(p["run"], list) and 1 <= len(p["run"]) <= 5 and all(map(said, p["run"]))
    if not ok:
        problems.append(f"{at}: \"explain\": {{\"rule\", \"lines\": [{{\"code\", \"does\"}}], \"proof\": {{\"say\", \"run\": [1-5 lines of the output]}}}} (AUTHORING.md)")
        return {}
    texts = [("rule", e["rule"], 260)] + ([(f"{r['code'][:40]!r}", r["does"], 320) for r in e["lines"]] + [("proof", e["proof"]["say"], 340)]
                                          if full else [("how", e["how"], 260)])
    defined = {m[1] for f, t in files.items() if f.endswith(".py") and not f.startswith("course/")
               for m in re.finditer(r"^\s*(?:async\s+)?def\s+(\w+)", t, re.M)}
    for k, t, most in texts:
        if len(t) > most:
            problems.append(f"{at}: explain {k} is {len(t)} characters (at most {most})")
        if re.search(r"\bClaude\b(?! Code| Agent SDK| API)", t):
            problems.append(f"{at}: explain {k}: say 'the model', not 'Claude'")
        for tok in re.findall(r"`([^`]+)`", t):
            path = tok.rstrip("/")
            if "/" in tok and " " not in tok and not tok.startswith(("~", "/", "$", "http")) and path not in files \
                    and not any(f.startswith(path + "/") for f in files):
                problems.append(f"{at}: explain {k}: `{tok}` is not a file or folder of the project")
            if full and re.fullmatch(r"\w+\(\)", tok) and tok[:-2] not in defined:
                problems.append(f"{at}: explain {k}: `{tok}` is not a function of the project")
    if not full:
        if len(re.findall(r"[.!?](?:\s|$)", e["rule"].strip() + " " + e["how"].strip())) > 4:
            problems.append(f"{at}: explain: at most 4 sentences in rule and how together")
        return e
    whole = norm(" ".join(t for _, t, _ in texts))
    problems += [f"{at}: explain doesn't say the bullet's words {w!r}, so it doesn't answer the exam's line" for w in g.get("words", []) if norm(w) not in whole]
    if not lit or lit[0] not in files:
        problems.append(f"{at}: explain: the bullet lights no lines, so its rows have no code to show")
        return {}
    path, lo, hi = lit
    source, python, rows, last = files[path], path.endswith(".py"), [], lo - 2
    code = source.splitlines()
    for r in e["lines"]:
        # A "#" line of a Python file is a comment, not code; in Markdown it is a heading, which a row may quote.
        line = next((i for i in range(last + 1, hi) if code[i].strip().startswith(r["code"].strip())
                     and not code[i].strip().startswith(("#", "<!--") if python else "<!--")), None)
        row = row_at(source, line, python) if line is not None else None
        if not row:
            problems.append(f"{at}: explain: no lit line starts with {r['code']!r} ({path}:{lo}-{hi}, behind the row before it): "
                            "a row is a line that the bullet lights, word for word and in the code's order")
            continue
        last = line
        # A statement that a later row goes into is shown by its first line: its parts follow, each with its own row.
        if rows and rows[-1]["lines"][1] > line and "\n" in rows[-1]["code"] and rows[-1]["at"] != line + 1:
            rows[-1]["code"] = rows[-1]["code"].split("\n")[0]
        rows.append({"code": row[2], "does": r["does"], "lines": [row[0], row[1]], "at": line + 1})
    if python:
        have = {r.pop("at") for r in rows}
        problems += [f"{at}: explain: the bullet lights {code[n - 1].strip()!r} ({path}:{n}), so it needs a row" for n in needs_row(source, lo, hi) if n not in have]
    if "program" in e["proof"]:
        if e["proof"]["program"] not in (others or {}):
            problems.append(f"{at}: explain proof: \"program\" is the program of another task of this project "
                            f"({', '.join(sorted(others or {}))}), and only when this task's own program doesn't run the lit code")
        output = (others or {}).get(e["proof"]["program"], "")
    printed, seen = [line.strip() for line in output.splitlines()], -1
    for want in e["proof"]["run"]:
        seen = next((i for i in range(seen + 1, len(printed)) if printed[i] == want.strip()), None)
        if seen is None:
            problems.append(f"{at}: explain proof: the program doesn't print {want!r} (or not behind the line before it): a proof quotes the run, word for word")
            break
    return {"rule": e["rule"], "lines": rows, "proof": e["proof"]}


def statement_links(page: dict, task: dict, files: dict, problems: list[str]) -> dict:
    """A task's Knowledge and Skills bullets, word for word, each with where its program shows it: pages.json "guide"
    on the task's page, {"k1": {"step": 2}, "s3": {"file": "loop/old_loops.py"}} (k: knowledge, s: skills, from 1).
    Every bullet needs one, as every step of an exercise has its code: a step of the task's own program (its file and
    [n] light up), or a file of the project."""
    guide, out, tied = page.get("guide") or {}, {}, page.setdefault("tied", {})
    for key, letter in (("knowledge", "k"), ("skills", "s")):
        out[key] = []
        for i, text in enumerate(task.get(key, []), 1):
            g, at = guide.get(f"{letter}{i}") or {}, f"{page.get('id')}: guide {letter}{i}"
            words = g.get("words") if isinstance(g.get("words"), list) else []
            if "step" in g:
                st = page.get("steps", {}).get(str(g["step"]))
                lit = (st["file"], st["from"], st["to"]) if st else None
            else:
                spot = find_anchor(files, g["file"], g["at"]) if "at" in g and g.get("file") in files else None
                lit = (g["file"], *spot) if spot else None
            explain = check_explain(g, at, files, problems, lit, page.get("output", ""), page.get("others"))
            if not words:
                problems.append(f"{at}: \"words\": the bullet's own words that the code's comment says too, word for word "
                                f"(one or more of {text[:60]!r}…)")
            for w in words:
                if not is_phrase(w) or norm(w) not in norm(text):
                    problems.append(f"{at}: words: {w!r} is not two or more words of the bullet, word for word")
            if "step" in g and str(g["step"]) in page.get("steps", {}):
                st = page["steps"][str(g["step"])]
                for w in words:
                    if norm(w) not in norm(st["comment"]):
                        problems.append(f"{at}: words: {w!r} is not in the comment of Step {g['step']} ({st['file']}:{st['from']})")
                    else:
                        tied.setdefault(int(g["step"]), []).append(w)
                out[key].append({"text": text, "step": str(g["step"]), "to": st["file"], "explain": explain, "words": words,
                                 "lines": [st["from"], st["to"]]})
            elif "file" in g and (g["file"] in files or any(f.startswith(g["file"].rstrip("/") + "/") for f in files)):
                said = plain_text(g["file"], files, [page])
                problems += [f"{at}: words: {w!r} is not in {g['file']} (its header or its folder's README)" for w in words if norm(w) not in said]
                link = {"text": text, "to": g["file"], "explain": explain, "words": words}
                span = find_anchor(files, g["file"], g["at"]) if "at" in g else None
                if g["file"] in files and not span:
                    problems.append(f"{at}: \"at\": name the function, class, heading or key of {g['file']} that shows the bullet, "
                                    "so its lines light up" + (f" ({g['at']!r} is not one)" if "at" in g else ""))
                if span:
                    link["lines"] = list(span)
                out[key].append(link)
            else:
                problems.append(f"{at}: give the step of this program or the file of the project that shows {text[:60]!r}…")
                out[key].append({"text": text})
    stray = set(guide) - {f"{l}{i}" for key, l in (("knowledge", "k"), ("skills", "s")) for i in range(1, len(task.get(key, [])) + 1)}
    problems += [f"{page.get('id')}: guide {k} names no bullet of its task" for k in sorted(stray)]
    return out


def said_of(page: dict, tasks: dict, problems: list[str]) -> dict:
    """A domain's program: its steps say the words of its task statement's bullets ("words" in "guide", read by
    statement_links first), and "say" ties the steps no bullet leads to. Returns nothing for the section itself."""
    page["said"], bad = check_said(page["id"], page.get("say", {}), statement_text(page, tasks), page["steps"],
                                   {int(n): w for n, w in page.pop("tied", {}).items()})
    problems += bad
    return {}


def page_out(p: dict) -> dict:
    """What the web page needs of a program. In a page of several projects, its paths start with its project's folder."""
    base = p.get("base", "")
    at = (lambda f: f"{base}/{f}") if base else (lambda f: f)
    change = {"files": lambda v: [at(f) for f in v], "run": at, "steps": lambda v: {n: {**st, "file": at(st["file"])} for n, st in v.items()}}
    out = {k: change.get(k, lambda v: v)(p[k]) for k in ("title", "files", "run", "module", "steps", "output", "live", "said") if k in p}
    return out | ({"base": base} if base else {})


# Where the CCAF library publishes each task statement (its data/index.json, built before this by build.py): the task's
# own page is written there, so the address says which task it is (.../agentic-loop-implementation/task1a).
LIBRARY_INDEX = HERE.parent / "ccaf" / "site" / "data" / "index.json"


def task_pages(template: str, shared: dict, sections: list[dict], spec: dict, data: dict, domain_href: str, zip_path: str,
               n: int) -> str:
    """One page per task of a domain: the domain's project and page, with `focus` on that task. Returns a note for the
    report line ("" when the library's index isn't there yet: `--only` before a full build)."""
    if not LIBRARY_INDEX.is_file():
        return " (task pages skipped: build the CCAF library first, python build.py)"
    hrefs = {p["slug"]: p["href"] for p in json.loads(LIBRARY_INDEX.read_text(encoding="utf-8"))}
    made = 0
    for i, s in enumerate(sections):
        slug = "task-" + s["kicker"].removeprefix("Task ").replace(".", "-")
        href = hrefs.get(slug, "")
        if not re.fullmatch(r"[a-z0-9-]+/[a-z0-9-]+/task\d[a-z]", href):
            continue  # the library still sends this task elsewhere
        title = f"{s['kicker']}: {s['title']}"
        back = (f'<a class="home-link" href="/CCAF/#nav-{slug}" title="Back to this task in the CCAF library\'s menu">'
                '&larr; CCAF<span class="hide-s"> library</span></a>')
        page = shared | {"focus": i, "label": s["kicker"], "libraryLabel": f"Domain {n} project"}
        html = template
        for key, value in {"__TITLE__": s["title"], "__LABEL__": s["kicker"], "__KIND__": "Task", "__TAB__": "Task",
                           "__INTRO__": f"{title}: the exam guide's text and the code that shows it.".replace('"', "&quot;"),
                           "__BACK__": back, "__ZIP__": zip_path, "__LIBRARY__": domain_href, "__DATA__": embed(page)}.items():
            html = html.replace(key, value)
        out = SITE / f"{href}.html"
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(html, encoding="utf-8")
        if not (out.parent / "index.html").exists():  # the task's folder on its own leads to its page
            (out.parent / "index.html").write_text(redirect_page(out.stem), encoding="utf-8")
        made += 1
    return f" + {made} task pages"


def build(kind: str, n: int, pool: ThreadPoolExecutor, tasks: dict, weights: dict, briefs: dict, template: str) -> tuple[list[str], str]:
    spec, src = KINDS[kind], HERE / kind / str(n)
    repo, where = src / "repo", f"{kind}/{n}"
    if not (src / "pages.json").is_file():
        return [f"{where}: no pages.json"], ""
    data = json.loads((src / "pages.json").read_text(encoding="utf-8"))
    paths, files, problems = read_repo(repo, where)
    one = lambda i: f"{spec['prefix']}{n}.{i}"
    sections, tags, shown, extra = [], {}, {}, {}
    if kind == "cases":  # one complete project per case study of the scenario's library page, under a short README
        brief, title = briefs[f"scenarios/{n}"], briefs[f"scenarios/{n}"]["title"]
        projects, sheet, pages = data.get("projects", []), workbook.case_studies(n), []
        if [p.get("case") for p in projects] != [c["n"] for c in sheet]:
            problems.append(f"{where}: projects: one per case study of Scenario {n}'s sheet, in its order: " + ", ".join(f"{c['n']} {c['title']!r}" for c in sheet))
        for k, (proj, case) in enumerate(zip(projects, sheet), 1):
            folder, at = str(proj.get("folder", "")), f"{where}/{proj.get('folder', '')}"
            if not re.fullmatch(rf"{k}-[a-z0-9]+(?:-[a-z0-9]+)*", folder) or not (repo / folder).is_dir():
                problems.append(f"{where}: project {k}: \"folder\" is its folder in repo/, named '{k}-' and a few words (1-tool-ordering)")
                continue
            own = {f[len(folder) + 1:]: text for f, text in files.items() if f.startswith(folder + "/")}
            good, bad = check_programs(at, kind, repo / folder, own, [proj.get("page") or {}], proj.get("about"), [one(k)], pool, tasks, weights)
            problems += bad
            if workbook.clean(str(proj.get("title", ""))) != case["title"]:
                problems.append(f"{at}: title is not the case study's: {case['title']}")
            problems += check_problem(proj.get("problem"), case["lines"], at)
            steps, bad = developer_steps(own.get("README.md", ""), own, at, good[0] if good else None)
            problems += bad
            for p in good:
                sheet_text = [x for x in case["lines"] if not re.match(r"\s*[A-E]\)", x) and not x.rstrip().endswith("?")]
                p["said"], bad = check_said(p["id"], p.get("say"), sheet_text + statement_text(p, tasks), p["steps"], {})
                problems += [f"{at}: {x}" for x in bad]
                p["base"] = folder
                sections.append({"kicker": f"Case study {k}", "title": case["title"], "to": folder, "base": folder, "page": len(pages),
                                 "program": f"{folder}/{p['run']}", "problem": proj.get("problem"), "fix": steps, "about": proj.get("about")})
                tags[folder] = f"Case {k}"
                pages.append(p)
        stray = sorted({f.split("/")[0] for f in files} - {str(p.get("folder")) for p in projects} - {"README.md"})
        problems += [f"{where}: repo/{x} belongs in a case study's project (only README.md sits beside the projects)" for x in stray]
        if "README.md" not in files:
            problems.append(f"{where}: repo/README.md is missing (the page's front page: the scenario, its case studies, set-up, the tree)")
        elif not problems:
            problems += [f"{where}: {p}" for p in check_readme(files["README.md"], files, [page_out(p) for p in pages])]
        shown = {"domains": brief["domains"], "text": [[{"words": x}] for x in SENTENCE.split(brief["text"])]}
        label, library = f"Case studies \u00b7 Scenario {n}", (f"live-example{n}", f"Live example {n}")
    elif kind == "domains":  # one project; one program per task statement of the domain
        title, mine, pages = DOMAINS.get(n, ""), [t for t in tasks if t.split(".")[0] == str(n)], data.get("pages", [])
        ok, bad = check_programs(where, kind, repo, files, pages, data.get("about"), [one(i) for i in range(1, len(mine) + 1)], pool, tasks, weights)
        problems += bad
        lectures, _ = course()
        lectures = {t: lectures.get("task-" + t.replace(".", "-"), []) for t in mine}
        for page, t in zip(pages, mine):
            if (page.get("tasks") or [""])[0] != t:
                problems.append(f"{page.get('id')}: its first task must be {t}: one program per task statement, in the exam guide's order")
            elif page in ok:
                page["others"] = {p["run"]: p.get("output", "") for p in ok if p is not page}  # for a proof that another task's program prints
                problems += check_covers(page, t)
                top = page["run"].split("/")[0]
                if top in tags:
                    problems.append(f"{page['id']}: {top}/ already holds the program of {tags[top]}: one top-level folder per task statement")
                tags[top] = f"Task {t}"
                slug = t.replace(".", "-")
                # Not shown in the right pane (only "How this project works" is): Run, the tree's tags, the way back
                # to the library and a lecture's sample still go by the task the open file belongs to.
                sections.append({"kicker": f"Task {t}", "title": tasks[t]["title"], "href": f"/CCAF/#nav-task-{slug}", "to": page["files"][0],
                                 "page": pages.index(page), "program": page["run"],
                                 "statement": statement_links(page, tasks[t], files, problems),
                                 **said_of(page, tasks, problems),
                                 "lectures": [{"id": x["id"], "files": lecture_out(x)["files"]} for x in lectures[t]],
                                 "uses": imported_folders(page["files"][0].split("/")[0], files)})
        named = {m.split("/")[0] for step in (data.get("about") or {}).get("flow") or [] for m in re.findall(r"`([^`]+)`", step)}
        problems += [f"{where}: about.flow: no step names a file or folder of {tags[top]} ({top}/); each task's tag on the page comes from there"
                     for top in tags if top not in named]
        if not problems:  # after the project's own checks: the lectures' samples are not part of its programs
            extra = course_folder(lectures)
            files |= extra
            data["about"]["structure"]["course/"] = "The samples of the course lectures, one folder per course module, for the tasks of this domain."
            problems += [f"{where}: {f} has something that looks like a real API key" for f, text in extra.items() if KEY.search(text)]
        shown = {"weight": weights.get(title, 0), "tasks": len(mine), "domain": n}
        problems += [f"{where}: tasks.json: Task {t} needs its \"knowledge\" and \"skills\" bullets, word for word from the exam guide"
                     for t in mine if not (tasks[t].get("knowledge") and tasks[t].get("skills"))]
        label, library = f"Domain {n}", ("", "")  # no link out: the right pane quotes the task statement itself
    else:
        brief, title, pages = briefs[where], briefs[where]["title"], data.get("pages", [])
        ok, bad = check_programs(where, kind, repo, files, pages, data.get("about"), [one(i) for i in range(1, spec["pages"] + 1)], pool, tasks, weights)
        problems += bad
        shown = {"domains": brief["domains"]}  # the exam's text, broken down
        for i, p in enumerate(ok):
            source = [brief["steps"][i]] if kind == "exercises" and i < len(brief["steps"]) else [brief.get("text", "")]
            p["said"], bad = check_said(p["id"], p.get("say"), source + statement_text(p, tasks), p["steps"], {})
            problems += [f"{where}: {x}" for x in bad]
        if kind == "exercises":
            shown |= {"objective": brief["objective"], "steps": [{"to": p["files"][0], "lines": SENTENCE.split(s)} for p, s in zip(ok, brief["steps"])]}
        elif len(ok) == spec["pages"]:
            shown["text"], bad = text_links(brief["text"], data.get("links", {}), ok, files)
            problems += [f"{where}: {p}" for p in bad]
        label, library = f"{spec['word']} {n}", None
    if data.get("title") != title:
        problems.append(f"{where}: title is not the exam's: {title}")
    problems += [f"{where}: moved: {old!r} leads to {new!r}, which is not in repo/" for old, new in data.setdefault("moved", {}).items() if new not in files]
    problems += [f"{where}: moved: {old!r} still exists in repo/, so its address works as it is" for old in data["moved"] if (repo / old).exists()]
    if problems:
        return problems, ""

    name, leaf = name_slug(data["title"]), f"{spec['label']}{n}"
    folder = SITE / name
    folder.mkdir(parents=True, exist_ok=True)
    shown_pages = [page_out(p) for p in pages]
    live = [p["run"] for p in shown_pages if p.get("live", True) is not False]
    zip_path = f"/CCAF/{name}/{leaf}.zip"
    to_library = (f"/CCAF/{name}/{library[0]}" if library[0] else "/CCAF/") if library else "/CCAF/"
    shared = {"kind": kind, "title": data["title"], "label": label, "root": f"ccaf-{leaf}", "files": files, "moved": data["moved"], "brief": shown,
              "about": data.get("about"),
              "livePrograms": f"Programs that do call Claude: {', '.join(live)}." if live else "",
              "pages": shown_pages}
    if library:  # a page made from the library's own pages: its sections, and what the tree says beside a folder
        shared |= {"sections": sections, "tags": tags, "libraryLabel": library[1]}
    # The way back to this page's entry in the library's left menu, where every entry of a code page has an id
    # (render_nav and live_nav in ../ccaf/build_site.py). On a domain it follows the open task.
    # A live example has no menu entry of its own: it is reached from its scenario, so it goes back there.
    entry = f"/CCAF/#nav-scenario-{n}" if kind in ("cases", "scenarios") else sections[0]["href"] if kind == "domains" else f"/CCAF/#nav-{leaf}"
    back = f'<a class="home-link" href="{entry}" title="Back to this page in the CCAF library\'s menu">&larr; CCAF<span class="hide-s"> library</span></a>'
    html = template
    for key, value in {"__TITLE__": data["title"], "__LABEL__": shared["label"], "__KIND__": spec["word"], "__TAB__": spec.get("tab", spec["word"]), "__INTRO__": data["intro"].replace('"', "&quot;"),
                       "__BACK__": back, "__ZIP__": zip_path, "__LIBRARY__": to_library, "__DATA__": embed(shared)}.items():
        html = html.replace(key, value)
    (folder / f"{leaf}.html").write_text(html, encoding="utf-8")
    tasks_note = ""
    if kind == "domains":  # one page per task statement, at the task's own address (owner's choice, 24 Dec 2026)
        tasks_note = task_pages(template, shared, sections, spec, data, f"/CCAF/{name}/{leaf}", zip_path, n)
    if kind == "exercises":  # the folder on its own leads to its page, as in the libraries
        (folder / "index.html").write_text(redirect_page(leaf), encoding="utf-8")
    with zipfile.ZipFile(folder / f"{leaf}.zip", "w", zipfile.ZIP_DEFLATED) as z:
        for p in paths:
            info = zipfile.ZipInfo(f"ccaf-{leaf}/{p.relative_to(repo).as_posix()}", ZIP_TIME)
            info.external_attr = (0o755 if p.suffix == ".sh" else 0o644) << 16
            info.compress_type = zipfile.ZIP_DEFLATED
            z.writestr(info, p.read_bytes())
        for rel, text in extra.items():
            info = zipfile.ZipInfo(f"ccaf-{leaf}/{rel}", ZIP_TIME)
            info.external_attr, info.compress_type = 0o644 << 16, zipfile.ZIP_DEFLATED
            z.writestr(info, text)
    lines = sum(t.count("\n") for t in files.values())
    made = f"{len(sections)} projects \u00b7 " if kind == "cases" else ""
    return [], f"{where}: {made}{len(pages)} programs \u00b7 {len(files)} files \u00b7 {lines} lines -> {name}/{leaf}{tasks_note}"


def numbers(kind: str) -> list[int]:
    """Which pages of a kind there are: a fixed count, or every numbered folder that has a pages.json."""
    count = KINDS[kind]["count"]
    return list(range(1, count + 1)) if count else sorted(int(d.name) for d in (HERE / kind).glob("[0-9]*") if (d / "pages.json").is_file())


def projects_of(kind: str, n: int) -> list[Path]:
    """The folders that each hold one complete project: repo/ itself, or in cases/ every folder inside it."""
    repo = HERE / kind / str(n) / "repo"
    return sorted(d for d in repo.iterdir() if d.is_dir()) if kind == "cases" else [repo]


def main() -> int:
    args = sys.argv[1:]
    only = args[args.index("--only") + 1] if "--only" in args[:-1] else None
    unknown = [a for a in args if a not in ("--sync", "--only", only)]
    if unknown or ("--only" in args and only is None):   # a mistyped option must not start a full build, which empties site/ first
        print("error: usage: python build_live.py [--sync] [--only scenarios/1]" + (f" (unknown: {' '.join(unknown)})" if unknown else ""))
        return 1
    todo = [(k, n) for k in KINDS for n in numbers(k) if only in (None, f"{k}/{n}")]
    if not todo:
        print(f"error: --only takes scenarios/1..6, exercises/1..4, or a cases/N or domains/N that has a pages.json, not {only!r}")
        return 1
    if "--sync" in args:
        for k, n in todo:
            for project in projects_of(k, n):
                for f in COMMON.iterdir():
                    if f.is_file():
                        shutil.copy2(f, project / f.name)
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
            bad, line = build(k, n, pool, tasks, weights, briefs, template)
            problems += bad
            if line:
                print(line)
    for p in problems:
        print("error:", p)
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
