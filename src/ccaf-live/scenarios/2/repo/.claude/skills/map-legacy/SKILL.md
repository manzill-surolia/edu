---
# /map-legacy: map how a module in legacy/ works before anyone changes
#   it; legacy/CLAUDE.md asks for it.
# Call: /map-legacy legacy/ ($ARGUMENTS is the folder). Claude can start
#   it too, for a question about code in legacy/: the description says so.
# The answer: entry points, data flow and traps, in 12 lines or fewer.
# name is what you type after /; argument-hint shows "[folder]".
name: map-legacy
description: Map how a legacy module works before someone changes it. Use for questions about code under legacy/.
argument-hint: "[folder]"
# Step 7: Restrict tool access during skill execution: disallowed-tools locks out the edit tools.
#
#   /map-legacy only explains the old feed, so it must never edit legacy/feed.js, even when Claude spots a bug on the way. disallowed-tools is the lock: Claude Code denies Edit, Write and NotebookEdit while the skill runs. Bash isn't locked, so a shell command such as git log follows your permission rules.
#
#   Good practice: lock the edit tools out of any skill that should only read, because Claude may fix a bug it spots on the way even when asked only to explain.
#   Bad practice: giving a mapping skill the edit tools: asked only to explain old code, Claude may "helpfully" change a file nobody meant to touch.
#
#   So disallowed-tools names the three edit tools; checks/commands_and_skills.py answers "blocked" for every call they cover, with may_use(skill, call).
# Edit, Write and NotebookEdit are blocked while /map-legacy runs; tool_list(value) reads the three names from this line.
disallowed-tools: Edit Write NotebookEdit
# Step 8: Run the skill with context: fork, preventing skill outputs from polluting the main conversation.
#
#   To map the feed, the skill reads the 4 .js files of the old feed in legacy/, code that Priya doesn't need in her conversation. With context: fork a subagent does that reading in its own context, and only its short answer comes back. The subagent never sees her conversation, so the text below must say everything it needs.
#
#   Good practice: run skills that read a lot with context: fork, and write the skill text so it stands alone, because the forked subagent does not see your conversation.
#   Bad practice: running a heavy-reading skill inline: every file it reads lands in your conversation and stays there, all for a 12-line answer.
#
#   So the frontmatter says context: fork and the text stands alone; the run compares the tokens your conversation gets with and without the fork, with tokens(text).
# fork: a subagent takes the text below as its task, with its own system prompt and the CLAUDE.md files, but not your conversation.
context: fork
---
Map the module in $ARGUMENTS. You start without the conversation, so everything you need is in this text.

1. Find the entry points: what do other folders import from it?
2. Follow the data from each entry point to where it is stored or sent.
3. Use `git log` on the files that look odd. The reason is often in a commit message.

Answer in at most 12 lines: entry points, data flow, then the traps for someone who changes it. Name file and
function for each point. Don't paste code.
