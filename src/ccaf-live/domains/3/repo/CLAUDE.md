<!--
Domain 3 · The project's memory for Claude Code: the shop and the programs of this folder
What it is for: Claude Code reads this file at the start of every session in this folder. It holds what somebody needs who
works on this repository: the commands, and where a change belongs. The standards for the shop's code are in
.claude/CLAUDE.md, which loads too. (A project needs only one of the two files. The course shows both places.)
Parts: how to run and test, the rules that hold in every program, where a new part goes.
-->
# Quillgate Books: the repository

An online bookshop (`src/`), the machines it runs on (`infra/`) and the team's Claude Code set-up. One Python program per task folder shows what that set-up does.

- Run a program with `python -m folder.module`, for example `python -m memory.who_gets_what`. Run `python -m unittest`
  before you finish a change. The API's own tests: `python -m pytest src/api`. The web pages: `npm test`.
- **The programs read the real files.** What `.claude/`, `docs/` and the CLAUDE.md files say is what a run shows. Don't copy
  their text into a program.
- **One model of Claude Code:** `claude_code/`. Import `Session` from `claude_code/session.py` and the readers from
  `claude_code/files.py`; don't write another one. It does what the docs say and nothing we only suppose.
- **A standard is written once**, in the place that everybody who needs it gets: for every file in `.claude/CLAUDE.md` or a page
  it imports, for one kind of file in `.claude/rules/` with `paths`, for one folder in that folder's CLAUDE.md. Never in a home
  folder. Add it to `STANDARDS` in `backend/store.py` too, so that the tests look for it.
- **A job is a command or a skill, not a standard.** The team's are in `.claude/commands/` and `.claude/skills/`. A skill that reads
  many files gets `context: fork`. A tool that a skill must not use goes into `disallowed-tools`, not into its text. No `$` in a
  !-line: what somebody types must not become a part of a shell command.
- **The pipeline** (`ci/`, `.github/workflows/`): a `claude -p` command is in a workflow and in `ci/claude_cli.py`. Change both; a test
  compares them. What a run has to know goes into its request (`ci/request.py`), a standard into CLAUDE.md or a rule. A step has the key or
  GitHub's token, never both. In the review, the scripts of `ci/` run in `$RUNNER_TEMP`, away from the pull request's files. No script reads
  a result before `data_of()` in `ci/result.py`.
- Tool calls of a run work on the copy of `src/` in memory (`claude_code/tools.py`), never on the files.
- A new rule, import or CLAUDE.md that loads for a file in `docs/onboarding.md` gets its line there. The tests compare.
- **A new rule** needs `paths`. Check the pattern with a file that it has to reach and one that it must not: `EXPECTED` in
  `tests/test_rules.py`. Give the rule its place in `FIRST_TRIES` in `demo/moving_day.py`. Never import a rule with `@`.
- **Tickets** are in `TICKETS` in `backend/store.py`. A ticket says where to look and what is undecided, never how to start: `choose()` in
  `planning/start_a_ticket.py` works that out. A ticket for the shop's code starts there.
- **What new code has to do** is in `refine/cases.py` and `refine/billing-examples.md`, and the team decides it. Never change a case so that
  code passes. Check with `python -m refine.check slug` (or `record`, `refund`, `stock`).
- The problems in `src/` that a ticket or `REFUND_BUGS` in `backend/store.py` names, and those in `demo/payment_pull_request.py`, are there
  on purpose. Don't repair them unless you are asked to: the runs need them.
- `memory/old_setup.py`, `commands/old_setup.py`, `rules/old_setup.py` and `ci/old_jobs.py` are wrong on purpose; never use or repair them.
- `src/api/` and `src/database/` have no `__init__.py`: they belong to the shop, and `unittest` must not collect its pytest files.
- Imports of `anthropic` and `subprocess` stay inside the `--live` path, so that a scripted run needs no key and starts nothing. The one
  package a scripted run may need is `jsonschema`, and only `claude_code/print_mode.py` imports it.
- Never read or print `.env`.
