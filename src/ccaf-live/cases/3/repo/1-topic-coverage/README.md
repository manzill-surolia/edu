# Case study 1: Coordinator Task Decomposition & Subagent Spawning

A coordinator researches "emerging blockchain applications in healthcare" with a team of search subagents. It split the topic into three narrow subtasks, every subagent did its job, and the report still left out clinical decision support, drug development and regulatory compliance. This project fixes the split: the coordinator hands in a map of the whole topic, code checks the map before any subagent starts, each domain gets one subagent, and the report ends with what it covers and what it doesn't.

## Set up on your computer

1. Install **Python 3.10 or newer** from [python.org](https://www.python.org/downloads/). Check it in a terminal: `python --version` (Mac/Linux: `python3 --version`; use `python3` and `pip3` wherever this file says `python` and `pip`).
2. Get the code: **Download code** on the page, unzip it, and open a terminal in the `ccaf-live-case-studies3/1-topic-coverage` folder. Each case study is a project of its own.
3. Optional, so the packages stay inside this project: `python -m venv .venv`, then `.venv\Scripts\activate` (Windows; if PowerShell says that running scripts is disabled, type `cmd` first) or `source .venv/bin/activate` (Mac/Linux).
4. `pip install -r requirements.txt` installs `anthropic` (the Claude API). The scripted run doesn't need it.
5. Run it with scripted replies (no key, no cost, the same output every time): `python -m coordinator.research`.
6. Run the tests: `python -m unittest` (offline, no key).
7. With real Claude: copy `.env.example` to `.env` (Windows: `copy .env.example .env`, Mac/Linux: `cp .env.example .env`), paste your key after `ANTHROPIC_API_KEY=`, then `python -m coordinator.research --live`. It runs only the part after the fix, on the same invented library: one coordinator and one subagent for each domain it finds, about 20 calls or more. `CLAUDE_MODEL` in `.env` picks the model.
8. Optional, to use the team in Claude Code: install it with `curl -fsSL https://claude.ai/install.sh | bash` (Mac/Linux) or `irm https://claude.ai/install.ps1 | iex` (Windows PowerShell) ([setup](https://code.claude.com/docs/en/setup)), then see "Open it in Claude Code" below.

## Project structure

New to Python? `READING_PYTHON.md` explains the shortcuts this code uses, such as a for loop in brackets, each with a real line.

```text
1-topic-coverage/
├── .claude/
│   ├── agents/                the team, one file each; the program reads the same files
│   │   ├── research-coordinator.md              the coordinator's system prompt
│   │   ├── search-any-domain.md                 for a domain that has no specialist
│   │   ├── search-blockchain-payments.md        payments, insurance claims
│   │   ├── search-clinical-operations.md        drug development, trials, supply
│   │   ├── search-compliance.md                 regulation, audit trails
│   │   ├── search-data-management.md            medical records, privacy
│   │   └── search-emerging.md                   new uses, such as telemedicine
│   └── settings.json          Claude Code: tests, the scripted run and web search don't ask
├── backend/
│   ├── library.py             12 invented sources, each with a hidden label for its domain
│   └── README.md
├── coordinator/
│   ├── research.py            the program: the coordinator's loop, before and after the fix
│   ├── topic_map.py           the map tool, and the two checks before a subagent starts
│   ├── coverage.py            what the report covers, by domain; written by code
│   └── README.md
├── demo/
│   ├── scripted_claude.py     the topic, the narrow and the complete split, a stand-in for Claude
│   └── README.md
├── prompts/
│   ├── decomposition_template.md  the first message: the topic and the angles to go through
│   ├── coordinator_before.md  the system prompt before the fix
│   ├── files.py               reads the prompt files and the agent files, without their comments
│   └── README.md
├── subagents/
│   ├── runner.py              the loop that runs one subagent; what counts as a finding
│   ├── tools.py               the two search tools, on the library
│   └── README.md
├── tests/
│   ├── test_topic_coverage.py  17 tests of the rule: python -m unittest
│   └── README.md
├── .env.example               copy to .env and paste your key (only for --live)
├── .gitignore                 keeps .env out of git
├── CLAUDE.md                  Claude Code reads it first: the "map first" rule for whoever edits
├── claude_env.py              scripted replies or real Claude (--live): reads .env, sets the model
├── explain.py                 prints the # lines above each step, so a run explains itself
├── READING_PYTHON.md          how to read the Python here
├── requirements.txt           the package for --live
└── README.md                  this file
```

## How it works

```
before:  topic -> 3 subtasks -> 3 subagents, all successful -> a report on 2 domains of 5

after:   topic + 6 angles
            |
            v
         the map: a domain or a reason for every angle     incomplete? back to Claude
            |
            v
         Agent calls: one per domain, all in one reply     one forgotten? none starts
            |
            v
         one subagent per domain -> findings, each with its source
            |
            v
         report + coverage: in the report / nothing found / not researched
```

| The case study's step | Where it is in this project | Steps in the run |
| --- | --- | --- |
| 1. The coordinator's system prompt: name all major domains, no overlap | `.claude/agents/research-coordinator.md`, the text below its fields | – |
| 2. The coordinator's definition, and the tool `think_about_decomposition` | The fields of the same file; the tool is `think_tool()` in `coordinator/topic_map.py` | 2 |
| 3. The prompt template: go through the angles, then assign the domains | `prompts/decomposition_template.md` | 1 |
| 4. The subagent definitions | `.claude/agents/search-*.md`, run by `subagents/runner.py` | 4 |
| 5. The reply: all calls at once, one for each domain | `check_calls()` in `coordinator/topic_map.py`, called by `coordinator/research.py` | 3 |
| Coverage notes for the gaps (at the end of its step 3) | `coordinator/coverage.py` | 5, 6, 7 |

**Remember:** a subagent can only do the task it was given. If a report misses a whole domain, read the coordinator's split first.

## What code can check, and what it can't

| Checked by code | Not checked |
| --- | --- |
| Every angle has a domain, or a reason why it has none | Whether Claude thought of every domain at that angle |
| No subject is listed in two domains | Whether two subjects with different names mean the same |
| Each domain of the map has one subagent, and an accepted domain can't be dropped | Whether the prompt for a subagent is a good one |
| A finding comes from a source that the subagent opened | Whether the finding repeats the source correctly |

That is why the note under the report lists the domains and the reasons: a reader who knows the topic can see at once what nobody thought of. The labels in step 7 of the run are there to measure this example only. A real topic has no such list.

## Where this project differs from the case study

- The case study shows the coordinator and the subagents as JSON, with `systemPrompt`, `allowedTools` and `instructions`. An agent file for Claude Code is Markdown: `name`, `description` and `tools` between two `---` lines, and the system prompt below them. It can't define a tool, so `think_about_decomposition` is part of the request that `coordinator/research.py` sends.
- The `Agent` tool starts the subagents; `Task` still works as an alias in Claude Code.
- The case study's five subagents have no place for clinical decision support, one of the domains its own report missed. So the map decides which domains there are, not the list of subagents, and `search-any-domain` takes a domain without a specialist.
- The case study asks for at least 4 or 5 subagents. Five narrow subtasks can still leave the same domains out, so code checks the angles, not the number. A narrow question may need one subagent only.
- The coordinator writes the report itself. The scenario's document analysis, synthesis and report subagents are left out, so this project shows one rule.

## Open it in Claude Code

- `claude --agent research-coordinator` starts a session as the coordinator. Type a topic, for example `emerging blockchain applications in healthcare`. The subagents then search the real web with `WebSearch` and `WebFetch`. A new site is checked first: in auto mode a classifier does it, in Manual mode Claude Code asks you ([WebFetch](https://code.claude.com/docs/en/tools-reference#webfetch-tool-behavior)). No code checks the map there: read it before you trust the report.
- `claude` alone starts a normal session, to work on the code. `CLAUDE.md` loads at the start and holds the "map first" rule.
- `.claude/settings.json` lets Claude Code run the tests, the scripted program and web searches without asking, and denies reading `.env`. Its `ask` rule makes a `--live` run ask you every time, because it costs money.
