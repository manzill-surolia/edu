# Domain 1: Agentic Architecture & Orchestration

The claims desk of Brightwater Insurance, a made-up small insurer for homes and shops. Customers send in claims with a repair invoice, and an agent decides where each one goes: to payment, or to a person. The project is one application with one program per task statement of the domain. Each program is a part of that desk, and the later parts use the earlier ones.

## Set up on your computer

1. Install **Python 3.10 or newer** from [python.org](https://www.python.org/downloads/). Check it in a terminal: `python --version` (Mac/Linux: `python3 --version`; use `python3` and `pip3` wherever this file says `python` and `pip`).
2. Get the code: **Download code** on the page, unzip it, and open a terminal in the `ccaf-live-domain1` folder (Windows 11: right-click the folder and choose **Open in Terminal**).
3. Optional, so the packages stay inside this project: `python -m venv .venv`, then `.venv\Scripts\activate` (Windows; if PowerShell says that running scripts is disabled, type `cmd` first) or `source .venv/bin/activate` (Mac/Linux).
4. `pip install -r requirements.txt` installs `anthropic` (the Claude API, for `--live`) and `claude-agent-sdk` (the Claude Agent SDK, for `python -m subagents.sdk_team --live`, `python -m hooks.sdk_desk --live` and `python -m sessions.sdk_sessions --live`). The scripted runs need neither.
5. Run the first program with scripted replies (no key, no cost, the same output every time): `python -m loop.agent_loop`. The table under "How it works" has the command of every program.
6. Run the tests: `python -m unittest` (offline, no key).
7. With real Claude: copy `.env.example` to `.env` (Windows: `copy .env.example .env`, Mac/Linux: `cp .env.example .env`), paste your key after `ANTHROPIC_API_KEY=`, then `python -m loop.agent_loop --live`. `CLAUDE_MODEL` in `.env` picks the model.
8. Optional, to open the project in Claude Code: install it with `curl -fsSL https://claude.ai/install.sh | bash` (Mac/Linux) or `irm https://claude.ai/install.ps1 | iex` (Windows PowerShell) ([setup](https://code.claude.com/docs/en/setup)), then run `claude` in this folder.

## Project structure

New to Python? `READING_PYTHON.md` explains the shortcuts this code uses, such as a for loop in brackets, each with a real line.

```text
ccaf-live-domain1/
├── .claude/
│   └── settings.json         Claude Code: tests and scripted runs don't ask; no Read of .env
├── backend/                  the insurer's pretend systems, shared by every program
│   ├── store.py              customers, policies, claims, funds; what the desks pay and file
│   ├── accounts.py           who may write, earlier payments, new damage, an account's bookings
│   ├── audit_files.py        documents of two claims, payouts of two months
│   ├── claim_folder.py       five documents of one claim, and the newer versions that replace them
│   ├── raw_systems.py        three systems, each with its own dates and status codes
│   ├── risk_files.py         clauses, buildings, shops, and an incident archive that can time out
│   └── README.md
├── coordinator/              Task 1.2: a coordinator and three subagents rate a claim's risk
│   ├── risk_desk.py          the program: judge the claim, then start only who is needed
│   ├── team.py               the three subagents, and the run that keeps each one apart
│   ├── brief.py              what a subagent is told: this claim only; what a report was made from
│   ├── old_desk.py           the desk before, with its mistakes
│   └── README.md
├── decomposition/            Task 1.6: how a big job is split
│   ├── audit_desk.py         the program: two questions pick the shape of each job
│   ├── file_review.py        the chain: a call per document, then one across
│   ├── open_question.py      the plan that a finding can change
│   ├── old_desk.py           the desk before, with its two mistakes
│   └── README.md
├── course/                   the course lectures' samples, one folder per course module
├── demo/                     scripted Claude, so everything runs without a key
│   ├── claims_desk.py        a scripted Claude that decides from the tool results
│   ├── claim_days.py         a scripted Claude that knows only what its conversation holds
│   ├── risk_queue.py         four claims; a scripted coordinator and its three subagents
│   ├── approval_request.py   one claim to approve; a scripted coordinator and its four subagents
│   ├── customer_emails.py    three emails, and a scripted Claude that makes two mistakes
│   ├── audit_jobs.py         a scripted Claude that skims long requests
│   ├── payout_queue.py       a scripted Claude that misreads dates and pays any amount
│   └── README.md
├── hooks/                    Task 1.5: hooks before and after the payout desk's tools
│   ├── payout_desk.py        the program: the list of five hooks, and one claim from start to end
│   ├── run_hooks.py          runs the hooks around call_tool, as the Agent SDK does
│   ├── desk_format.py        PostToolUse: dates and codes of three systems into one format
│   ├── payout_rules.py       PreToolUse: the $2,500 cap; PostToolUse: poor reasons to a list
│   ├── old_hooks.py          the desk before: four versions, each with one mistake
│   ├── sdk_desk.py           the same hooks in the Claude Agent SDK
│   └── README.md
├── loop/                     Task 1.1: the agent loop
│   ├── agent_loop.py         the program: stop_reason decides if the loop goes on
│   ├── old_loops.py          four earlier loops, each with one mistake
│   ├── prompts.py            the system prompt: the goal, and no order of steps
│   └── README.md
├── sessions/                 Task 1.7: one claim over several days
│   ├── long_claim.py         the program: check what was replaced, then resume, start fresh or fork
│   ├── way_on.py             the choice between the four ways to go on
│   ├── saved_sessions.py     a conversation as saved text, with the version of each document
│   ├── summary.py            the first message of a fresh session
│   ├── old_desk.py           the desk before: three versions, each with one mistake
│   ├── sdk_sessions.py       the same in the Claude Agent SDK
│   └── README.md
├── subagents/                Task 1.3: how subagents are defined, started and told what they need
│   ├── approval_note.py      the program: three researchers in one reply, then a writer
│   ├── definitions.py        description, prompt and tools of the four subagents
│   ├── findings.py           claim, source and date as fields, and the checks on the way
│   ├── old_team.py           the first three versions, each with one mistake
│   ├── sdk_team.py           the same team in the Claude Agent SDK
│   └── README.md
├── tests/
│   ├── test_loop.py          the rules of Task 1.1
│   ├── test_coordinator.py   the rules of Task 1.2
│   ├── test_subagents.py     the rules of Task 1.3
│   ├── test_workflow.py      the rules of Task 1.4
│   ├── test_hooks.py         the rules of Task 1.5
│   ├── test_decomposition.py the rules of Task 1.6
│   ├── test_sessions.py      the rules of Task 1.7
│   └── README.md
├── tools/                    the tools Claude can call, shared by the programs
│   ├── claim_tools.py        six tools; their descriptions say when each one fits
│   ├── risk_tools.py         the coordinator's three tools and the subagents' four
│   ├── note_tools.py         the Agent tool, read_shop and file_note
│   ├── email_tools.py        the email desk's seven tools
│   ├── payout_tools.py       the payout desk's five tools
│   ├── audit_tools.py        the audit desk's three tools for an open question
│   ├── folder_tools.py       the long claim's three tools
│   └── README.md
├── workflow/                 Task 1.4: steps that open one after the other, then pay or hand over
│   ├── email_desk.py         the program: one email with three concerns, from start to end
│   ├── gate.py               no call runs before the steps it needs are done
│   ├── concerns.py           the list of concerns, one shared record, one plan, the $500 limit
│   ├── handover.py           the note for a person: fixed fields, and none may be empty
│   ├── old_desk.py           the desk before: three versions, each with one mistake
│   └── README.md
├── .env.example              copy to .env and paste your key (only for --live)
├── .gitignore                keeps .env out of git
├── CLAUDE.md                 Claude Code reads it first: how to run, test and extend
├── claude_env.py             scripted replies or real Claude (--live); reads .env
├── explain.py                prints the # lines above each step of a run
├── READING_PYTHON.md         how to read the Python here
├── requirements.txt          the two packages for --live
└── README.md                 this file
```

## How it works

```
the desk: "New claim CL-301. Decide where it goes."
   |
   v
loop/agent_loop.py  -- the whole history -->  Claude
   ^                                            |
   |                                            |-- stop_reason = tool_use --> tools/claim_tools.py -> backend/store.py
   +---------- the reply and its results -------|                                  (Claude picked the tool)
                                                |
                                                |-- stop_reason = end_turn --> the answer
                                                |-- anything else -----------> unfinished: a person gets the claim
```

Most of the desk runs on this loop: other tools, another prompt, and a check around `call_tool` where one is needed. A new claim
goes through it (1.1). Subagents rate the risk of a claim (1.2) and write the note for the person who approves it (1.3). Later
customers write that they were paid too little (1.4), or want back what they have paid the shop themselves (1.5). Big files and
open questions go to the audit desk (1.6), and a claim that takes days keeps its conversation until the next morning (1.7).

| Task | Folder | Program | Command |
| --- | --- | --- | --- |
| 1.1 Agentic loops | `loop/` | `agent_loop.py`: stop_reason ends the run | `python -m loop.agent_loop` |
| 1.2 Coordinator and subagents | `coordinator/` | `risk_desk.py`: judge the claim, then choose the subagents | `python -m coordinator.risk_desk` |
| 1.3 Subagent invocation and context | `subagents/` | `approval_note.py`: each subagent knows only its prompt | `python -m subagents.approval_note` |
| 1.4 Enforcement and handoff | `workflow/` | `email_desk.py`: no payment until every check is done | `python -m workflow.email_desk` |
| 1.5 Agent SDK hooks | `hooks/` | `payout_desk.py`: repair what comes back, stop what goes out | `python -m hooks.payout_desk` |
| 1.6 Task decomposition | `decomposition/` | `audit_desk.py`: a chain for known steps, a changing plan for an open question | `python -m decomposition.audit_desk` |
| 1.7 Sessions: resume and fork | `sessions/` | `long_claim.py`: resume, start fresh or fork, by what has changed | `python -m sessions.long_claim` |

**Remember:** Claude decides what to do next. The code decides what is allowed to happen and when the run is over.

## Open it in Claude Code

- `CLAUDE.md` loads at the start of every session: how to run and test, and where a change belongs.
- `.claude/settings.json` lets Claude Code run the tests and the scripted programs without asking, and denies reading `.env`. Its `ask` rule makes a `--live` run ask you every time, because it costs money.
