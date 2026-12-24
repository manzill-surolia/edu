---
# C4.1 · The /explore command: everything about one name in the Teamcal code
# What it is for: one question that needs all three search tools. Claude Code loads it from .claude/skills/explore/.
# Call it with a name, for example:  /explore UserService   or   /explore move_event
# $ARGUMENTS in the text becomes the words after the command; argument-hint shows what to type; description tells
# Claude when to use it without the command. The text names no tool on purpose: the tools' descriptions say which one
# fits each part (mcp_server/tool_descriptions.py), so that rule stands in one place only.
name: explore
description: Explain one class, function, constant or module of the Teamcal code. Use when someone asks what a name is and who depends on it.
argument-hint: "[name]"
---
Explore the name $ARGUMENTS in the Teamcal code. Answer in three short parts, with file and line for every place:

1. Where it is defined, and as what.
2. Every place in the code that uses it, and how.
3. Where people only write about it: comments, messages, settings files. Leave out the places of parts 1 and 2.

For each part take the search tool whose description fits it. Open a file only when a line is not enough.
