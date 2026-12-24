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
# Step 1: Set allowed-tools restrictions on the project-scoped skill in .claude/skills/: allow the tests, disallow every edit.
#
#   /impact only reports, so it must never change a file, even when Claude thinks an edit would help. In older docs allowed-tools alone limited a skill; today it only pre-approves, so what may run without asking you and what is blocked are two fields.
#
#   Good practice: block the tools a skill must never use with disallowed-tools; allowed-tools only lets the tools it lists run without asking you.
#   Bad practice: trusting allowed-tools, or a 'Do not change any file' line, to stop edits: neither blocks a tool, so a report-only skill can still edit files.
#
#   So allowed-tools names the test run, disallowed-tools names the three tools that edit, and reading and searching the project need neither; checks/skill_isolation.py decides each call with permission(tool, call, skill).
# allowed-tools: the test run, Bash(npx vitest run *), runs without asking you; it pre-approves, and blocks nothing.
allowed-tools: Bash(npx vitest run *)
# disallowed-tools: Edit, Write and NotebookEdit can't run while the skill works, so the report changes no file.
disallowed-tools: Edit Write NotebookEdit
---

Find everything in this project that a change to `$ARGUMENTS` would affect.

1. Search `src/` and `package.json` for `$ARGUMENTS`.
2. Read each file that uses it. Note how it is used, not only that it is imported.
3. Do not change any file. You are reporting, not fixing.

Reply with at most five lines: one line per file (path, then how it uses `$ARGUMENTS`), then one line naming the
riskiest file and why. Leave out the search output.
