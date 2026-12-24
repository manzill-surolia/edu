# Case study 4: Context Management & Large Research Sessions

A coordinator researches "quantum computing in finance" for hours with a team of subagents. Each subagent handed over all that it had read and thought. The coordinator's context filled up, and it asked for the same search twice and told synthesis the wrong things about what was missing. In this project a subagent saves its full findings in a file and hands over a summary of at most 500 tokens. A manifest in the session folder knows what is covered, and synthesis reads the details from the files.

## Set up on your computer

1. Install **Python 3.10 or newer** from [python.org](https://www.python.org/downloads/). Check it in a terminal: `python --version` (Mac/Linux: `python3 --version`; use `python3` and `pip3` wherever this file says `python` and `pip`).
2. Get the code: **Download code** on the page, unzip it, and open a terminal in the `ccaf-live-case-studies3/4-compact-context` folder. Each case study is a project of its own.
3. Optional, so the packages stay inside this project: `python -m venv .venv`, then `.venv\Scripts\activate` (Windows; if PowerShell says that running scripts is disabled, type `cmd` first) or `source .venv/bin/activate` (Mac/Linux).
4. `pip install -r requirements.txt` installs `jsonschema` (checks a saved summary against its JSON schema; the scripted run and the tests need it) and `anthropic` (the Claude API, only for `--live`).
5. Run it with scripted replies (no key, no cost, the same output every time): `python -m coordinator.research`. It works in a temporary folder and deletes it at the end.
6. Run the tests: `python -m unittest` (offline, no key).
7. With real Claude: copy `.env.example` to `.env` (Windows: `copy .env.example .env`, Mac/Linux: `cp .env.example .env`), paste your key after `ANTHROPIC_API_KEY=`, then `python -m coordinator.research --live`. It runs only the part after the fix, on the same invented sources: about 20 to 30 calls. It keeps its files in `projects/research_session_123/`, so you can open them. Stop it with Ctrl+C and run it again, and it goes on from the manifest (only the subagent that was at work starts over). Delete that folder to start over. `CLAUDE_MODEL` in `.env` picks the model.
8. Optional, to use the team in Claude Code: install it with `curl -fsSL https://claude.ai/install.sh | bash` (Mac/Linux) or `irm https://claude.ai/install.ps1 | iex` (Windows PowerShell) ([setup](https://code.claude.com/docs/en/setup)), then see "Open it in Claude Code" below.

## Project structure

New to Python? `READING_PYTHON.md` explains the shortcuts this code uses, such as a for loop in brackets, each with a real line.

```text
4-compact-context/
├── .claude/
│   ├── agents/                the team, one file each; the program reads the same files
│   │   ├── research-coordinator.md        decides from summaries, opens no file
│   │   ├── web-search.md                  saves all findings, returns a summary
│   │   ├── document-analysis.md           the same for papers and official documents
│   │   └── synthesis.md                   reads the files, writes the report
│   ├── schemas/
│   │   └── subagent_output_compact.json  the format of a summary
│   └── settings.json          Claude Code: tests, web search and files in projects/ don't ask
├── backend/
│   ├── library.py             17 invented web pages and papers, and which ones were read
│   └── README.md
├── coordinator/
│   ├── research.py            the program: the coordinator's loop, before and after the fix
│   ├── before.py              the team before the fix: all of it goes to the coordinator
│   └── README.md
├── demo/
│   ├── scripted_claude.py     a stand-in for Claude
│   └── README.md
├── session/                   what a session keeps outside the context
│   ├── compact.py             builds the summary, and holds its size
│   ├── manifest.py            the files with findings, who covered what, what is open
│   └── README.md
├── subagents/
│   ├── research.py            one research subagent: search, save, hand over a summary
│   ├── runner.py              the loop that runs a subagent in its own conversation
│   ├── synthesis.py           opens the files itself and writes the report
│   └── README.md
├── tests/
│   ├── test_compact_context.py  21 tests of the rule: python -m unittest
│   └── README.md
├── .env.example               copy to .env and paste your key (only for --live)
├── .gitignore                 keeps .env and projects/ (the files of a live run) out of git
├── CLAUDE.md                  Claude Code reads it first: summaries here, findings in files
├── claude_env.py              scripted replies or real Claude (--live): reads .env, sets the model
├── explain.py                 prints the # lines above each step, so a run explains itself
├── READING_PYTHON.md          how to read the Python here
├── requirements.txt           jsonschema, and anthropic for --live
└── README.md                  this file
```

## How it works

```
before:  subagent: pages + thoughts + findings --- all of it ---> the coordinator's context

after:   subagent: pages + thoughts + findings
            |                        |
            | all findings           | a summary, at most 500 tokens
            v                        v
         a file in projects/      the coordinator <--- what is open --- the manifest
            |                        |                                     ^
            |                        +--- the same search again? --- no ---+
            v
         synthesis reads the files ---> the report
```

| Who | Has in its context | Finds the rest in |
| --- | --- | --- |
| A research subagent | The pages of 1 to 3 domains | Nothing more: it ends after its summary |
| The coordinator | The summaries | The manifest, when it starts new |
| Synthesis | The summaries and all findings | The files that the summaries name |

| The case study's step | Where it is in this project | Steps in the run |
| --- | --- | --- |
| 1. The format of the compact output | `.claude/schemas/subagent_output_compact.json`; `session/compact.py` fills it in | 1, 3 |
| 2. The web search subagent returns it | `.claude/agents/web-search.md` and `subagents/research.py` | 2 |
| 3. The manifest of the session | `session/manifest.py`; it writes `projects/<session>/subagent_findings_manifest.json` | 4, 6, 7 |
| 4. The coordinator decides from summaries, synthesis fetches the details | `.claude/agents/research-coordinator.md`, `coordinator/research.py` and `subagents/synthesis.py` | 5, 8 |
| 5. The rules in the project's memory | `CLAUDE.md` | – |

**Remember:** what a subagent returns stays in the coordinator's context for the rest of the session. Return what it needs to decide, and the name of the file with the rest.

## Other ways to save context

| What you could do | What it does | Why it doesn't fix this case |
| --- | --- | --- |
| [Compaction](https://platform.claude.com/docs/en/build-with-claude/compaction): old messages become a recap | Makes room in a long conversation. The docs name it first for that | The next long result fills the context again, and a recap can lose what is covered. Use it as well, not instead |
| [Context editing](https://platform.claude.com/docs/en/build-with-claude/context-editing): old tool results are cleared | Takes out results that nobody needs any more | Without a manifest, the list of what is covered goes with them |
| A bigger context window | More room | The docs say that accuracy goes down as the context grows ([context windows](https://platform.claude.com/docs/en/build-with-claude/context-windows)). More room isn't more attention |

## Where this project differs from the case study

- In the case study the subagent writes the whole summary, with the counts. Here Claude chooses the key findings and gives one sentence of advice. Code counts, names the domains and holds the size, because it has seen every search and every finding.
- The summary has one more field, `domains_unfinished`. A subagent that was cut off has not shown that there is nothing. Some fields of the case study are gone: the key claims stood in it twice, and so did the number of findings.
- The case study's manifest is a record. Here it is a rule too: code refuses a search that is done already.
- The manifest has no times, so that every run writes the same.
- An agent file for Claude Code needs `name` and `description` between two `---` lines; the case study's files have neither. The names are ours, with hyphens as in the docs: `web-search`. The `Agent` tool starts the subagents; `Task` still works as an alias in Claude Code.
- The case study keeps the memory in `.claude/CLAUDE.md`. Claude Code reads that place too. Here `CLAUDE.md` is at the top, as in the other projects.
- The subagents run one after the other. Starting them side by side is left out, so this project shows one rule.

## What the scripted run proves

- It proves what the code does: what is in the coordinator's context, how much of it there is, which search is refused and what synthesis can read.
- The sizes are measured on the messages that were really sent. Tokens are an estimate: 2.7 characters for each ([glossary](https://platform.claude.com/docs/en/about-claude/glossary#tokens)). The API reports the true number in `usage`. The window of 14,000 tokens is tiny on purpose. A real one holds 200,000 or a million.
- The coordinator's mistakes before the fix are scripted. The run doesn't show that real Claude makes them at 84%, and it can't confirm the case study's 60-70% or its hours.
- "Covered" means that there is at least one finding. Whether that is enough for a report, code can't say.

## Open it in Claude Code

- `claude --agent research-coordinator` starts a session as the coordinator. Name a topic. The subagents search the real web and write their findings into `projects/`. A new site is checked first: in auto mode a classifier does it, in Manual mode Claude Code asks you ([WebFetch](https://code.claude.com/docs/en/tools-reference#webfetch-tool-behavior)). No code builds the summaries or keeps the manifest there: the agent files ask for both, so look into the manifest now and then.
- `claude` alone starts a normal session, to work on the code. `CLAUDE.md` loads at the start with the rules.
- `.claude/settings.json` lets Claude Code run the tests, the scripted program and web searches and write files in `projects/` without asking, and denies reading `.env`. Its `ask` rule makes a `--live` run ask you every time, because it costs money.
