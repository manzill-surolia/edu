# Case study 2: Subagent Context Passing & Attribution Preservation

Three subagents research "blockchain in clinical trials", and a synthesis subagent writes the report. The report said "Blockchain reduces trial enrollment time", and nobody could say which source that came from. This project fixes the hand-over between them: each subagent returns findings that hold the claim and its source together, code checks every finding, synthesis merges them by claim, and code writes the sources into the report.

## Set up on your computer

1. Install **Python 3.10 or newer** from [python.org](https://www.python.org/downloads/). Check it in a terminal: `python --version` (Mac/Linux: `python3 --version`; use `python3` and `pip3` wherever this file says `python` and `pip`).
2. Get the code: **Download code** on the page, unzip it, and open a terminal in the `ccaf-live-case-studies3/2-claim-sources` folder. Each case study is a project of its own.
3. Optional, so the packages stay inside this project: `python -m venv .venv`, then `.venv\Scripts\activate` (Windows; if PowerShell says that running scripts is disabled, type `cmd` first) or `source .venv/bin/activate` (Mac/Linux).
4. `pip install -r requirements.txt` installs `jsonschema` (checks a finding against its JSON schema; the scripted run and the tests need it) and `anthropic` (the Claude API, only for `--live`).
5. Run it with scripted replies (no key, no cost, the same output every time): `python -m coordinator.pipeline`.
6. Run the tests: `python -m unittest` (offline, no key).
7. With real Claude: copy `.env.example` to `.env` (Windows: `copy .env.example .env`, Mac/Linux: `cp .env.example .env`), paste your key after `ANTHROPIC_API_KEY=`, then `python -m coordinator.pipeline --live`. It runs only the part after the fix, on the same invented sources: about 10 calls. `CLAUDE_MODEL` in `.env` picks the model.
8. Optional, to use the subagents in Claude Code: install it with `curl -fsSL https://claude.ai/install.sh | bash` (Mac/Linux) or `irm https://claude.ai/install.ps1 | iex` (Windows PowerShell) ([setup](https://code.claude.com/docs/en/setup)), then see "Open it in Claude Code" below.

## Project structure

New to Python? `READING_PYTHON.md` explains the shortcuts this code uses, such as a for loop in brackets, each with a real line.

```text
2-claim-sources/
├── .claude/
│   ├── agents/                the team, one file each; the program reads the same files
│   │   ├── web-search.md               searches the web, hands over findings
│   │   ├── document-analysis.md        reads given documents, findings with the page
│   │   ├── clinical-research.md        searches medical studies and regulators' texts
│   │   └── synthesis.md                merges findings by claim; has no tools
│   ├── schemas/
│   │   └── structured_finding.json  the format of a finding: 8 fields, 7 required
│   └── settings.json          Claude Code: tests, the scripted run and web search don't ask
├── backend/
│   ├── library.py             5 invented sources: two web pages, two documents, a regulator's note
│   └── README.md
├── coordinator/
│   ├── pipeline.py            the program: the team before and after the fix
│   └── README.md
├── demo/
│   ├── scripted_claude.py     the topic, and the scripted Claude replies for both runs
│   └── README.md
├── prompts/
│   ├── coordinator_subagent_context.md  what the coordinator passes to each subagent
│   ├── before_the_fix.md      the two prompts before the fix: a summary, a coherent report
│   ├── files.py               reads the prompt files and the agent files, without their comments
│   └── README.md
├── provenance/                where each claim comes from
│   ├── contract.py            checks each finding: its format, and its sentence in the source
│   ├── report.py              checks the draft, writes the sources, counts the traced claims
│   └── README.md
├── subagents/
│   ├── runner.py              the loop that runs one subagent and sends broken work back
│   ├── tools.py               one pretend tool for each research subagent
│   └── README.md
├── tests/
│   ├── test_claim_sources.py  23 tests of the rule: python -m unittest
│   └── README.md
├── .env.example               copy to .env and paste your key (only for --live)
├── .gitignore                 keeps .env out of git
├── CLAUDE.md                  Claude Code reads it first: the contract for every hand-over
├── claude_env.py              scripted replies or real Claude (--live): reads .env, sets the model
├── explain.py                 prints the # lines above each step, so a run explains itself
├── READING_PYTHON.md          how to read the Python here
├── requirements.txt           jsonschema, and anthropic for --live
└── README.md                  this file
```

## How it works

```
before:  sources -> 3 summaries -> 1 report           the urls are gone after the first arrow

after:   source -> finding = claim + excerpt + url + title + kind + date
            |
            v
         provenance/contract.py: every field there? the excerpt in the source?
            |                              |
            | yes                          no --> back to the subagent that wrote it
            v
         synthesis: claims, each with the ids of its findings
            |
            v
         provenance/report.py: a finding for every claim? a claim for every finding?
            |                              |
            | yes                          no --> back to synthesis
            v
         the report: code writes the sources under each claim, from the ids
```

| The case study's step | Where it is in this project | Steps in the run |
| --- | --- | --- |
| 1. The format of a structured finding | `.claude/schemas/structured_finding.json`, read by `provenance/contract.py` | 1, 3 |
| 2. The web search subagent | `.claude/agents/web-search.md` | – |
| 3. The document analysis subagent | `.claude/agents/document-analysis.md` | – |
| 4. The synthesis subagent: its rules and the report's structure | `.claude/agents/synthesis.md`; `provenance/report.py` checks the rules and writes the report | 5, 6, 7, 8 |
| 5. The coordinator's prompts for the subagents | `prompts/coordinator_subagent_context.md`, sent by `coordinator/pipeline.py` | 2 |
| 6. The contract in the project's memory: a lost source is corrected at the subagent | `CLAUDE.md`; the program does it in `subagents/runner.py` | 4 |

**Remember:** a source gets lost at the first hand-over that drops it. Keep claim and source in one record from there on.

## What code can check, and what it can't

| Checked by code | Not checked |
| --- | --- |
| Every field of a finding is there, and the date is a date | Whether the subagent chose the right source type |
| The title and the date are the source's, and the excerpt is a sentence of it, word for word | Whether the claim says the same as the excerpt |
| Every claim in the report names a finding, and its numbers are in one of them | Whether the claim goes further than its findings |
| Every finding has a place under a claim | Whether Claude put it on the right side, for or against |

That is why the report prints the excerpt under each claim: a reader can compare the two in a second.

Claude is asked for this format with [structured outputs](https://platform.claude.com/docs/en/build-with-claude/structured-outputs), so a complete reply fits the schema. The check is still needed. The API accepts `minLength` but [doesn't enforce it](https://platform.claude.com/docs/en/build-with-claude/structured-outputs/schema-rules#unsupported-features), so a url can come back empty. And a schema can't know what the source says.

## Where this project differs from the case study

- In the case study's schema every finding needs a date. Many pages have none, and a field that must hold a date can make Claude invent one. Here `publication_date` must be there but may be `null`, and the report says "no date".
- The case study asks for JSON in the prompt and trusts it. Here code checks each hand-over and sends a broken one back.
- The case study's synthesis returns every source again, with counts. Here it returns the ids of the findings, and code writes the sources and the counts. Claude can't mistype a url that it doesn't type.
- The case study's report says that a newer source replaces an older claim. Here both stay, with their dates. In this example the older study is the better one: it compared two groups, and the newer pilot didn't.
- The case study's order of credibility leaves out regulators. Here they come second, after journals.
- An agent file for Claude Code needs `name` and `description` between two `---` lines; the case study's files have neither. The names are ours, with hyphens as in the docs: `web-search`. The case study's scenario has a clinical research subagent but no file for it, so this project adds one.
- The case study keeps the memory in `.claude/CLAUDE.md`. Claude Code reads that place too. Here `CLAUDE.md` is at the top, as in the other projects. `.claude/schemas/` is an ordinary folder: Claude Code gets the format because `CLAUDE.md` imports the file with `@`.
- The subagents run one after the other. Starting them side by side is left out, so this project shows one rule.

## What the scripted run proves

- It proves what the code does: which finding goes back, what synthesis gets, and which claims are in the report. The mistakes are scripted. It doesn't say how often Claude makes them.
- "Traced" means that a claim names a source that a subagent read. It doesn't mean that the claim is true.
- Before the fix, real Claude may keep a url in its summary now and then. Nothing makes sure that it does.

## Open it in Claude Code

- `claude` starts a session. `CLAUDE.md` loads with the format of a finding, and each subagent gets them too.
- To research a topic there, ask for it: `Research "blockchain in clinical trials" with the subagents of this project and write the report.` The subagents then search the real web with `WebSearch` and `WebFetch`. A new site is checked first: in auto mode a classifier does it, in Manual mode Claude Code asks you ([WebFetch](https://code.claude.com/docs/en/tools-reference#webfetch-tool-behavior)). No code checks the findings there, and `WebFetch` mostly returns an answer about a page, not its text, so an excerpt may not be word for word. Open a few urls yourself before you trust the report.
- `.claude/settings.json` lets Claude Code run the tests, the scripted program and web searches without asking, and denies reading `.env`. Its `ask` rule makes a `--live` run ask you every time, because it costs money.
