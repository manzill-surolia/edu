---
name: map-legacy
description: Map how a legacy module works before someone changes it. Use for questions about code under legacy/.
argument-hint: "[folder]"
# Step 4: allowed-tools only skips the permission question for these commands. disallowed-tools is the lock: this
# skill explains, so it can't edit. Bash isn't locked, but it still goes through your permission rules.
allowed-tools: Bash(git log *)
disallowed-tools: Edit Write NotebookEdit
# Step 5: A subagent gets the text below as its whole prompt, reads the files in its own context, and only its
# answer comes back. It can't see your conversation, so the text must stand alone.
context: fork
---
Map the module in $ARGUMENTS. You start without the conversation, so everything you need is in this text.

1. Find the entry points: what do other folders import from it?
2. Follow the data from each entry point to where it is stored or sent.
3. Use `git log` on the files that look odd. The reason is often in a commit message.

Answer in at most 12 lines: entry points, data flow, then the traps for someone who changes it. Name file and
function for each point. Don't paste code.
