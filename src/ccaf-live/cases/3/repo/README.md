# Case studies 3: Multi-Agent Research System

Scenario 3's case studies, each as a project of its own that you can run. Every project starts from the problem the case study describes and fixes it in code.

## Set up on your computer

1. Install **Python 3.10 or newer** from [python.org](https://www.python.org/downloads/). Check it in a terminal: `python --version` (Mac/Linux: `python3 --version`; use `python3` and `pip3` wherever this file says `python` and `pip`).
2. Get the code: **Download code** on the page, and unzip it. You get the folder `ccaf-live-case-studies3` with one folder per case study.
3. Open a terminal in a case study's folder, for example `ccaf-live-case-studies3/1-topic-coverage` (Windows 11: right-click the folder and choose **Open in Terminal**). Each one has its own README with the same steps.
4. Optional, so the packages stay inside the project: `python -m venv .venv`, then `.venv\Scripts\activate` (Windows; if PowerShell says that running scripts is disabled, type `cmd` first) or `source .venv/bin/activate` (Mac/Linux).
5. `pip install -r requirements.txt` installs what that project needs. Do it before the first run: a scripted run can need `jsonschema`, which checks a finding, an error or a summary against its JSON schema.
6. Run the project with scripted replies (no key, no cost): the command is in the table below (leave out its `cd` when your terminal is in that folder already). Then its tests: `python -m unittest`.
7. With real Claude: in the project's folder copy `.env.example` to `.env` (Windows: `copy .env.example .env`, Mac/Linux: `cp .env.example .env`), paste your key after `ANTHROPIC_API_KEY=`, and add `--live` to the command.

## Project structure

```text
ccaf-live-case-studies3/
├── 1-topic-coverage/          Case study 1: no domain of the topic is forgotten
│   ├── coordinator/
│   │   ├── research.py  C3.1  the program: python -m coordinator.research
│   │   ├── topic_map.py  C3.1  the map of the topic, and the checks before a subagent starts
│   │   └── coverage.py  C3.1  what the report covers, by domain
│   ├── subagents/
│   │   └── runner.py    C3.1  the loop that runs one subagent
│   ├── prompts/
│   │   └── decomposition_template.md  C3.1  the request: go through every angle of the topic
│   ├── .claude/
│   │   └── agents/            the coordinator and six search subagents
│   │       ├── research-coordinator.md  C3.1  the coordinator's system prompt
│   │       └── search-clinical-operations.md  C3.1  one of the subagents
│   ├── backend/               12 invented sources
│   ├── demo/                  a stand-in for Claude
│   ├── tests/                 python -m unittest
│   ├── CLAUDE.md              the rule for whoever edits the code
│   └── README.md              set up, structure, how it works
├── 2-claim-sources/           Case study 2: every claim keeps its source
│   ├── coordinator/
│   │   └── pipeline.py  C3.2  the program: python -m coordinator.pipeline
│   ├── provenance/
│   │   ├── contract.py  C3.2  checks each finding against its format and its source
│   │   └── report.py    C3.2  checks the claims, writes the sources under them
│   ├── subagents/
│   │   └── runner.py    C3.2  runs one subagent, sends broken work back to it
│   ├── prompts/
│   │   └── coordinator_subagent_context.md  C3.2  what each subagent is told
│   ├── .claude/
│   │   ├── schemas/
│   │   │   └── structured_finding.json  C3.2  the format of a finding
│   │   └── agents/            three research subagents and synthesis
│   │       ├── web-search.md  C3.2  searches the web, hands over findings
│   │       ├── document-analysis.md  C3.2  reads documents, findings with the page
│   │       └── synthesis.md   C3.2  merges findings by claim
│   ├── backend/               5 invented sources
│   ├── demo/                  scripted Claude replies
│   ├── tests/                 python -m unittest
│   ├── CLAUDE.md        C3.2  the contract for every hand-over
│   └── README.md              set up, structure, how it works
├── 3-structured-errors/       Case study 3: a failed search is never an empty result
│   ├── coordinator/
│   │   ├── research.py  C3.3  the program: python -m coordinator.research
│   │   ├── recovery.py  C3.3  the decision after an error, and its limits
│   │   ├── gaps.py      C3.3  what each section lacks, and why
│   │   └── before.py    C3.3  the team before the fix
│   ├── subagents/
│   │   ├── search.py    C3.3  names a failure, keeps what has arrived
│   │   └── runner.py    C3.3  runs one subagent, adds the error to its hand-over
│   ├── .claude/
│   │   ├── schemas/
│   │   │   └── structured_error.json  C3.3  the format of an error
│   │   └── agents/            the coordinator and two subagents
│   │       ├── research-coordinator.md  C3.3  decides after an error
│   │       ├── document-analysis.md  C3.3  reads documents, hides no failure
│   │       └── synthesis.md   C3.3  writes the report
│   ├── backend/               two invented sources that fail in different ways
│   ├── demo/                  a stand-in for Claude
│   ├── tests/                 python -m unittest
│   ├── CLAUDE.md        C3.3  the contract for errors
│   └── README.md              set up, structure, how it works
├── 4-compact-context/         Case study 4: the coordinator reads summaries, files hold the rest
│   ├── coordinator/
│   │   ├── research.py  C3.4  the program: python -m coordinator.research
│   │   └── before.py    C3.4  the team before the fix
│   ├── session/
│   │   ├── compact.py   C3.4  builds the summary, and holds its size
│   │   └── manifest.py  C3.4  the files with findings, who covered what, what is open
│   ├── subagents/
│   │   ├── research.py  C3.4  one research subagent: search, save, hand over a summary
│   │   ├── runner.py    C3.4  the loop that runs one subagent
│   │   └── synthesis.py  C3.4  opens the files itself and writes the report
│   ├── .claude/
│   │   ├── schemas/
│   │   │   └── subagent_output_compact.json  C3.4  the format of a summary
│   │   └── agents/            the coordinator and three subagents
│   │       ├── research-coordinator.md  C3.4  decides from summaries
│   │       ├── web-search.md  C3.4  saves all findings, returns a summary
│   │       └── synthesis.md   C3.4  reads the files, writes the report
│   ├── backend/               17 invented web pages and papers
│   ├── demo/                  a stand-in for Claude
│   ├── tests/                 python -m unittest
│   ├── CLAUDE.md        C3.4  summaries in the context, findings in files
│   └── README.md              set up, structure, how it works
├── 5-parallel-searches/       Case study 5: searches side by side, no report with an open gap
│   ├── coordinator/
│   │   ├── research.py  C3.5  the program: python -m coordinator.research
│   │   ├── spawning.py  C3.5  which calls of a reply may start
│   │   ├── coverage.py  C3.5  what is still open, and why a report can't go out yet
│   │   ├── clock.py     C3.5  how long a reply takes when its subagents start together
│   │   └── before.py    C3.5  the team before the fix
│   ├── subagents/
│   │   ├── search.py    C3.5  finds sources for one area or one region
│   │   ├── synthesis.py  C3.5  writes the report, names its gaps in a list
│   │   └── runner.py    C3.5  the loop that runs one subagent
│   ├── .claude/
│   │   └── agents/            the coordinator and two subagents
│   │       ├── research-coordinator.md  C3.5  starts together, closes the gaps
│   │       ├── web-search.md  C3.5  finds sources
│   │       └── synthesis.md   C3.5  writes the report; has no tools
│   ├── backend/               13 invented sources, and the published reports
│   ├── demo/                  a stand-in for Claude
│   ├── tests/                 python -m unittest
│   ├── CLAUDE.md        C3.5  the two rules for whoever edits the code
│   └── README.md              set up, structure, how it works
└── README.md                  this file
```

## The case studies

| Case study | The problem | The fix | Run |
| --- | --- | --- | --- |
| 1 · Coordinator Task Decomposition & Subagent Spawning | Three narrow subtasks: every subagent succeeds, and three major domains are missing from the report | A map of the whole topic that code checks before any subagent starts, and a report that names its gaps | `cd 1-topic-coverage` then `python -m coordinator.research` |
| 2 · Subagent Context Passing & Attribution Preservation | The report makes claims, and nobody can say which source they came from | Findings instead of summaries: claim and source in one record, checked at every hand-over | `cd 2-claim-sources` then `python -m coordinator.pipeline` |
| 3 · Error Propagation & Recovery in Multi-Agent System | A timeout comes back as an empty success, and the report has a gap that nobody can explain | A structured error for every failure, a coordinator that decides with it, and a report that names each gap and its reason | `cd 3-structured-errors` then `python -m coordinator.research` |
| 4 · Context Management & Large Research Sessions | All that the subagents read and think fills the coordinator's context. It repeats a search and says wrong things about what is missing | Summaries of at most 500 tokens for the coordinator, full findings in files, and a manifest that knows what is covered | `cd 4-compact-context` then `python -m coordinator.research` |
| 5 · Research Latency & Coverage Gaps | Four searches wait for each other, and the report goes out although synthesis notes that EU sources are missing | All independent searches in one reply, and no publishing before each gap has had its own search | `cd 5-parallel-searches` then `python -m coordinator.research` |

**Remember:** each folder is a complete project. Open its README first.
