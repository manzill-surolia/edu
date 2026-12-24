# Scenario 3: Multi-Agent Research System

A coordinator sends research tasks to four subagents (web search, document analysis, synthesis, report writing) and produces a report in which every claim has a source. The question it works on: how do cities cut heat in summer?

## Set up on your computer

1. Install **Python 3.10 or newer** from [python.org](https://www.python.org/downloads/). Check it in a terminal: `python --version` (Mac/Linux: `python3 --version`; use `python3` wherever this file says `python`).
2. Get the code: **Download code** on the page, unzip it, and open a terminal in the `ccaf-live-example3` folder.
3. Optional, so the packages stay inside this project: `python -m venv .venv`, then `.venv\Scripts\activate` (Windows) or `source .venv/bin/activate` (Mac/Linux).
4. `pip install -r requirements.txt` installs `anthropic` (the Claude API), `claude-agent-sdk` (the Agent SDK version of the team) and `mcp` (the MCP server for Claude Code). The scripted runs and the tests need none of them.
5. Run the first page, with scripted replies (no key, no cost, the same output every time): `python -m coordinator.loop`. The other pages: `python -m coordinator.decompose`, `tools.scoped`, `provenance.claims`, `tools.errors`, `coordinator.pipeline`. `python -m coordinator.sdk_team` prints the team the Agent SDK version starts.
6. Run the tests: `python -m unittest` (offline, no key).
7. With real Claude: copy `.env.example` to `.env` (Windows: `copy .env.example .env`, Mac/Linux: `cp .env.example .env`), paste your key after `ANTHROPIC_API_KEY=`, then `python -m coordinator.pipeline --live`. It starts several subagents, so it uses more tokens than a single question. It keeps its work in `research-run/`: stop it with Ctrl+C, run it again, and it goes on; delete that folder to start over. The other pages take `--live` too and call the Messages API (`tools.errors --live` still simulates its outage). `coordinator.sdk_team --live` runs the same team in the Claude Agent SDK, which brings its own Claude Code, and stops after 20 turns or $3. If you use the `ant` CLI, `ant auth login` works instead of the `.env` file for the Messages API pages ([quickstart](https://platform.claude.com/docs/en/cli-sdks-libraries/cli/quickstart)).
8. To work on the project in Claude Code: install [Claude Code](https://code.claude.com/docs/en/setup), then run `claude` in this folder (see "Open it in Claude Code" below).

## Project structure

New to Python? `READING_PYTHON.md` explains the shortcuts this code uses, such as a for loop in brackets, each with a real line.

```text
ccaf-live-example3/
├── .claude/                      Claude Code's own files
│   ├── agents/                   the four subagents for Claude Code, the same as subagents/
│   │   ├── web-search.md         web-search: one subtopic, with search_web only
│   │   ├── document-analysis.md  document-analysis: the city PDFs, with read_document only
│   │   ├── synthesis.md          synthesis: combines findings, checks numbers with verify_fact
│   │   └── report-writer.md      report-writer: writes the report, no tools
│   └── settings.json             the three tools run without asking; .env is never read
├── coordinator/                  plans and delegates; the only part that sees the whole run
│   ├── loop.py                   Claude as coordinator: its one tool is Agent
│   ├── agent_tool.py             the Agent tool written out: only its prompt reaches the subagent
│   ├── sdk_team.py               the same team on the Claude Agent SDK, which runs the loops
│   ├── decompose.py              a plan must cover every area; its Agent calls run side by side
│   ├── brief.py                  the question, the 5 areas to cover, the measures to compare
│   ├── follow_up.py              open questions go to web-search, then synthesis runs again
│   ├── recovery.py               reads a failure, tries another source, lists what stays open
│   ├── pipeline.py               plan, research, fill the gaps, report; a restart goes on
│   └── README.md
├── demo/                         scripted Claude replies and sample questions (7 files)
├── provenance/                   where every claim comes from
│   ├── claims.py                 the record each finding needs, checked against its source
│   ├── conflicts.py              finds where sources disagree; sends back conclusions that hide it
│   └── README.md
├── sources/                      the invented library behind the tools
│   ├── library.py                five web pages, two city PDFs, a keyword search, an outage switch
│   └── README.md
├── state/                        what is done, in files
│   ├── manifest.py               every task and its state, next to each task's saved findings
│   └── README.md
├── subagents/                    the four subagents, each in a conversation of its own
│   ├── runner.py                 runs one subagent: it starts empty, only its last message returns
│   ├── search.py                 web-search: published evidence on one subtopic
│   ├── documents.py              document-analysis: exact numbers from the city PDFs
│   ├── synthesis.py              synthesis: conclusions with checked numbers, open questions
│   ├── report_writer.py          report-writer: sentences with finding ids; code adds sources
│   ├── team.py                   the four by name, for the coordinator, the SDK and the tests
│   └── README.md
├── tests/                        one test file per page, one for .claude/agents/ (7 files)
├── tools/                        the three tools, which role may use which, the MCP server
│   ├── scoped.py                 one tool list per role; a call outside it is refused
│   ├── verify_fact.py            checks one value in a source the team has; it can't search
│   ├── errors.py                 retries a timeout, accepts an empty result, describes a failure
│   ├── search_web.py             search_web: an empty list means "nothing matched", not "no answer"
│   ├── read_document.py          read_document: opens a city PDF by name
│   ├── schema.py                 helpers that write JSON schemas for tools and replies
│   ├── mcp_server.py             the same three tools as an MCP server, for Claude Code
│   └── README.md
├── .env.example                  copy to .env and paste your key (only for --live)
├── .gitignore                    keeps .env, .venv/ and the live run's research-run/ out of git
├── .mcp.json                     Claude Code: starts tools/mcp_server.py as the research server
├── CLAUDE.md                     Claude Code reads it first: how to run, test and coordinate
├── claude_env.py                 the switch between scripted replies and real Claude (--live)
├── explain.py                    prints the # lines above each step, so a run explains itself
├── READING_PYTHON.md             how to read the Python here
├── requirements.txt              the packages for --live and the MCP server
└── README.md                     this file
```

## How it works

```
question
   |
   v
coordinator/ -- one complete prompt each --> web-search, document-analysis
   ^                                                |
   |                                                v
   +--- provenance/ checks, state/ saves <--- findings: excerpt, url, date
   |
   +--- ALL findings in the prompt ---> synthesis ---> a gap? a new task
   |
   +--- the conclusions ---> report-writer ---> sentences with finding ids
                                                    |
                                                    v
                                 code adds the numbered sources: report.md
```

**Remember:** subagents share nothing. What the coordinator doesn't write into the prompt, they don't know.

## Research another question

Change `coordinator/brief.py` (question, areas, measures) and `sources/library.py` (pages and documents). The descriptions of the `read_document` tool (`tools/read_document.py`) and of the document-analysis subagent (`subagents/documents.py` and `.claude/agents/document-analysis.md`) say what the documents hold, so change those too. A `research-run/` folder from the old question stops the pipeline: delete it first.

## Open it in Claude Code

| File | What Claude Code does with it |
| --- | --- |
| `CLAUDE.md` | Reads it at the start of every session: how to run, test and extend the project, and how to coordinate |
| `.claude/agents/` | Offers the four subagents, with the same prompts and tool lists as `subagents/` |
| `.mcp.json` | Offers the three tools as an MCP server (Mac/Linux: change `python` to `python3` if needed) |
| `.claude/settings.json` | Lets the three tools run without asking, and blocks reading `.env` |

Start `claude` in this folder and accept the `research` server when it asks. It needs `pip install mcp`. Then type: "Use the research subagents to find out how cities cut heat in summer." Claude Code is now the coordinator.
