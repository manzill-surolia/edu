# Case studies 2: Code Generation with Claude Code

Scenario 2's case studies, each as a project of its own that you can run. Every project starts from the problem the case study describes and fixes it, in the team's Claude Code setup or in code.

## Set up on your computer

1. Install **Python 3.10 or newer** from [python.org](https://www.python.org/downloads/). Check it in a terminal: `python --version` (Mac/Linux: `python3 --version`; use `python3` and `pip3` wherever this file says `python` and `pip`).
2. Get the code: **Download code** on the page, and unzip it. You get the folder `ccaf-live-case-studies2` with one folder per case study.
3. Open a terminal in a case study's folder, for example `ccaf-live-case-studies2/1-claude-md-hierarchy` (Windows 11: right-click the folder and choose **Open in Terminal**). Each one has its own README with the same steps.
4. Optional, so the packages stay inside the project: `python -m venv .venv`, then `.venv\Scripts\activate` (Windows; if PowerShell says that running scripts is disabled, type `cmd` first) or `source .venv/bin/activate` (Mac/Linux).
5. `pip install -r requirements.txt` installs what that project needs for real Claude. The offline runs need no packages, except case study 5's, which needs `jsonschema` from that list.
6. Run the project (no key, no cost): the command is in the table below (leave out its `cd` when your terminal is in that folder already). Then its tests: `python -m unittest`.
7. With real Claude, in a project whose README has a `--live` command: in the project's folder copy `.env.example` to `.env` (Windows: `copy .env.example .env`, Mac/Linux: `cp .env.example .env`), paste your key after `ANTHROPIC_API_KEY=`, and add `--live` to the command. Case study 1 never calls Claude. Case study 5 starts the `claude` command, so it needs Claude Code installed too.

## Project structure

```text
ccaf-live-case-studies2/
├── 1-claude-md-hierarchy/                Case study 1: standards for the whole team
│   ├── .claude/
│   │   ├── rules/
│   │   │   ├── testing.md          C2.1  test standards, by file name
│   │   │   └── api-conventions.md  C2.1  API standards, for src/api/
│   │   ├── CLAUDE.md               C2.1  the project level: loads for everybody
│   │   └── settings.json                 Claude Code settings
│   ├── audit/
│   │   ├── who_gets_it.py          C2.1  python -m audit.who_gets_it
│   │   ├── memory_loader.py        C2.1  what loads on one machine
│   │   └── standards.py            C2.1  who gets each standard
│   ├── machines/                         pretend home folders of the team
│   │   └── lead-before/
│   │       └── .claude/
│   │           └── CLAUDE.md       C2.1  the mistake: team standards in here
│   ├── src/                              a small part of the team's app
│   │   └── reports/
│   │       └── CLAUDE.md           C2.1  the folder level: for one folder
│   ├── demo/                             a ticket, and a shortcut that is no fix
│   ├── tests/                            python -m unittest
│   └── README.md                         set up, structure, how it works
├── 2-team-commands/                      Case study 2: commands and a skill for the team
│   ├── .claude/
│   │   ├── commands/
│   │   │   ├── review.md           C2.2  /review: the team's code review
│   │   │   ├── commit-message.md   C2.2  /commit-message: only a person starts it
│   │   │   └── test/
│   │   │       └── missing.md      C2.2  /test:missing: the folder is a prefix
│   │   ├── rules/                        the standards that /review brings along
│   │   ├── skills/
│   │   │   └── analyze-codebase/
│   │   │       └── SKILL.md        C2.2  /analyze-codebase: runs in a subagent
│   │   └── settings.json                 Claude Code settings
│   ├── checks/
│   │   ├── team_commands.py        C2.2  python -m checks.team_commands
│   │   ├── discovery.py            C2.2  which file runs for a name
│   │   ├── typed_text.py           C2.2  what the typed words become
│   │   └── forked_skill.py         C2.2  the skill with and without a fork
│   ├── laptops/                          pretend home folders of the team
│   │   └── dana/
│   │       └── .claude/
│   │           └── commands/
│   │               └── review.md   C2.2  the mistake: a team command in here
│   ├── src/                              the loan desk app, with faults to find
│   ├── demo/                             what people type, scripted replies
│   ├── tests/                            python -m unittest
│   ├── CLAUDE.md                   C2.2  where the next command goes
│   └── README.md                         set up, structure, how it works
├── 3-plan-mode/                          Case study 3: a plan before 47 files change
│   ├── choose/
│   │   ├── survey.py               C2.3  counts files, finds shared parts
│   │   └── mode.py                 C2.3  plan mode or direct execution
│   ├── session/
│   │   ├── migrate.py              C2.3  python -m session.migrate
│   │   ├── loop.py                 C2.3  plan mode blocks a Write
│   │   └── claude_code.py          C2.3  Claude Code's own plan mode
│   ├── checks/
│   │   ├── plan_check.py           C2.3  finds the holes in a plan
│   │   └── contract.py             C2.3  the 12 routes before and after a phase
│   ├── plans/
│   │   └── express-to-fastify.md   C2.3  the approved plan
│   ├── src/                              the shop on Express, with its own tests
│   ├── demo/                             requests, scripted replies, two plans
│   ├── tests/                            python -m unittest
│   ├── .claude/                          Claude Code settings
│   ├── CLAUDE.md                   C2.3  when to plan first
│   └── README.md                         set up, structure, how it works
├── 4-example-driven/                     Case study 4: examples, then the failing case
│   ├── refine/
│   │   ├── loop.py                 C2.4  python -m refine.loop
│   │   └── messages.py             C2.4  the examples and the failing case
│   ├── examples/
│   │   └── cases.json              C2.4  what should come out: 4 cases
│   ├── checks/
│   │   ├── run_code.py             C2.4  runs a version on every case
│   │   └── requirements.py         C2.4  a soft look, without examples
│   ├── signup/
│   │   └── import_forms.py         C2.4  the function on the club's forms
│   ├── demo/                             scripted replies, four versions
│   ├── tests/                            python -m unittest
│   ├── .claude/                          Claude Code settings
│   ├── CLAUDE.md                   C2.4  the cases decide
│   └── README.md                         set up, structure, how it works
├── 5-ci-findings/                        Case study 5: review findings as data, in CI
│   ├── ci/
│   │   ├── review_pr.py            C2.5  python -m ci.review_pr
│   │   ├── claude_cli.py           C2.5  the claude -p command
│   │   ├── read_result.py          C2.5  did the run finish, is the review valid
│   │   ├── diff_lines.py           C2.5  numbers the lines of the diff
│   │   ├── post_comments.py        C2.5  one comment per issue, and a summary
│   │   └── github_api.py           C2.5  the GitHub calls, and a pretend GitHub
│   ├── .claude/
│   │   ├── schemas/
│   │   │   └── pr-review-schema.json  C2.5  file, line, severity for every issue
│   │   ├── CLAUDE.md               C2.5  what each level means, what to report
│   │   └── settings.json                 Claude Code settings
│   ├── .github/
│   │   └── workflows/
│   │       └── pr-review.yml       C2.5  the review job on GitHub
│   ├── pull_request/                     the diff that Claude reviews
│   ├── src/                              the app under review, with faults to find
│   ├── demo/                             scripted results of claude -p
│   ├── tests/                            python -m unittest
│   └── README.md                         set up, structure, how it works
└── README.md                             this file
```

## The case studies

| Case study | The problem | The fix | Run |
| --- | --- | --- | --- |
| 1 · CLAUDE.md Configuration Hierarchy Issue | The lead's coding standards are in `~/.claude/CLAUDE.md`, so 1 of 8 people has them | The standards in git: `.claude/CLAUDE.md`, path rules and a folder's `CLAUDE.md` | `cd 1-claude-md-hierarchy` then `python -m audit.who_gets_it` |
| 2 · Custom Slash Commands & Skills Configuration | Dana's `/review` is in `~/.claude/commands/`, so 1 of 4 people has it; a skill fills the conversation with all it reads | `/review` in the project's `.claude/commands/`, and a skill with `context: fork` | `cd 2-team-commands` then `python -m checks.team_commands` |
| 3 · Plan Mode vs Direct Execution Decision | A move from Express to Fastify touches 47 files, and nobody has decided how. One file edited at once answers errors in its own way | Measure, plan in plan mode, check and review the plan, then edit phase by phase | `cd 3-plan-mode` then `python -m session.migrate` |
| 4 · Iterative Refinement with Test-Driven Iteration | One sentence asks for three things. Each "please fix it" repairs one and breaks another | Three examples in the request, four cases for every version, and the failing case back to Claude | `cd 4-example-driven` then `python -m refine.loop` |
| 5 · CI/CD Integration with Structured Output | The review in CI is one long comment: no line, no severity, nothing a script can use | `claude -p` with a JSON schema, and a script that posts each issue on its line | `cd 5-ci-findings` then `python -m ci.review_pr` |

**Remember:** each folder is a complete project. Open its README first.
