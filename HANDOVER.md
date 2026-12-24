# Handover: CCAF code explained in one plain-English line per section

Not published (build.py builds `_site/` from `src/` only). Delete this file when the work below is done.

## Goal

The owner reads the CCAF code pages as a beginner and can't follow today's comments: they say *what comes out*, in
shorthand, not *how a line works*, and Python shortcuts (`[… for x in y]`, `*items`, `!r`, `'s' * (n > 1)`, `a | b`) go
unexplained. Fix it with **comments only**: no change to what any code does.

## The owner's decisions (final, don't re-ask)

- **Scope:** the 491 functions in `src/ccaf-live/{domains,cases,exercises,scenarios}` that hold a `# Step N:` block
  (about 12.3k lines), plus one primer file. Not the rest of the code.
- **One `#` line per section of code.** Never two or more. It replaces the section's current how-comment; a section that
  has a comment of 2+ lines today gets it merged into one line.
- **Voice:** a university lecturer explaining to students: "We go through…", "We tell Claude…". What we do and why.
  A Python shortcut gets a few words in brackets on the same line: "(the brackets are a short for loop)".
- **No `"""` docstrings under a `def`** in those functions (212 today): each becomes one plain `#` line above its `def`.
  The docstring at the top of each FILE stays (the build requires it). A docstring that a program reads as data stays
  (e.g. `domains/3/repo/ci/request.py` reads test docstrings): the before/after snapshot shows any such case.
- **Step blocks shrink to the Step, Good and Bad lines (owner, later decision, overrides the CLAUDE.md "Step comments speak the guide's
  words, as a story" rule):** everything else in the block is stripped, because it confuses the owner. Only the bare
  `# Step N:` line (no title words after the colon), the `Good practice:` line and the `Bad practice:` line stay, word
  for word. Then the section's own one-line comment and the code. Example, `domains/3` `refine/cases.py` Step 3:
  ```python
  # Step 3:

  #   Good practice: decide the expected results yourself and write them as tests before Claude writes the code, and deny it edits to them, so the tests judge each version.

  #   Bad practice: letting Claude write the tests from the same vague request: they hold its own guess, so the code passes them and can still be wrong.

  # We list every test case for slug(), the function that turns a book's title into its web address (each Case is one input and its one right answer).
  SLUGS = [...]
  ```
  The owner's layout, exactly (final): `# Step N:`; an empty line; Good practice; an empty line; Bad practice; an empty
  line; then for every statement of code, one lecturer `#` line right above it, and an empty line between each
  comment-and-code pair. Owner's second example, `domains/3` `refine/next_message.py` `one_message()`:
  ```python
  # We write one repair request to Claude for a group of bugs that belong in the same file.
  def one_message(path: str, bugs: list[str], shared: list[str], reports: dict[str, dict]) -> str:
      # Step 6:

      #   Good practice: send related bugs in one detailed message so Claude's first fix fits them all, and independent bugs one at a time so each change is clear.

      #   Bad practice: sending related bugs one per message, or every bug at once: the first fix may break the next, or you can't tell which change moved which result.

      # For each bug we write one line: what the customer saw and the rule it breaks, then we stack the lines with "\n".join (one per line).
      text = "\n".join(f"- {bug}: {reports[bug]['seen']} The rule: {reports[bug]['rule']}" for bug in bugs)

      # If there is more than one bug, we add why they belong together (the fields they share); a single bug gets nothing extra ("").
      why = f"\nThey belong together: ..." if len(bugs) > 1 else ""

      # We put it all together: the one file to fix, the bug lines, the reason, and WE_TEST (we run the tests ourselves).
      return f"Repair this in {path}, and nothing else:\n{text}{why}\n{WE_TEST}"
  ```
  Gone from that block: the title after `# Step 3:` ("Use test-driven iteration: …"), the story paragraph ("An expected
  result is a decision…") and the "So this file holds…" fix paragraph.
  - **The build checks those parts today, so change the checks first, in the same PR as the first batch:**
    `src/ccaf-live/build_live.py` parses the block (around lines 100–170: title, two paragraphs, "how" lines) and checks
    it (`check_said()` around line 277: `say` / `words` in `pages.json` must be found in the step's text; the "two
    paragraphs of one comment line each" check around line 330). Make it accept the three-line block and still require
    Good and Bad practice; tie `say` / `words` to the code another way (e.g. the section's one-line comment, or the
    step number alone).
  - **What a click on "Step N" in the right pane lights (owner):** exactly from `# Step N:` down to the last code line of
    that step: the Good and Bad lines, the empty lines, every section comment and its code, and nothing before the Step
    line. In `failures()` (domains/3 `refine/check.py`), Step 4 lights from `# Step 4:` to the end of the `return`, and
    not `wrong = …` / `if not wrong:` above it. **Today `build_live.py` (around lines 131–145) ends the Step comment at
    the first line not starting with `#`, and the lit code at the first EMPTY line**, so with the new layout a click
    would light only `# Step 4:` and Good practice, and Bad practice would be read as code. Change both: the comment
    is `# Step N:` plus the Good and Bad lines (empty lines between all three); the lit range ends before the next
    `# Step`, or at the first line indented less than the `# Step` line (end of the function or block), trailing
    empty lines left out. For a `# Step` at module level (indent 0), end it before the next top-level `def`, `class`
    or decorator. Check several steps of each kind in the browser, including module-level ones (e.g. Step 1 of
    `domains/2` `descriptions/old_tools.py`).
  - **The right pane and the walk-through must not lose text.** Before stripping, find what `build_live.py` and
    `explain.py` (common/, prints `#` notes above each `[n]` line of a run, fed by `say` in each program) take from these
    comments, and move that text to `pages.json` first, so the pages read the same.
  - Then rewrite the rule in `CLAUDE.md` (the "Step comments speak the guide's words" bullet and the "Every key file…"
    / step-comment lines) and in `src/ccaf-live/AUTHORING.md`; `src/ccaf-live/domains/5/repo/errors/` is named there as
    the example, so update it too.
  - This applies to every `# Step N:` block in every project, not only the 491 functions (the module-level ones too).
- **Line breaks, so the comments don't run together (owner):** empty lines inside the Step block as above (after Good
  practice and after Bad practice), and an empty line before each section's one-line comment, so every comment and
  its code read as one block. No change to the code itself.
- **Keep as they are:** files that are wrong on purpose (`old_*.py`, `PULLING`, `builtin/claims-portal/`, anything a
  project's CLAUDE.md calls wrong on purpose). One exception: `domains/2/repo/descriptions/old_tools.py:32`, which the
  owner asked about, gets its comment reworded.
- Build rules for a comment in a step's code still hold: at most 200 characters, names the code (a function, variable or
  file), no exam ids (Task 2.4, C2.3), no exam notes.

## Approved samples

`domains/3/repo/refine/check.py`, `failures()`:
```python
# We write the next message to Claude about the failed test cases: what went in, what should come out, what came out.
def failures(job: Job, results: list[Result]) -> str:
    # We go through every result and keep only the failed ones in `wrong` (the brackets are a short for loop).
    wrong = [result for result in results if not result.right]

    # If nothing failed, there is nothing to tell Claude, so we return an empty text.
    if not wrong:
        return ""
    ...

    # For each failed result we write a short report: its input, the answer we expected, and what the code gave.
    blocks = [f"{job.name}: ..." for result in wrong]

    # We join the count, every report and the request to fix the rule into one message, one item per line.
    return "\n".join([f"{len(wrong)} of {len(results)} cases fail:", *blocks, "Repair the rule behind them, ..."])
```

`domains/2/repo/builtin/toolbox.py`, end of `Edit()`:
```python
        # We swap the old text for the new one; the checks above made sure it appears only once, unless replace_all is set.
        self.copy.files[name] = text.replace(old_string, new_string)

        # We tell Claude how many places changed, e.g. "1 place changed" (the "s" is added only when it is more than one).
        return f"{name}: {found} place{'s' * (found > 1)} changed"
```

`domains/2/repo/descriptions/old_tools.py:32`:
```python
    # These three tools only say they fetch something and take any text, so Claude could send a web address to load_document.
```

`domains/2/repo/servers/claims_server.py`, `catalog()`:
```python
    # We read the full text of every policy in the store, one by one.
    policies = [documents.policy_terms(policy_id) for policy_id in store.POLICIES]

    # For each policy we keep, per kind of cover, only the limit, the deductible and what is not covered.
```

## The primer: `src/ccaf-live/common/READING_PYTHON.md`

- Same voice, short sections, each with a real line from these projects and its plain version: functions, parameters vs
  arguments, `return`; list, dict, set; `for`; comprehensions as for loops in brackets; f-strings and `!r`; `*` and `**`;
  `a | b` on dicts; `with`; `async`/`await`; classes and `self`; type hints (`-> str`).
- `python build_live.py --sync` copies `common/` into every project (never edit the copies). Each project README gets one
  line in its "Project structure" tree (`├── READING_PYTHON.md   how to read the Python here`) and one sentence pointing
  to it. The build checks every file is in the tree, so it catches a missed README.
- Then add the rule (one plain `#` line per section, lecturer's "we" voice, shortcut in brackets) to `CLAUDE.md` and
  `src/ccaf-live/AUTHORING.md`, so new code follows it.

## How to run it

1. List the 491 functions, by project:
   ```python
   import ast, pathlib, re
   for s in ["domains", "cases", "exercises", "scenarios"]:
       for p in sorted(pathlib.Path("src/ccaf-live", s).rglob("*.py")):
           if p.name.startswith("old_") or "claims-portal" in p.parts:
               continue
           lines = p.read_text().splitlines()
           for n in ast.walk(ast.parse("\n".join(lines))):
               if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and any(
                       re.match(r"\s*# Step \d+:", x) for x in lines[n.lineno - 1:n.end_lineno]):
                   print(f"{p}:{n.lineno} {n.name}")
   ```
2. Before editing, take the snapshot (save `snap.py` and `cmp.py` below in the session's scratchpad):
   `python3 snap.py before`. It runs every program (`python -m …`, offline) and every project's unittest.
3. First change the build checks and move any page text out of the Step comments (see "Step blocks shrink" above),
   and check one project end to end (`python build_live.py --only domains/3`, then look at the page). Then rewrite, one batch at a time: domains 1–5, then cases 1–6, then exercises 2–4 + scenarios 1–6.
   With ultracode on, use a Workflow: one writer agent per project (give it this file), then one reviewer per batch that
   checks each comment is true, one line, plain, and that only comments changed.
4. Check each batch:
   - every Step block is `# Step N:`, an empty line, Good practice, an empty line, Bad practice, an empty line,
     with the Good and Bad lines unchanged word for word (compare them with `git diff`), and an empty line before
     each section comment;
   - only comments and function docstrings changed: `ast.dump` of each changed file, with function docstrings removed,
     is the same before and after;
   - `python3 snap.py after && python3 cmp.py before after` prints `SAME`;
   - `cd src/ccaf-live && python build_live.py --only domains/N` (or `cases/N`, `exercises/N`, `scenarios/N`);
   - at the end `python build.py --strict` (repo root).
5. Look at it in a browser (`python serve.py`), light, dark and phone width: task2a `#/descriptions/old_tools.py`,
   task2e `#/builtin/toolbox.py`, task2d `#/servers/claims_server.py`, and the domain 3 page with `refine/check.py`.
6. One commit per batch; push, open a PR, check conflicts, merge.

`snap.py` (usage `python3 snap.py OUTDIR [sections]`):
```python
import sys, json, re, pathlib, concurrent.futures as cf
sys.path.insert(0, "/home/user/edu/src/ccaf-live")
import build_live as B
root = pathlib.Path("/home/user/edu/src/ccaf-live")
out = pathlib.Path(sys.argv[1]); out.mkdir(parents=True, exist_ok=True)
jobs = []
for s in sys.argv[2:] or ["domains", "cases", "exercises", "scenarios"]:
    for n in sorted((root / s).iterdir()):
        repos = [d for d in sorted((n / "repo").iterdir()) if d.is_dir()] if s == "cases" else [n / "repo"]
        for r in repos:
            jobs.append((r, "unittest"))
            for p in sorted(r.rglob("*.py")):
                mod = ".".join(p.relative_to(r).with_suffix("").parts)
                if "tests" in p.parts or "claims-portal" in p.parts or "-" in mod:
                    continue
                if '__name__ == "__main__"' in p.read_text(encoding="utf-8"):
                    jobs.append((r, mod))
def go(job):
    r, mod = job
    code, so, se = B.run_offline(r, "1", mod)
    if mod == "unittest":
        m = re.search(r"^Ran (\d+) test.*", se, re.M)
        se = (m[0] if m else se[-800:]) + "\n" + se.strip().splitlines()[-1]
    return f"{r.relative_to(root)}::{mod}", {"code": code, "out": so, "err": se[-400:]}
with cf.ThreadPoolExecutor(8) as ex:
    res = dict(ex.map(go, jobs))
(out / "snap.json").write_text(json.dumps(res, indent=1, sort_keys=True))
print(len(res), "runs;", sum(1 for v in res.values() if v["code"]), "nonzero")
```

`cmp.py` (usage `python3 cmp.py before after [sections]`; ignores test timings, temp paths and traceback line numbers):
```python
import json, sys, re
norm = lambda v: v and {**v, "err": re.sub(r"line \d+|in [\d.]+s|/tmp/tmp\w+", "#", v["err"])[-250:]}
a = json.load(open(sys.argv[1] + "/snap.json")); b = json.load(open(sys.argv[2] + "/snap.json"))
secs = tuple(s + "/" for s in sys.argv[3:]) or ("",)
bad = [k for k in sorted(set(a) | set(b)) if k.startswith(secs) and norm(a.get(k)) != norm(b.get(k))]
print("\n".join("DIFF " + k for k in bad) or "SAME")
```
Before the change, 23 of the 190 runs exit non-zero on purpose (usage messages, `--live` only, MCP servers): compare, don't fix.

## Done already

- PR manzill-surolia/edu#56 (merged, deployed): 75 nested or two-`for` comprehensions over several lines became plain
  `for` loops, outputs unchanged.

## Pending

- **Claude:** everything in "How to run it" above, then delete this file in the last PR.
- **Owner:** paste the prompt to start the session; check the pages on edu.manzill.com once it's deployed.
