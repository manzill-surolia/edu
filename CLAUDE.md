# CLAUDE.md

edu.manzill.com: the institute homepage (`index.html`) plus one study library per exam
(`src/ccaf`, `src/az-305`, `src/az-700`) and the CCAF live code (`src/ccaf-code`, `src/ccaf-live`), built into `_site/` by `python build.py --strict`
and deployed by `.github/workflows/pages.yml`. See README.md.

- **URLs:** every page address follows `URLS.md` (`/<EXAM>/<page-name>/<label><number>`, domain items and foundations under their family,
  e.g. `/AZ-700/application-delivery-services/azure-front-door/skill3c`). The rules are code in `src/sitekit.py`;
  change both together. Never break a published address: add it to `sitekit.aliases` so it
  gets a redirect page.
- **Live examples, case studies in code, domains in code and exercises** (`src/ccaf-live`: `scenarios/`, `cases/`, `domains/`, `exercises/`):
  read its `AUTHORING.md` before changing a page; `python build_live.py --only scenarios/1` (or `cases/1`, `domains/1`) checks one.
  `cases/` and `domains/` quote the CCAF workbooks, and the build checks each quote against the sheet.
- **New exam:** follow "Adding a new exam" in `URLS.md`.
- **Checks:** `python build.py --strict` must pass (links, anchors, old addresses, no baked-in
  AI key). Preview with `python serve.py`.
- **Never publish** the CCAF exam guide PDF or any page with a baked-in API key.

## What the owner wants on every code page (keep these)

- **Middle pane never blank:** it opens on the project's README. The open file's tab has a × to close it, which leaves a
  short "No file is open" line with a link back to the README.
- **README order:** what the project is → "Set up on your computer" (Python version, download, virtual env,
  `pip install -r requirements.txt` and what each package is for, first run, tests, the `.env` key and a `--live` run,
  Claude Code install) → "Project structure" (an annotated `├──` tree: every folder and file, a few words)
  → how it works → the rest. The README keeps its own structure; the project's explanation goes in the right pane.
- **Left pane, a real tree:** top-level folders open one level on load; guide lines you can see (3:1 or more) with
  elbows; 18px per level; folder names semibold with an item count; open and closed folder icons; the active file's
  folder line in the accent colour; a tooltip saying what each folder is for. On a case-study page the first page lists
  all projects; with one case study chosen, only its files and its text show.
- **One source of truth, no duplicates:** the code page is the one place to learn a scenario or a task, and each story is told
  once. Its right pane reads as one flow, on the same page (no links away): the problem, then **How the developer fixes it**
  as one numbered timeline (each step's Good and Bad practice, its action in bold, why, and `[n]` that lights it in the code), then the course lectures
  (closed until clicked, with their sample files). Questions are only in the practice assessments.
  A domain page (`live-domain<N>`) is the exception: its right pane is the open task's statement word for word from
  the exam guide (title, "Knowledge of:", "Skills in:", from `src/ccaf-live/tasks.json`), then "How this project works",
  each step of the logic tagged with its task (a link to the task's program), every task named at least once.
  **Each task also has its own page at its task address** (`…/agentic-loop-implementation/task1a`): the domain's
  project showing only that task (its folder and the shared ones), its statement, and only its steps of the logic.
  **Every Knowledge / Skills bullet is a link to the code that shows it**, as an exercise's steps are (`guide` in
  `domains/N/pages.json`; the build fails on a bullet with none).
  **A click on a bullet also opens its explanation** under it (`explain` in `guide`: the rule in the exam's terms; "How we do it",
  **only the lines the bullet lights**, each copied from the file (`def`, `if`, `return`, …; a click lights it) with what it
  does in narrative English and which part of the rule it shows; no code from elsewhere, so a bullet whose lit code can't
  prove the exam's line moves to the code that can; then "Proof, when you press Run": lines the program really prints; and a generated "Where: folder › file · lines · step"); the one open before closes, and
  "Expand all" / "Collapse all", on the left above the bullets, open or close them all. The lit code lines are a clear blue with a bar on the left.
- **The CCAF menu is the exam guide's three parts, then the practice exams:** Scenarios, the task statements by domain,
  Exercises, Practice Assessments. Nothing else is listed (workflows, cheat sheets, Mindmap, guides and live examples
  keep their addresses). A scenario opens its live example (`live-exampleN`): one project covering the scenario's
  text, every phrase a link to its code. The case-studies pages (`live-case-studiesN`) are out of the menu and the live examples' top bar, but still built:
  practice-assessment sources and cheat sheets link to their files.
- **Right pane:** the exam's text first, then "How this project works" (the project, the backend, the logic step by
  step, the code structure, with links into the tree). Running text strong enough to read, weight 450: `#f3f5f8` on
  dark, `#20262d` on light; its small headings `#c3cad4` and `#4a5460`. Never faint grey (7:1 or more).
- **The code is real code:** no exam notes (WHAT THE EXAM TESTS, KEY IDEAS, Distractor), no domain line and no page id
  (C2.3, S1.3, Topic 5.2) in any file of a project or the Code Explorer; the builds fail on them.
- **Every key file says what it is for** at the top, in a multi-line comment of short lines (76 characters at most; step and teacher lines follow their own rules below): purpose,
  how it is loaded or called (e.g. `/pr-check src/api security`). JSON can't hold comments, so its folder README says it.
- **A step in the code is three lines** (AUTHORING.md; `domains/3/repo/refine/next_message.py` `one_message()` is the example):
  `#   Good practice:`, an empty line, `#   Bad practice:`, an empty line, right above where the step starts (above the
  `def` and its comment line when the step opens a function), then `# Step N:` alone and an empty line. In Markdown the
  three are `<!-- -->` lines one under the other. A click on the step lights from Good practice to its last line, and the
  right pane shows Good and Bad first. What the right pane says about a step (its action, meaning, fix, how) is in
  `steps.json` beside `pages.json`; `say` / `words` in `pages.json` are checked against it.
- **The comment above a `def`, or above a line with a Python shortcut, breaks the syntax down** (owner's choice, 2026-12-25;
  `domains/1/repo/decomposition/file_review.py` is the example, the other files follow): one line saying what it does,
  then `#   piece  what it is`, a line per piece. **Nested types get names** at the top of the file (`LinkedFacts`, not
  `dict[str, list[dict]]`).
- **One teacher line above every other line of code** in a function that holds a step (and a file-level step's code): one `#`
  line per statement, never two, an empty line before each; a university teacher's voice ("We go through…", "If …, we …"),
  plain English plus the technical name of what does it; only what the line does, true of the code; at most 200 characters.
  Such a function has no docstring: the breakdown above its `def` says what it is for. `common/READING_PYTHON.md` explains the Python shortcuts once.
- **No "Claude" in the code's comments or in Good/Bad practice lines** (the owner: it doesn't sound right): say "the model";
  the product name Claude Code may stay.
- **Plenty of real examples:** a page about a feature (slash commands, hooks, skills) shows several working examples,
  each checked against the current docs, and the code does what the page says.
- **Check it as the owner sees it:** build, then look at the page in a browser, light and dark and at phone width,
  before calling it done.
