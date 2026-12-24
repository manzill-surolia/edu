# Case study 3: Error Propagation & Recovery in Multi-Agent System

A research team writes a report on what regulators ask of clinical trials that keep their records on a blockchain. A document analysis subagent ran into a 30-second timeout and handed over an empty list, marked as a success. The report then said that there are no rules. In this project a failed search comes back as a structured error: what failed, what was asked, what arrived, what is missing and what else could be tried. The coordinator decides with it, and the report names every gap with its reason.

## Set up on your computer

1. Install **Python 3.10 or newer** from [python.org](https://www.python.org/downloads/). Check it in a terminal: `python --version` (Mac/Linux: `python3 --version`; use `python3` and `pip3` wherever this file says `python` and `pip`).
2. Get the code: **Download code** on the page, unzip it, and open a terminal in the `ccaf-live-case-studies3/3-structured-errors` folder. Each case study is a project of its own.
3. Optional, so the packages stay inside this project: `python -m venv .venv`, then `.venv\Scripts\activate` (Windows; if PowerShell says that running scripts is disabled, type `cmd` first) or `source .venv/bin/activate` (Mac/Linux).
4. `pip install -r requirements.txt` installs `jsonschema` (checks an error against its JSON schema; the scripted run and the tests need it) and `anthropic` (the Claude API, only for `--live`).
5. Run it with scripted replies (no key, no cost, the same output every time): `python -m coordinator.research`.
6. Run the tests: `python -m unittest` (offline, no key).
7. With real Claude: copy `.env.example` to `.env` (Windows: `copy .env.example .env`, Mac/Linux: `cp .env.example .env`), paste your key after `ANTHROPIC_API_KEY=`, then `python -m coordinator.research --live`. It runs only the part after the fix, on the same invented sources: about 15 to 20 calls. `CLAUDE_MODEL` in `.env` picks the model.
8. Optional, to use the team in Claude Code: install it with `curl -fsSL https://claude.ai/install.sh | bash` (Mac/Linux) or `irm https://claude.ai/install.ps1 | iex` (Windows PowerShell) ([setup](https://code.claude.com/docs/en/setup)), then see "Open it in Claude Code" below.

## Project structure

New to Python? `READING_PYTHON.md` explains the shortcuts this code uses, such as a for loop in brackets, each with a real line.

```text
3-structured-errors/
├── .claude/
│   ├── agents/                the team, one file each; the program reads the same files
│   │   ├── research-coordinator.md        starts the subagents, decides after an error
│   │   ├── document-analysis.md           reads documents, never hides a failure
│   │   └── synthesis.md                   writes the report; has no tools
│   ├── schemas/
│   │   └── structured_error.json  the format of an error: 9 fields, 7 required
│   └── settings.json          Claude Code: tests, the scripted run and web search don't ask
├── backend/
│   ├── sources.py             two invented sources: a slow year, an expired key, a missing file
│   └── README.md
├── coordinator/
│   ├── research.py            the program: the coordinator's loop and the report
│   ├── recovery.py            the tool for a decision, and the limits in code
│   ├── gaps.py                what each section has, what it lacks and why
│   ├── before.py              the team before the fix: every failure is an empty success
│   └── README.md
├── demo/
│   ├── scripted_claude.py     the question, and a stand-in for Claude
│   └── README.md
├── subagents/
│   ├── search.py              the search tool: names a failure, keeps what has arrived
│   ├── runner.py              runs one subagent, writes the error into its hand-over
│   └── README.md
├── tests/
│   ├── test_structured_errors.py  27 tests of the rule: python -m unittest
│   └── README.md
├── .env.example               copy to .env and paste your key (only for --live)
├── .gitignore                 keeps .env out of git
├── CLAUDE.md                  Claude Code reads it first: the contract for errors
├── claude_env.py              scripted replies or real Claude (--live): reads .env, sets the model
├── explain.py                 prints the # lines above each step, so a run explains itself
├── READING_PYTHON.md          how to read the Python here
├── requirements.txt           jsonschema, and anthropic for --live
└── README.md                  this file
```

## How it works

```
before:  timeout ------+
         expired key --+--> [] , "success" --> "There are no rules"
         no documents -+

after:   timeout ------> error: retryable, 2 documents, 2022-2024 missing --+
         expired key --> error: not retryable, everything missing ----------+
         no documents -> no error, an empty list --> "nothing published"    |
                                                                            v
                                        the coordinator decides, code holds the limits
                                          |-- fewer years, or another source --> a new subagent
                                          |-- go on, or a person ----------+
                                                                           v
                                        the report: text by Claude, every gap by code
```

| What happened | Before the fix | After the fix |
| --- | --- | --- |
| guidance: the register was too slow | success, `[]` | `timeout`. A search for 2023-2024 gets through. 2022 is a named gap |
| payments: nothing was ever published | success, `[]` | success, `[]`: "nothing published" |
| inspections: the key has expired | success, `[]` | `access_denied`. The portal has summaries until 2023. 2024 is a named gap, with "renew the key" |

| The case study's step | Where it is in this project | Steps in the run |
| --- | --- | --- |
| 1. The format of a structured error | `.claude/schemas/structured_error.json`, checked by `structured_error()` in `subagents/search.py` | 2 |
| 2. The document analysis subagent: errors, partial results, a valid empty result | `subagents/search.py` and `subagents/runner.py`; its prompt is `.claude/agents/document-analysis.md` | 1, 3, 4 |
| 3. The coordinator's rules after an error | `.claude/agents/research-coordinator.md`; the limits are `no_use()` in `coordinator/recovery.py` | 6 |
| 4. The tool `handle_subagent_error` | `HANDLE_TOOL` in `coordinator/recovery.py`, carried out by `recover()` in `coordinator/research.py` | 5 |
| 5. The report names its gaps | `notes()` in `coordinator/gaps.py`; the rules for the text are in `.claude/agents/synthesis.md` | 7, 8 |
| 6. The contract in the project's memory | `CLAUDE.md` | – |

**Remember:** "I could not look" and "I looked, and there is nothing" are two different answers. Only the place where it failed can tell them apart.

## Three places that can deal with a failure

| Who | What it can do | What it can't know |
| --- | --- | --- |
| The search | Try once more, and go on from the year where it stopped | Whether another source would do |
| The coordinator | Fewer years, another source, go on, ask a person | What went wrong, unless the error says so |
| The report | Name the gap, its reason and what to do about it | What is in the documents that nobody read |

The one document that the register could not send in time is the rule of 2022: personal data of patients must stay off the ledger. Before the fix nobody would look for it. After the fix the report says that 2022 is missing.

## Where this project differs from the case study

- In the case study the subagent writes the error as JSON, because its prompt says so. Here code builds the error from the search that failed. A subagent can't forget it. Claude writes only what the documents say.
- The case study gives the whole `error` back as an input of `handle_subagent_error`. Here Claude names the subagent, the action and the new search. Code has the error already, and Claude can't change it by copying it.
- The case study's coordinator is a JSON file with `allowedTools` and `tools`. An agent file for Claude Code is Markdown, with `name`, `description` and `tools` between two `---` lines, and it can't define a tool. So the tool is part of the request that `coordinator/research.py` sends. The `Agent` tool starts the subagents; `Task` still works as an alias in Claude Code.
- The schema has one more field, `years_not_reached`. "2 documents arrived" doesn't say what is missing. `partial_results` is required here, so an empty list has to be said. The time of each download is left out, so that every run prints the same.
- The notes under the report are written by code. In the case study the synthesis subagent writes them, and a prompt only makes that likely.
- `estimated_impact` counts the missing years, nothing else: 1 is low, 2 are medium, 3 or more are high. One missing year can still hold the rule that matters most, as 2022 does here.
- The case study keeps the memory in `.claude/CLAUDE.md`. Claude Code reads that place too. Here `CLAUDE.md` is at the top, as in the other projects.
- The subagents run one after the other. Starting them side by side is left out, so this project shows one rule.

`isError` is the name of the flag in MCP. In a `tool_result` for the Claude API it is `is_error`. The other fields are an agreement between the tools and the agents of this project: neither MCP nor the API knows them.

## What the scripted run proves

- It proves what the code does: what each failure turns into, what the coordinator gets, which decision is refused and what stands under the report.
- The decisions are scripted, and one is wrong on purpose. The run doesn't say how well Claude decides.
- Code checks years, not words. If synthesis writes something wrong about a document, no code sees it. It only sees a document that isn't named in the text.
- "Nothing published" is what one source said. The report names that source.

## Open it in Claude Code

- `claude --agent research-coordinator` starts a session as the coordinator. Ask a research question. The subagents then search the real web with `WebSearch` and `WebFetch`. A new site is checked first: in auto mode a classifier does it, in Manual mode Claude Code asks you ([WebFetch](https://code.claude.com/docs/en/tools-reference#webfetch-tool-behavior)). There is no `handle_subagent_error` and no code that writes the notes: the agent files ask for both, so read the report with that in mind.
- `claude` alone starts a normal session, to work on the code. `CLAUDE.md` loads at the start with the contract for errors.
- `.claude/settings.json` lets Claude Code run the tests, the scripted program and web searches without asking, and denies reading `.env`. Its `ask` rule makes a `--live` run ask you every time, because it costs money.
