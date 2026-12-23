# Writing a live example or exercise

One folder per web page: `scenarios/N/` (6 code pages) or `exercises/N/` (5 code pages, one per step).
**`scenarios/1/` is the pattern**: read its `pages.json` and its whole `repo/` first.
Check your work with `python build_live.py --only scenarios/N`; it must print no `error:` line.

On the web page the left pane is the project's tree, the middle pane is the open file's code, and the right pane is the
exam's own text with the open page's animated flow below it, or the terminal: one is open, the other is a slim bar.

## One complete project, in folders

`repo/` is one working application that a developer could clone, not a set of lesson scripts:

- **Real folders for real parts** (`agent/`, `mcp_server/`, `hooks/`, `tests/` ...). Only `README.md`, `CLAUDE.md`,
  `claude_env.py`, `explain.py` and config files sit at the top. Files import each other with normal imports
  (`from mcp_server.server import call_tool`); there is one agent loop, one tool server and so on, and the later pages
  build on the parts of the earlier ones. No numbers in file names.
- **A README in every folder**, in the style of `../ccaf-code/repo`: a small table (file, page id, what it does), a diagram
  or table where it helps, and one line to remember. Not inside `.claude/`, where Claude Code would load it as a command,
  rule or agent; the project's README explains those files. A small sub-folder may be explained in the README above it.
- **`__init__.py`** (one docstring line) in every folder that holds code you run or import.
- **`demo/`** holds the scripted Claude replies and sample requests, so the application's files stay free of them. Import it
  only inside `main()`.
- **`tests/`** uses the standard library's `unittest`: at least one test per page, for the rule that page teaches ("a refund
  over $500 is blocked"). `python -m unittest` runs them all, offline and without a key.
- A folder can't have the name of a Python module (`code`, `types`, `mcp` ...).

## The exam header

The file a page runs starts with a docstring in the Code Explorer's format, in lines of at most 72 characters (76 for
the title and the RUN lines; wider ones wrap in the code pane). The build checks its lines:

    S1.3 · A hook that stops a refund the rules don't allow        <- the page's id and title from pages.json
    Domain 1 · Agentic Architecture & Orchestration (27%)

    WHAT THE EXAM TESTS
      - the points a question can ask about, as facts (3-5)

    KEY IDEAS
      - why the right answer is right (1-2)
      - Distractor: "a wrong answer as the exam words it". Why it is wrong. (2-4 of these)

    RUN
      python -m hooks.refund_guard          scripted replies, no key needed
      python -m hooks.refund_guard --live   real Claude ...

Domains: 1 Agentic Architecture & Orchestration (27%), 2 Tool Design & MCP Integration (18%), 3 Claude Code Configuration &
Workflows (20%), 4 Prompt Engineering & Structured Output (20%), 5 Context Management & Reliability (15%).
A page's other Python files start with its id and what the file does: `S1.2 · The four tool definitions Claude sees`.

## pages.json

- `files`: the page's key files. The first opens with the page; all carry the page's tag in the tree and may hold its steps.
  Give a file to one page only. `run` is the file to run; leave it out when it is the first of `files`.
- `links` (scenarios): words of the exam's text in `briefs.json` -> a page id or a path. Each must occur exactly once in the
  text, and every page needs at least one. Pick the words whose meaning that code carries out. Never change `briefs.json`.
- `moved`: old address -> new file, for every file or folder an earlier version had at another path. Leave out paths that still exist.
- `problem` and `solution` are 2-3 sentences each about this page's concrete case; for an exercise, `problem` is that step's
  text, unchanged. `trap` is the usual wrong answer. `tasks` are the 1-2 task statements of the exam guide (`tasks.json`) that the
  page practises, the main one first: its domain is the one in the file's exam header. `topics` are 1-3 ids from `../ccaf-code/toc.json`.
- `live` (optional) keeps the page's "run it on your computer" steps true. Leave it out when `--live` calls Claude with the
  reader's key. Say `false` when the page never calls Claude. Give a sentence when `--live` needs explaining; it follows the
  command, for example "runs Claude Code itself, so install that first; it uses your key."

## Flow, code and output

- **Tied by step number.** For every step n of a page's `lanes`, the page's `files` have exactly one comment
  `# Step n: why this happens` (`//` or `<!--` in other file types), and the run prints at least one line starting `[n]`.
  Steps are numbered 1..N across the lanes. The highlighted block is the comment plus the code under it up to the first blank
  line, so keep the code that does the step right under it. Put it on the application's code, not on demo data.
- **The run explains itself.** Above the first `[n]` line of every step the program prints 1-3 comment lines (`# ...`, at
  most 48 characters, which fits a phone) that say what happens there and why. `main()` makes a print function with
  `say = explained({1: "...", 2: "..."})` from `explain.py` and uses it wherever a `[n]` line is printed: `say(f"[2] ...")` or
  `run_agent(..., log=say)`. One text per step, one or two short sentences, at most about 115 characters: `explain.py` wraps it.
  - Shorten the idea of the step's `# Step n:` comment; don't repeat the printed line or name the step again.
  - It must be true in every run, `--live` too: say what the step does and why, never what Claude answered this time or how
    many there were ("Code counts the failures", not "The lookup failed twice").
  - No other line of the output starts with `#`.
- **Flow:** 1-4 lanes of 1-6 steps, step text at most 42 characters, lane labels at most 24. `loop: true` draws an arrow
  from a lane's last step to its first: put one-time steps in another lane.
- **The offline run (no `--live`) works in a browser:** standard library plus `jsonschema` only. No `asyncio.run`, threads,
  subprocess, network, or reading outside the project. Import `anthropic`, `mcp` and `claude_agent_sdk` only inside the
  `--live` path. Same output every time: no clock, random or set order. At most 90 lines, 140 characters each (the
  terminal is about 60 characters wide and wraps, so shorter is better).
- **Exercises** end with `PASS ...` / `FAIL ...` lines, one per thing the exercise says to test or verify.
- `common/` files are copied into every `repo/` with `--sync`; never edit the copies. No `.env`, no real-looking key.
- `requirements.txt` lists exactly the packages this project imports, `.gitignore` what this project must keep out of git (`.env` always).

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
