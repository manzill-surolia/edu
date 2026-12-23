---
name: impact
description: List every place that uses a function or library and what a change to it would affect. Use before changing shared code.
argument-hint: "[function or library name]"
context: fork
agent: general-purpose
# Step 1: Two lists with two meanings. The first saves a question: these tools run without asking you.
# The second blocks: these tools can't run at all while the skill works.
allowed-tools: Read Grep Glob Bash(grep *)
disallowed-tools: Edit Write NotebookEdit
---

Find everything in this project that a change to `$ARGUMENTS` would affect.

1. Search `src/` and `package.json` for `$ARGUMENTS`.
2. Read each file that uses it. Note how it is used, not only that it is imported.
3. Do not change any file. You are reporting, not fixing.

Reply with at most five lines: one line per file (path, then how it uses `$ARGUMENTS`), then one line naming the
riskiest file and why. Leave out the search output.
