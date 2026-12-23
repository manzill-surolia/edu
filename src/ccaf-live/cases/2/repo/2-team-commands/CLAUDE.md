<!--
C2.2 · The project's memory for Claude Code: where a command belongs, for whoever adds the next one
What it is for: Claude Code reads this file at the start of every session in this folder. It is guidance for a change to
the commands or to the model in checks/. It lists no command: Claude Code finds those by their place in .claude/.
The parts: how to run and test, where a new command goes, and what the model has to follow.
-->
# Loan desk: the team's commands

A library's loan desk app in `src/`, the team's commands and skill in `.claude/`, and a check in Python of who gets them.

- Run the check with `python -m checks.team_commands` and test with `python -m unittest` before you finish a change.
- **Where a command goes:** for the team in `.claude/commands/` or `.claude/skills/`; for one person in their own
  `~/.claude/`. Never list a command here.
- Every `.md` file in `.claude/commands/` becomes a command, a README too. Keep notes out of that folder.
- Comments in a command go between the `---` lines, because everything below them is sent to Claude.
- A skill with `context: fork` starts without the conversation. Its text has to say everything the task needs.
- `checks/` follows https://code.claude.com/docs/en/skills. Read that page before you change what a function answers.
- The faults in `src/` are there on purpose, so that the commands find something. Don't fix them.
- Never read or print `.env`.
