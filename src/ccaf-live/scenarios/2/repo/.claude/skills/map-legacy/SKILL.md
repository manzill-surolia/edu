---
# S2.3 · Slash commands and forked skills
# /map-legacy: map how a module in legacy/ works before anyone changes it; legacy/CLAUDE.md asks for it.
# Type /map-legacy legacy/ ($ARGUMENTS is the folder). Claude can start it too, for a question about code in
# legacy/, because the description says so. The answer: entry points, data flow and traps, in 12 lines or fewer.
# name is what you type after /; argument-hint shows "[folder]" while you type.
name: map-legacy
description: Map how a legacy module works before someone changes it. Use for questions about code under legacy/.
argument-hint: "[folder]"
# Step 7: disallowed-tools is the lock: this skill explains, so it can't edit. Bash isn't locked, so a shell
# command still goes through your permission rules (git log is read-only and runs without asking).
disallowed-tools: Edit Write NotebookEdit
# Step 8: A subagent gets the text below as its task (with its own system prompt and the CLAUDE.md files, but not
# your conversation), reads the files in its own context, and only its answer comes back. The text must stand alone.
context: fork
---
Map the module in $ARGUMENTS. You start without the conversation, so everything you need is in this text.

1. Find the entry points: what do other folders import from it?
2. Follow the data from each entry point to where it is stored or sent.
3. Use `git log` on the files that look odd. The reason is often in a commit message.

Answer in at most 12 lines: entry points, data flow, then the traps for someone who changes it. Name file and
function for each point. Don't paste code.
