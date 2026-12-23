# Writing a live example or exercise

One folder per web page: `scenarios/N/` (6 code pages) or `exercises/N/` (5 code pages, one per step).
`scenarios/1/repo/01_agent_loop.py` and `exercises/1/repo/step1_tools.py`, with their `pages.json`, are the patterns.
Check your work with `python build_live.py --only scenarios/N`; it must print no `error:` line.

## The rules the build checks

- **Flow, code and output are tied by step number.** For every step n of a page's `lanes`, the page's own file (or a
  file in its folder) has exactly one comment `# Step n: why this happens` (`//` or `<!--` in other file types), and
  the run prints at least one line starting `[n]`. Steps are numbered 1..N across the lanes. The highlighted block is the
  comment plus the code under it up to the first blank line, so keep the code that does the step right under it.
- **Flow:** 1-4 lanes of 1-6 steps, step text at most 42 characters, lane labels at most 24. `loop: true` draws an arrow
  from a lane's last step to its first: put one-time steps in another lane.
- **The offline run (no `--live`) works in a browser:** standard library plus `jsonschema` only. No `asyncio.run`, threads,
  subprocess, network, or reading outside the repo. Import `anthropic`, `mcp` and `claude_agent_sdk` only inside the
  `--live` path. Same output every time: no clock, random or set order. At most 90 lines, 140 characters each (the
  terminal is about 55 characters wide and wraps, so shorter is better).
- **Exercises** end with `PASS ...` / `FAIL ...` lines, one per thing the exercise says to test or verify.
- `common/` files are copied into every `repo/` with `--sync`; never edit the copies. No `.env`, no real-looking key.

## What makes a page good

- **One idea per page**, taught by real code a developer could reuse: about 80-200 lines. Pages in a scenario build a
  picture together and don't repeat each other.
- **The same code runs in both modes.** `get_client(SCRIPT)` returns scripted replies or the real client. Handle what real
  Claude can do that the script doesn't: another order of calls, no tool call, `max_tokens`, `refusal`.
- **Be honest about scripted runs.** Scripted replies prove what the *code* does (the hook blocked it, the retry was sent).
  They prove nothing about how well Claude does. Never present a scripted number as a measured result: say "in this
  scripted run", or compute it from the labelled data the page shows.
- **Current APIs.** Check signatures against the installed SDKs. Where the exam guide's wording is out of date, give the
  exam answer and then what to use now (for example the `Task` tool is now called `Agent`).
- **Docstring at the top:** id and title, scenario, WHAT THE EXAM TESTS, EXAM TRAP, RUN. Comments say why, in plain words,
  for a learner who knows some Python. `problem` and `solution` in `pages.json` are 2-3 sentences each about this page's
  concrete case; for an exercise, `problem` is that step's text from the exercise, unchanged.
- **Folder pages** (`02_path_rules/`) hold real config files plus a `run.py`. There, reach the shared files with
  `sys.path.insert(0, str(Path(__file__).resolve().parents[1]))`, and find data files from `Path(__file__)`.
- `topics` are 1-3 ids from `../ccaf-code/toc.json`.
- `live` (optional) keeps the page's "run it on your computer" steps true. Leave it out when `--live` calls Claude with the
  reader's key. Say `false` when the page never calls Claude. Give a sentence when `--live` needs explaining; it follows the
  command, for example "runs Claude Code itself, so install that first; it uses your key."
