# Exercise 4: Design and Debug a Multi-Agent Research Pipeline

A coordinator sends research to two subagents (web search and document analysis) and has a third combine what they found. The topic is remote work and productivity. All sources, organisations and numbers are invented.

## Set up on your computer

1. Install **Python 3.10 or newer** from [python.org](https://www.python.org/downloads/) (`anthropic` and `claude-agent-sdk` both need it). Check it in a terminal: `python --version` (Mac/Linux: `python3 --version`; use `python3` wherever this file says `python`).
2. Get the code: **Download code** on the page, unzip it, and open a terminal in the `ccaf-exercise4` folder.
3. Optional, so the packages stay inside this project: `python -m venv .venv`, then `.venv\Scripts\activate` (Windows) or `source .venv/bin/activate` (Mac/Linux).
4. `pip install -r requirements.txt` installs `anthropic` (the Claude API, for `--live`) and `claude-agent-sdk` (the Claude Agent SDK, only for `coordinator.agent_sdk --live`; it brings its own copy of Claude Code). The scripted runs and the tests need neither: they use only Python's standard library.
5. Run the first page, with scripted replies (no key, no cost, the same output every time): `python -m coordinator.delegate`. The other pages: `python -m coordinator.parallel`, `findings.attribution`, `errors.coverage`, `synthesis.conflicts`. Each ends with `PASS` or `FAIL` lines for what the exercise asks you to test. In a scripted run they show that the code around Claude works. They say nothing about how well Claude does. The seconds in `coordinator.parallel` are simulated. `python -m coordinator.agent_sdk` prints what the Agent SDK version of the team is given.
6. Run all five parts together: `python -m coordinator.pipeline`. The question has four parts. Three subagents start in one response, one search hangs, and two studies disagree. The report has a place for each part: well established, contested, one source only, not covered.
7. Run the tests: `python -m unittest` (offline, no key).
8. With real Claude: copy `.env.example` to `.env` (Windows: `copy .env.example .env`, Mac/Linux: `cp .env.example .env`), paste your key after `ANTHROPIC_API_KEY=`, then `python -m coordinator.pipeline --live`: real Claude in every role, and the slow search is still simulated, so nothing really waits. `CLAUDE_MODEL` in `.env` picks the model. Every page's program takes `--live` and calls the Messages API with your key: `coordinator.parallel --live` runs the team twice and measures real seconds, and in `errors.coverage --live` the slow search is simulated too. `coordinator.agent_sdk --live` runs the same team in the Claude Agent SDK, which starts the Claude Code that comes with it and uses your key: you don't need to install Claude Code. Real Claude words its briefs and reports differently each time, so a check can print `FAIL`, or the pipeline `NOT READY`, in a live run. That is the check doing its job: read the lines above it to see what happened. If you use the `ant` CLI, `ant auth login` works instead of the `.env` file for the programs that call the Messages API ([quickstart](https://platform.claude.com/docs/en/cli-sdks-libraries/cli/quickstart)).

## Project structure

New to Python? `READING_PYTHON.md` explains the shortcuts this code uses, such as a for loop in brackets, each with a real line.

```text
ccaf-exercise4/
├── .claude/
│   └── settings.json               Claude Code: its file tools may not read .env
├── coordinator/                    delegates with the Agent tool, reads the reports
│   ├── delegate.py                 the coordinator: one tool (Agent), its prompt, the brief check
│   ├── agent_sdk.py                the same team on the Claude Agent SDK
│   ├── parallel.py                 runs one response's Agent calls at once, measures the gain
│   ├── pipeline.py                 the whole application: the five pages in one run
│   ├── calls.py                    carries out one Agent call; a failure becomes an error result
│   ├── loop.py                     the one agent loop, for the coordinator and every subagent
│   └── README.md
├── demo/                           sample questions, scripted replies, PASS/FAIL lines (8 files)
├── errors/                         a failed subagent says what it tried and what it found
│   ├── coverage.py                 goes on after a failure; checks the report names every gap
│   ├── deadline.py                 stops a subagent past 30 seconds, keeps what it already found
│   ├── context.py                  what the coordinator gets instead of a report, retry or not
│   └── README.md
├── findings/                       a claim never travels without its source
│   ├── attribution.py              every statement must cite real findings; builds the citations
│   ├── schema.py                   what research and synthesis must return, as JSON schemas
│   ├── collect.py                  runs the researchers, checks each excerpt and date in its source
│   └── README.md
├── sources/                        the pretend library the team reads
│   ├── web_pages.json              3 invented studies; two disagree about output on service desks
│   ├── documents.json              2 invented internal files: a staff survey, a mentoring review
│   ├── library.py                  loads both files: search_web() and read_document()
│   ├── tools.py                    the same two as tools for Claude: description, strict schema
│   └── README.md
├── subagents/                      one job each, only its tools, a new conversation every time
│   ├── runner.py                   runs one subagent on one brief, in a conversation of its own
│   ├── web_search.py               web-search: finds published studies with search_web
│   ├── document_analysis.py        document-analyst: reads the internal files with read_document
│   ├── synthesis.py                synthesis: combines the findings, and has no tools
│   ├── team.py                     the names the coordinator uses, and the definition behind each
│   └── README.md
├── synthesis/                      from findings to a report that shows its doubts
│   ├── drafts.py                   asks for a draft, checks it, asks once more with the problems
│   ├── conflicts.py                a status for each statement; both figures when sources disagree
│   ├── report.py                   the report: one section per status, figures side by side
│   └── README.md
├── tests/                          one test file per page and one for the pipeline (6 files)
├── .env.example                    copy to .env and paste your key (only for --live)
├── .gitignore                      keeps .env, .venv/ and __pycache__/ out of git
├── CLAUDE.md                       Claude Code reads it first: how to run, test and extend it
├── claude_env.py                   the switch between scripted replies and real Claude (--live)
├── explain.py                      prints the # lines above each step, so a run explains itself
├── READING_PYTHON.md               how to read the Python here
├── requirements.txt                anthropic and claude-agent-sdk, only for --live
└── README.md                       this file
```

## How it works

```
question -> coordinator/pipeline.py, only tool: Agent (delegate.py)
                 |                         |
                 v  one response, one brief per call (parallel.py)
     subagents/web_search.py     subagents/document_analysis.py
                 |                         |
                 v                         v
     sources/: search_web        sources/: read_document
                 |                         |
                 v                         v
     findings, or an error       findings, or an error
     (findings/, errors/)        (findings/, errors/)
                 |                         |
                 +-----------+-------------+
                             v  every checked finding, written into the brief
                 subagents/synthesis.py, no tools
                             |
                             v
     synthesis/: check the draft -> report with sources, conflicts and gaps
```

`python -m coordinator.pipeline` runs this whole picture. Each of the other programs runs one part of it, so you can see that part alone.

**Remember:** a subagent knows only its brief, a finding travels with its source, and a failure is reported, not hidden.

## Open it in Claude Code

| File | What Claude Code does with it |
| --- | --- |
| `CLAUDE.md` | Reads it at the start of every session: how to run, test and extend this project |
| `.claude/settings.json` | Blocks Claude's file tools from reading `.env`. Claude Code enforces a permission rule; `CLAUDE.md` can only ask |

Start `claude` in this folder: it reads both files.
