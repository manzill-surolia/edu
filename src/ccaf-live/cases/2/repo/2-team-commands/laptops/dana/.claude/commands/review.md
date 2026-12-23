---
# C2.2 · Dana's first /review, saved in her home folder: this is the mistake
# It stands in for ~/.claude/commands/review.md on Dana's laptop. She can type /review in every project she opens,
# and nobody else has it: git shares only what is inside the repository.
# The fix is .claude/commands/review.md in the project. When Dana keeps this copy too, it still wins on her laptop.
# Claude Code doesn't read `name` in a command file. The command is called review because the file is review.md.
name: /review
description: Run a code review on the files I name
argument-hint: "[files]"
---
Review these files: $ARGUMENTS

List bugs and security problems with the line number and a fix. Leave out style.
