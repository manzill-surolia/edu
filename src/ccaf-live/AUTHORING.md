# Writing a live example or exercise

One folder per web page: `scenarios/N/` (6 programs) or `exercises/N/` (5 programs, one per step); `cases/N/` and
`domains/N/` have a section each further down, and everything before it applies to them too. A "page" below is one
program with its key files, an entry in `pages.json`; its id (S1.3) is in `pages.json` only: never on the web page and
never in the project's files, which read like a real project's code (the build checks this).
**`scenarios/1/` is the pattern**: read its `pages.json` and its whole `repo/` first.
Check your work with `python build_live.py --only scenarios/N`; it must print no `error:` line.

On the web page the left pane is the project's tree (the top-level folders start open, one level deep), the middle pane
shows the project's README until a file is opened, and the right pane is the exam's own text, word for word, one numbered
point per sentence, then "How this project works" (`about` in `pages.json`, below); or the terminal: one is open, the
other is a slim bar. Nothing else goes in the right pane: no notes, traps or task statements.

## One complete project, in folders

`repo/` is one working application that a developer could clone, not a set of lesson scripts:

- **Real folders for real parts** (`agent/`, `mcp_server/`, `hooks/`, `tests/` ...). Only `README.md`, `CLAUDE.md`,
  `claude_env.py`, `explain.py` and config files sit at the top. Files import each other with normal imports
  (`from mcp_server.server import call_tool`); there is one agent loop, one tool server and so on, and the later pages
  build on the parts of the earlier ones. No numbers in file names.
- **The project's README.md** is the page's front page (it opens first), in this order:
  1. `# Scenario N: Title` (or `# Exercise N: ...`) and one paragraph: what the project is.
  2. `## Set up on your computer`: numbered steps a beginner can follow on Windows, Mac or Linux. Python 3.10 or newer;
     get the code (the page's Download code button, then unzip); a virtual environment (optional); `pip install -r
     requirements.txt` and what it installs; the first program offline; `python -m unittest`; then real Claude: `.env`
     from `.env.example`, the key, a `--live` command. Add Claude Code or anything else the project needs, with the command.
  3. `## Project structure`: an annotated tree in a ```` ```text ```` block, starting at the download's folder
     (`ccaf-live-example1/`): every folder, and every file except `__init__.py`, each with what it does in a few words. A folder of many alike files (`demo/`, `tests/`, `documents/`) may be one line with
     a count. Lines of at most 100 characters.
  4. Then the rest, as the project needs: `## How it works` (the diagram and the line to remember), `## Open it in Claude
     Code` (what each Claude Code file does). The build checks the first two headings and that the tree names every
     top-level folder and every file a page lists.
- **A README in every folder**, in the style of `../ccaf-code/repo`: a small table (file, what it does), a diagram
  or table where it helps, and one line to remember. Not inside `.claude/`, where Claude Code would load it as a command,
  rule or agent; the project's README explains those files. A small sub-folder may be explained in the README above it.
- **`__init__.py`** (one docstring line) in every folder that holds code you run or import.
- **`demo/`** holds the scripted Claude replies and sample requests, so the application's files stay free of them. Import it
  only inside `main()`.
- **`tests/`** uses the standard library's `unittest`: at least one test per page, for the rule that page teaches ("a refund
  over $500 is blocked"). `python -m unittest` runs them all, offline and without a key.
- A folder can't have the name of a Python module (`code`, `types`, `mcp` ...).

## The file header: what the file does, nothing about the exam

The code is a real project's code. **No exam notes in any file**: no WHAT THE EXAM TESTS, no KEY IDEAS, no Distractor
lines, no domain line, no page id (C2.3, S1.3, D3.4, E1.2). The exam's own text is in the right pane, and the exam's
notes are in the cheat sheets and practice assessments: one place each. The build fails on any of them in `repo/`.

Every Python file of a page starts with a docstring in lines of at most 76 characters (wider ones wrap in the code pane):

    """
    One conversation with Claude in a permission mode, as Claude Code runs it.

    Both modes run the same loop, tools and prompt.
      - The mode is a value in our code, not in the prompt.
      - It decides whether a Write goes through.

    Run:
      python -m session.migrate          scripted replies, no key needed
      python -m session.migrate --live   real Claude plans, then does phase 1
    """

The first line says what the file does. Then 1-5 short lines: how it fits, in one idea per line. The program a page
runs ends with `Run:` and its `python -m` commands.

**Every other key file says what it is for, too.** A page's files that are not Python (a command, skill, rule, `CLAUDE.md`,
prompt, template, workflow) start with a comment of 3 lines or more, in short lines (at most 76 characters): what the file
is for, who loads it and when or how to call it (`/pr-check src/api security`), and what its parts do, one per line. The
comment shouldn't reach Claude, so in Markdown it is `#` lines inside the YAML frontmatter (commands, skills, rules) or an
`<!-- ... -->` block at the top: Claude Code strips those from `CLAUDE.md` files (the memory docs say so; they don't say it
for `CLAUDE.local.md`, imported files or rules, so a model of what loads must not claim it there), and our own code strips
it from a prompt file before sending. Never a `#` heading. YAML and shell files use `#` lines, TypeScript `//`. JSON can't
hold a comment: its folder README and the page's program explain it. The build checks the comment's place and length.

## pages.json

- `files`: the page's key files. The first opens when a phrase or step links to the page; all start its program with Run and may hold its steps.
  Give a file to one page only. `run` is the file to run; leave it out when it is the first of `files`.
- `links` (scenarios): words of the exam's text in `briefs.json` -> a page id or a path. Each must occur exactly once in the
  text, and every page needs at least one. Pick the words whose meaning that code carries out. Never change `briefs.json`.
- `moved`: old address -> new file, for every file or folder an earlier version had at another path. Leave out paths that still exist.
- `say` ties every step to the guide: `{"words of the right pane": step}` (or `[steps]`). Each phrase (two or more
  words, or a name from the code such as `process_refund`) is word for word in the text the right pane shows for the
  page (the scenario's text, the exercise's step, the case study's sheet but not its questions or options, or the
  page's task statements in `tasks.json`) and in that step's text in `steps.json`; every step's `action` holds one of its
  phrases. On a domain page a bullet's `words` (below) tie its step, and `say` ties the steps no bullet leads to.
- `links` (scenarios): a phrase that leads to a page id must be said in a step's text (`steps.json`) of that page (the link lights
  that step); one that leads to a file must be in that file or its folder's README, and names the place that shows
  it, `"backend/store.py#Store"` (a function, class, heading or key, as a bullet's `at`), whose lines the link lights.
- `tasks` are the 1-2 task statements of the exam guide (`tasks.json`) that the
  page practises, the main one first.
- `about`: "How this project works", shown under the exam's text, in plain words for someone who has not opened a file yet.
  `project`: what the made-up business is, who uses this program and what it solves (one paragraph). `backend`: what the
  pretend systems and data are and where they are (`backend/store.py`: 3 customers, 4 orders ...). `flow`: one real request
  from start to end, 3-8 steps, each naming the file that does it. `structure`: every top-level folder, written `name/`,
  and what it holds. A path in backticks becomes a link, so it must exist; other code in backticks shows as code. The
  folder texts also show when the pointer rests on a folder in the tree. The README keeps its own structure: don't copy
  this into it.
- `live` (optional) keeps the page's "run it on your computer" steps true. Leave it out when `--live` calls Claude with the
  reader's key. Say `false` when the page never calls Claude. Give a sentence when `--live` needs explaining; it follows the
  command, for example "runs Claude Code itself, so install that first; it uses your key."

## Code and output

- **Tied by step number.** The page's `files` have the comments `# Step 1:`, `# Step 2:` and so on, each number
  once and nothing after the colon (`<!-- Step 2: -->` in Markdown), and the run prints at least one line starting `[n]`
  for each. Put a step on the application's code, not on demo data.
- **A step in the code is three lines** (the owner's layout; `domains/3/repo/refine/next_message.py` `one_message()` is
  the example): `Good practice:`, an empty line, `Bad practice:`, an empty line, right above where the step starts,
  then `# Step N:` alone with an empty line after it. When the step opens a function, the two practice lines go above
  the function's comment line and its `def`; otherwise right above `# Step N:`:

      #   Good practice: send related bugs in one detailed message so the first fix fits them all, and independent bugs one at a time so each change is clear.

      #   Bad practice: sending related bugs one per message, or every bug at once: the first fix may break the next, or you can't tell which change moved which result.

      # We define one_message(): it builds one repair request, as text (-> str), for a group of bugs in the same file.
      def one_message(path: str, bugs: list[str], shared: list[str], reports: dict[str, dict]) -> str:
          # Step 6:

          # For each bug in bugs, an f-string writes one line: what the customer saw ('seen') and the rule it breaks ('rule'); "\n".join puts the lines one under another.
          text = "\n".join(f"- {bug}: {reports[bug]['seen']} The rule: {reports[bug]['rule']}" for bug in bugs)

  - `Good practice:` one instruction a learner can reuse on their own project, starting with a verb; `Bad practice:` the
    wrong way and what goes wrong (naming the `old_*` file or "before" run that shows it, if there is one). Plain English,
    no project ids, at most 220 characters each, true of the code and of the current docs. Not the word "Claude" (say
    "the model"; the product name Claude Code may stay). The right pane shows both first, in the step.
  - In Markdown, which programs read as data, the three are comment lines one under the other, with no empty lines:
    `<!-- Good practice: ... -->`, `<!-- Bad practice: ... -->`, `<!-- Step 2: -->`.
  - **A click on the step lights** from Good practice to the step's last line: up to the next step, or to the end of
    its block (a step at the top of a file: up to the next `def` or `class`). In Markdown and YAML: up to the first
    empty line under the step.
  - **What the right pane says about the step** is in `steps.json` beside `pages.json`, by page id and step number:
    `action` (the guide's words, word for word, said as what to do, at most 120 characters), `means` (what they mean,
    in plain English a beginner follows, with a small example), `fix` (what the fix is, ending with the function that runs
    it and its parameters) and `how` (how the code does it, a line for each part, naming real code). `say` and a
    bullet's `words` in `pages.json` are checked against that text.
- **A breakdown above every `def` and every hard line** in a function that holds a step (the owner's choice, 2026-12-25;
  `domains/1/repo/decomposition/file_review.py` is the example, and files still in the older style move to it):

      # across(): one call that compares the documents with each other.
      #   def across(...)      makes a function with this name
      #   self                 the FileReview object it works on
      #   linked: LinkedFacts  input: each subject -> the facts about it
      #   -> None              returns nothing: it adds to self.points
      def across(self, linked: LinkedFacts) -> None:

  - The first line says what the line does; then one line per piece of its syntax, `#   piece  what it is`, the pieces as
    they stand in the code (`...` for what is left out), the second column aligned, at most 76 characters with the indent.
  - A hard line has a Python shortcut: a short for loop, `if … else` in one line, `:=`, `*` or `**`, `a | b`, `or` for a
    value, two names filled at once, or a call inside a call. Break down what is on the line, not Python in general.
  - Say what a piece does here, in plain words with a real value (`"dates, ovens"`), true of the code.
- **Nested types get names.** A type with a type inside a type (`dict[str, list[dict]]`) is built up at the top of the
  file, under the imports or constants, from the inside out, each with one comment line: `Fact = dict`,
  `Facts = list[Fact]`, `LinkedFacts = dict[str, Facts]`. Names from the project, not `Record`; `list[str]` stays as it
  is. Never "Step 1:" in those comments: that marks the program's steps.
- **One teacher line above every other line of code** in a function that holds a step, and in a file-level step's code:
  - One `#` line per statement, never two (a statement over several lines gets one; an `if` or `for` whose body is one
    simple statement shares its line). An empty line before each comment, so each comment and its code read as one
    block (not needed right under a line that ends with `:`).
  - The voice of a university teacher: "We go through…", "If …, we …", "We return…". Plain English, plus the technical
    name of what does the work (the function, variable, parameter, method, f-string, `if … else`, `->`). A Python
    shortcut gets a few words in brackets: "(the brackets are a short for loop)", "(`!r` prints a value the way Python
    writes it)". `common/READING_PYTHON.md` explains each shortcut once.
  - Only what the line does, true of the code: read it, and what it calls, first. At most 200 characters, no "Claude"
    (say "the model"), no exam ids or notes. No comment at the end of a code line, except a pragma (`# noqa`).
  - Such a function has no docstring: the breakdown above its `def` says what it is for. The docstring at the top of each file stays, and so does one that a program reads as data (`__doc__`).
  - Files that are wrong on purpose (`old_*.py`) keep their comments, except that their steps follow the layout above.
- **The run explains itself.** Above the first `[n]` line of every step the program prints 1-3 comment lines (`# ...`, at
  most 48 characters, which fits a phone) that say what happens there and why. `main()` makes a print function with
  `say = explained({1: "...", 2: "..."})` from `explain.py` and uses it wherever a `[n]` line is printed: `say(f"[2] ...")` or
  `run_agent(..., log=say)`. One text per step, one or two short sentences, at most about 115 characters: `explain.py` wraps it.
  - Shorten the idea of the step's `means` in `steps.json` (its plain-English paragraph); don't repeat the printed line or
    name the step again.
  - It must be true in every run, `--live` too: say what the step does and why, never what Claude answered this time or how
    many there were ("Code counts the failures", not "The lookup failed twice").
  - No other line of the output starts with `#`.
- **The offline run (no `--live`) works in a browser:** standard library plus `jsonschema` only. No `asyncio.run`, threads,
  subprocess, network, or reading outside the project. Import `anthropic`, `mcp` and `claude_agent_sdk` only inside the
  `--live` path. Same output every time: no clock, random or set order. At most 90 lines, 140 characters each (the
  terminal is about 60 characters wide and wraps, so shorter is better).
- **Exercises** end with `PASS ...` / `FAIL ...` lines, one per thing the exercise says to test or verify.
- `common/` files are copied into every `repo/` with `--sync`; never edit the copies. No `.env`, no real-looking key.
- `requirements.txt` lists exactly the packages this project imports, `.gitignore` what this project must keep out of git (`.env` always).

## Case studies in code (`cases/N/`)

One web page per scenario, `/CCAF/<scenario>/live-case-studies<N>`: every case study of the scenario
(the "Case Study k" sections of its sheet in `../ccaf/CCAF Cases.xlsx`) as a project of its own, all in one tree.
**`cases/1/` is the pattern**: read its `pages.json`, `repo/README.md` and the whole of `repo/1-tool-ordering/`.
Check with `python build_live.py --only cases/N`.

- **`repo/<k>-<few-words>/`** is one complete project for case study k (`1-tool-ordering`): everything above applies
  to it on its own. Its own README (title `# Case study k: <the case study's title>`, then the same order), folder
  READMEs, `tests/`, `requirements.txt`, `.gitignore`, the `common/` files. Nothing is shared between projects: a
  reader opens one folder and runs it. Run its programs and tests from inside that folder.
- **One program per project**, id `C<N>.<k>` (C1.2), which shows the case study's problem and then the fix. Where it
  can, the run shows the problem first (the broken flow, in the scripted replies) and then the same request with the
  fix in place. Its steps are the case study's implementation steps, in the order they happen in a run; the project's
  README has a table "The case study's step | Where it is in this project | Steps in the run". The page shows that table
  as **How the developer fixes it**, one timeline: each row in bold, and under it the program's steps it lists (`3, 4`,
  or `–` when no step of the run does it). Every row names at least one file or folder of the project in backticks, and
  every step of the program is listed in a row (the build checks both).
- **`repo/README.md`** is the page's front page: `# Case studies N: <scenario title>`, one paragraph, `## Set up on
  your computer` (once, for all projects), `## Project structure` (a tree from `ccaf-live-case-studiesN/`: every
  project folder, its top-level folders and every file its page lists), then `## The case studies` (a table: case
  study, the problem, the fix, the command). Nothing else sits beside the project folders.
- **`pages.json`**: `title` (the scenario's, from `briefs.json`), `intro`, `moved`, and `projects`, one per case study
  in the sheet's order: `folder`, `case` (its number), `title` (the case study's, as the sheet has it), `problem`,
  `about` and `page` (`id`, `title`, `tasks`, `files`, and `run` when it isn't the first file).
  - `problem` is the case study's problem statement **word for word from the sheet** (it is the owner's own text):
    a list of paragraphs, `{"list": [lines]}` or `{"code": [lines]}`. Stop before the question. The build checks every
    line against the sheet (`workbook.py`); print a sheet with
    `python -c "import workbook; [print(l) for l in workbook.case_studies(N)[k-1]['lines'][:20]]"`.
  - `about` is that project's own "How this project works" without `flow`: the developer steps are the one telling of
    the run. Its paths are inside the project.
  - No `links`: the right pane shows the scenario's text, then a section per case study: the problem, the developer steps, how it works.
  - The page opens on all projects. Once a case study is chosen (its title, its folder, or the buttons above the tree),
    the tree and the right pane show that project alone.
- The page shows no questions. Don't copy the sheet's MCQ options or explanations into code, README or `pages.json`.

## A domain in code (`domains/N/`)

One web page per domain, `/CCAF/<domain>/live-domain<N>`: **one project**, one program per task statement of the
domain, in the exam guide's order (`tasks.json`). Check with `python build_live.py --only domains/N`.

- Ids are `D<N>.<i>` for Task N.i (D1.5 is Task 1.5); the page's first `tasks` entry is that task.
- **One top-level folder per task**, named for the part it is (`loop/`, `coordinator/`, `hooks/`), holding that
  task's program and its own files; the tree shows "Task 1.5" beside it. Shared parts get their own folders
  (`backend/`, `demo/`, `tests/`), and a later program imports the earlier ones instead of copying them.
- Each program is built from that task's sheet in `../ccaf/CCAF Tasks.xlsx`: the case studies and
  code there, made to run. `covers` on its page lists 2 or more of that sheet's headings with the step that shows
  each: `[{"name": "Loop Termination Logic", "step": 2}]`. The name must be on the sheet, word for word (part of a
  heading is enough) and may not be one of its questions (nothing that ends in "?"); print the headings with
  `python -c "import workbook; [print(h) for h in workbook.task_headings('1.1')]"`.
- `pages.json` is as for a scenario (`title` is the domain's name, `intro`, `about`, `pages`, `moved`), without
  `links`. The README's title is `# Domain N: <name>`.
- The right pane shows the domain and its weight, the open task's statement word for word (`tasks.json`: `title`,
  `knowledge`, `skills`, the exam guide v1.2's bullets; with no task open, the list of task titles), then
  "How this project works". Each step of `about.flow` gets
  a "Task N.i" tag for every task folder its paths name, a link to that task's program, so `flow` must name every task's
  folder at least once (the build checks it). The task's problem, fix and lectures are in the library, not here.
- **Every bullet links to its code.** Each page has `guide`: for every Knowledge (`k1`, `k2`, …) and Skills (`s1`, …)
  bullet of its task, in `tasks.json` order, where it shows: a step of this program, `{"step": 2, "words": ["access
  failures", "valid empty results"], "explain": {…}}`, or a place in a file of the project, `{"file": "loop/old_loops.py",
  "at": "loop_by_text", "words": […], "explain": {…}}` (an anti-pattern's "before" file, a README). `at` names the function,
  class or `NAME =` (Python), heading (Markdown) or key (YAML, JSON) that shows the bullet: the link lights those lines,
  the comment above them included, and the build fails a file link without one (a folder needs none). That comment
  says in plain English what the code is for and who calls it (`# Called as self.saved.fork(name, new_name) in
  sessions/long_claim.py.`), with the Claude Code or Agent SDK equivalent where there is one. `words` are the bullet's
  own words, word for word, that the step's text in `steps.json` (or the file's header or folder README) says too.
  The bullet becomes a link that opens it (a step lights up), with "Step 2 · agent_loop.py" after it.
  The build fails on a bullet with none, a step the program doesn't have, or a file that isn't there.
- **Every bullet explains itself with the code it lights, and nothing else** (the owner's choice, 2026-12-25: "explain
  in the right pane, in narrative English, what each of the functions is doing", "the point should get proven").
  `explain` is `{"rule", "lines", "proof"}` (task 1.6 in `domains/1/pages.json` is the example; pages with only `rule`
  and `how` move to it):
  - `rule`: what the exam's bullet means, in the exam's own terms (at most 260 characters).
  - `lines`: `[{"code", "does"}]`, the lit lines in the code's order. `code` is the start of a lit line; the build copies
    the line itself to the page, so the right pane can't show code that differs from the middle pane. No code from
    another place: **if the lit code can't prove the exam's line, move the bullet** (`step`, or `file` and `at`) to the
    code that can, as `handle()` and `FileReview.run()` were for task 1.6.
  - A row for every `def`, `if`, loop and `return` (an `if` is told with the `return` under it), and for each line that makes
    a value the next ones use. Lines that only log or count need none.
  - A statement of many lines (a `TOOLS = [...]` list, a dict of subagents, a long call) is told part by part: a row
    may start on a line inside it (an entry, a named argument), and shows that part whole. The statement's own row then
    shows its first line only.
  - A bullet that lights a Markdown or YAML file (a `CLAUDE.md`, a rule, a skill, a workflow) quotes its lines the same
    way, headings included; `does` says what that line makes Claude Code or the model do.
  - `does`, 1-3 short sentences: what the line does with a real job (Q-1, CL-306), and which part of the rule it shows.
    A function, class or name that is not lit is explained in the sentence that names it.
  - `proof`: `{"say", "run"}`. `run` holds 1-5 lines that the program prints, word for word and in their order; `say`
    says what they show. Where a line is the model's choice, say that the replies are written in advance in this run.
    When the task's own program never runs the lit code (task 1.3's `fork()`), `"program": "sessions/long_claim.py"`
    names the project's program that does; the page then says "Proof, when you run sessions/long_claim.py:".
  - "The model" for the model. The build fails when a row is not a lit line or out of order, when a lit `def`, `if`, loop
    or `return` has no row, when the program doesn't print a `run` line, or when the bullet's `words` aren't said.

  A click on the bullet opens it under the bullet (the one open before closes), with a generated "Where:"
  line (folder › file · lines · step); "Expand all" / "Collapse all" open or close them all. A backticked path must be
  a file or folder of the project (it becomes a link); the build fails on a bullet without `explain` or with a `why`.
- **One page per task** is written beside the domain's, at the task's own address from the CCAF library's
  `site/data/index.json` (`…/agentic-loop-implementation/task1a`; `--only domains/N` before a full build skips them).
  It is the same project with `focus` on that task: the tree shows only its folder, the shared folders, the folders
  its bullets link to and its own lectures; the page opens on its folder's README; the right pane is its statement
  and "How this task works" (only its steps of the logic, no tags). It has no link to the whole domain project and no
  "From the exam guide · program …" line above the statement (the owner's choices); the domain page keeps its address.
- **`course/` is added by the build**, in the page and in the download: the samples of those lectures, from
  `../ccaf/course/samples/`, with a README. Don't create it in `repo/`; just keep its line in the README's tree.

## What makes a page good

- **One idea per page**, taught by real code a developer could reuse. Pages build a picture together and don't repeat.
- **The same code runs in both modes.** `get_client(SCRIPT)` returns scripted replies or the real client. Handle what real
  Claude can do that the script doesn't: another order of calls, no tool call, `max_tokens`, `refusal`.
- **Be honest about scripted runs.** Scripted replies prove what the *code* does (the hook blocked it, the retry was sent).
  They prove nothing about how well Claude does. Never present a scripted number as a measured result: say "in this
  scripted run", or compute it from the labelled data the page shows.
- **Current APIs.** Check signatures against the installed SDKs. Where the exam guide's wording is out of date, give the
  exam answer and then what to use now (for example the `Task` tool is now called `Agent`).
- **Comments say why**, in plain words, for a learner who knows some Python.
