---
# The team's impact report, run in a context of its own.
#   - Call it: /impact <function or library>, e.g. /impact moment.
#     Claude may also use it when the `description` fits the task.
#   - $ARGUMENTS in the text below is what you typed after /impact.
#   - `context: fork` with `agent: general-purpose`: a fresh subagent
#     gets CLAUDE.md and this text, not your conversation.
#   - Only its final answer comes back.
name: impact
description: List every place that uses a function or library and what a change to it would affect. Use before changing shared code.
argument-hint: "[function or library name]"
context: fork
agent: general-purpose
# Step 1: Pre-approve the test run; block Edit, Write and NotebookEdit.
#   Why: the report must never change a file.
#   - allowed-tools saves a question: these run without asking you.
#   - disallowed-tools blocks: these can't run while the skill works.
#   - Read, Grep, Glob and grep need neither in the project folder.
allowed-tools: Bash(npx vitest run *)
disallowed-tools: Edit Write NotebookEdit
---

Find everything in this project that a change to `$ARGUMENTS` would affect.

1. Search `src/` and `package.json` for `$ARGUMENTS`.
2. Read each file that uses it. Note how it is used, not only that it is imported.
3. Do not change any file. You are reporting, not fixing.

Reply with at most five lines: one line per file (path, then how it uses `$ARGUMENTS`), then one line naming the
riskiest file and why. Leave out the search output.
