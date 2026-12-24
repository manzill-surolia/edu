# Case study 5: Research Latency & Coverage Gaps

A coordinator researches "AI regulation in healthcare" with four search subagents and a synthesis subagent. It started one search per turn, so the times of all four added up, and it published the report although synthesis had noted that there are no EU sources. This project fixes both: independent searches start in one reply, and `publish_report` doesn't run while a gap has had no search of its own.

## Set up on your computer

1. Install **Python 3.10 or newer** from [python.org](https://www.python.org/downloads/). Check it in a terminal: `python --version` (Mac/Linux: `python3 --version`; use `python3` and `pip3` wherever this file says `python` and `pip`).
2. Get the code: **Download code** on the page, unzip it, and open a terminal in the `ccaf-live-case-studies3/5-parallel-searches` folder. Each case study is a project of its own.
3. Optional, so the packages stay inside this project: `python -m venv .venv`, then `.venv\Scripts\activate` (Windows; if PowerShell says that running scripts is disabled, type `cmd` first) or `source .venv/bin/activate` (Mac/Linux).
4. `pip install -r requirements.txt` installs `anthropic` (the Claude API). The scripted run doesn't need it.
5. Run it with scripted replies (no key, no cost, the same output every time): `python -m coordinator.research`.
6. Run the tests: `python -m unittest` (offline, no key).
7. With real Claude: copy `.env.example` to `.env` (Windows: `copy .env.example .env`, Mac/Linux: `cp .env.example .env`), paste your key after `ANTHROPIC_API_KEY=`, then `python -m coordinator.research --live`. It runs only the part after the fix, on the same invented sources: about 15 to 30 calls. The searches then really run side by side, and the times are measured. `CLAUDE_MODEL` in `.env` picks the model.
8. Optional, to use the team in Claude Code: install it with `curl -fsSL https://claude.ai/install.sh | bash` (Mac/Linux) or `irm https://claude.ai/install.ps1 | iex` (Windows PowerShell) ([setup](https://code.claude.com/docs/en/setup)), then see "Open it in Claude Code" below.

## Project structure

New to Python? `READING_PYTHON.md` explains the shortcuts this code uses, such as a for loop in brackets, each with a real line.

```text
5-parallel-searches/
├── .claude/
│   ├── agents/                the team, one file each; the program reads the same files
│   │   ├── research-coordinator.md        starts all searches at once, closes the gaps
│   │   ├── web-search.md                  finds sources for one area or one region
│   │   └── synthesis.md                   writes the report, names the gaps; has no tools
│   └── settings.json          Claude Code: tests, the scripted run and web search don't ask
├── backend/
│   ├── library.py             the pretend web: 13 invented sources with region and seconds
│   ├── website.py             the pretend website: what is published, readers can see
│   └── README.md
├── coordinator/
│   ├── research.py            the program: the coordinator's loop, from the request to the report
│   ├── spawning.py            the two tools, and which calls of a reply may start
│   ├── coverage.py            what is still open, and why a report can't go out yet
│   ├── clock.py               how long a reply takes when its subagents start together
│   ├── before.py              the team before the fix, kept to compare
│   └── README.md
├── demo/
│   ├── scripted_claude.py     the request, and a stand-in for Claude
│   └── README.md
├── subagents/
│   ├── search.py              web-search: findings with their sources
│   ├── synthesis.py           synthesis: the report, and its gaps in a field of their own
│   ├── runner.py              the loop that runs one subagent
│   └── README.md
├── tests/
│   ├── test_parallel_searches.py  23 tests of the two rules: python -m unittest
│   └── README.md
├── .env.example               copy to .env and paste your key (only for --live)
├── .gitignore                 keeps .env out of git
├── CLAUDE.md                  Claude Code reads it first: the two rules for whoever edits
├── claude_env.py              scripted replies or real Claude (--live): reads .env, sets the model
├── explain.py                 prints the # lines above each step, so a run explains itself
├── READING_PYTHON.md          how to read the Python here
├── requirements.txt           the package for --live
└── README.md                  this file
```

## How it works

```
before:  devices > patient data > liability > daily use > synthesis > published at 9:00
                                                          "no EU sources", and nobody acts

after:   devices ------+
         patient data -+                    +-- a gap? --> a search for it --+
         liability ----+--> synthesis ------+                                |
         daily use ----+       ^            +-- no gap --> publish           |
         (one reply)           +---------------------------------------------+
```

| In this scripted run | Before | After |
| --- | --- | --- |
| The four searches | 8:00, the sum | 2:30, the slowest one |
| The search for the EU, and a second draft | nobody asked for them | 2:30 |
| Published at | 9:00 | 6:00 |
| EU sources in the report | 0 | 3 |

The case study lists no steps, so this table follows its two fixes: first "start together", then "close the gaps".

| The case study's fix, step by step | Where it is in this project | Steps in the run |
| --- | --- | --- |
| The searches don't depend on each other: start all four in one response | `.claude/agents/research-coordinator.md` and the tool text in `coordinator/spawning.py` ask for it; `held_back()` there checks it | 1, 3 |
| Four searches then take the time of one, the slowest | `together()` in `coordinator/clock.py` | 4 |
| What synthesis notes about a gap becomes work for the coordinator | `coverage_gaps` in `subagents/synthesis.py`; `take_report()` in `coordinator/coverage.py` turns it into work | 2, 5 |
| Check for gaps before the report goes out | `not_yet()` in `coordinator/coverage.py`, called by `publish()` in `coordinator/research.py` | 6, 8 |
| Send a targeted search for the gap, then run synthesis again | `start()` and `report_start()` in `coordinator/research.py` | 7 |
| Agent definitions and output format (its summary table) | `.claude/agents/`, `FINDINGS` in `subagents/search.py`, `report_format()` in `subagents/synthesis.py` | – |

**Remember:** start together what doesn't need each other, and read the report for gaps while you can still close them.

## Side by side, in three places

| Where | Who runs the subagents at the same time |
| --- | --- |
| The Claude API, as in this project | Your code. A reply can hold several `tool_use` blocks, and the API doesn't say in which order you run them ([parallel tool use](https://platform.claude.com/docs/en/agents-and-tools/tool-use/parallel-tool-use)). `RealClock` uses a thread for each |
| The Claude Agent SDK and Claude Code | They do it for you. Independent subagents finish in the time of the slowest one ([subagents in the SDK](https://code.claude.com/docs/en/agent-sdk/subagents)). Today a subagent starts in the background unless Claude decides to wait for it |
| This page in the browser | Nobody: Python has no threads there. The subagents run one by one, and `PretendClock` counts as if they had started together |

## What code can check, and what it can't

| Checked by code | Not checked |
| --- | --- |
| Every area has its search, and all of them start in one reply | Whether the prompt for a search is a good one |
| Every area and every region has a source in the report. If not, somebody searched for it | Whether three sources are enough |
| Every statement has a source that a subagent found | Whether the statement says what the source says |
| The report is newer than the last finding | A gap that is neither an area nor a region of the request, such as "nothing on children" |

An area or a region gets at most two searches. After that the report may go out, and its `coverage` says "searched, nothing found". That is honest. "Nobody looked for one" is not good enough.

## Where this project differs from the case study

- The seconds are invented, and chosen so that the old way takes the case study's 9 minutes. The time that the coordinator itself needs for a reply is left out. So 6:00 is no promise for a real system.
- In the case study one good instruction to the coordinator would do. Here code checks both rules as well: the scripted coordinator tries each old habit once more, and code answers.
- A current Claude model often sends independent calls together by itself ([docs](https://platform.claude.com/docs/en/agents-and-tools/tool-use/parallel-tool-use#maximizing-parallel-tool-use)). The old instructions ask for one area after the other, so that the run has the problem from the logs.
- The `Agent` tool starts the subagents; `Task` still works as an alias in Claude Code. The field `covers` is ours: the built-in tool doesn't have it.
- Case study 1 checks the plan before a search starts. This one checks the result afterwards: that the EU is missing shows only when the sources are in. A real system can do both.
- The scenario's document analysis and report subagents are left out, so this project shows two rules and not more.

## Open it in Claude Code

- `claude --agent research-coordinator` starts a session as the coordinator. Ask a question and name the regions that count. The subagents search the real web with `WebSearch` and `WebFetch`. A new site is checked first: in auto mode a classifier does it, in Manual mode Claude Code asks you ([WebFetch](https://code.claude.com/docs/en/tools-reference#webfetch-tool-behavior)). There is no `publish_report` and no code that checks the two rules there: the agent file asks for both, so look for gaps yourself before you use the report.
- `claude` alone starts a normal session, to work on the code. `CLAUDE.md` loads at the start with the two rules.
- `.claude/settings.json` lets Claude Code run the tests, the scripted program and web searches without asking, and denies reading `.env`. Its `ask` rule makes a `--live` run ask you every time, because it costs money.
