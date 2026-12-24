---
# /commit-message: writes the message for the change you have staged.
#   - Type /commit-message, or /commit-message LIB-42 to name a ticket.
#   - It prints the message and commits nothing.
#   - The ! line runs git diff before Claude sees the text,
#     and its output takes the line's place.
#   - allowed-tools approves git diff ahead of time:
#     a ! line that isn't allowed can stop the whole command.
#   - arguments names the first word, so $ticket is LIB-42.
#     With no word typed, a name becomes empty.
#   - disable-model-invocation: only you can start this one, never Claude.
description: Write the commit message for the staged change
argument-hint: "[ticket]"
arguments: [ticket]
disable-model-invocation: true
allowed-tools: Bash(git diff *)
---
The staged change:

!`git diff --cached`

Ticket: $ticket

Write the commit message for this change. If nothing is staged, say so and stop.

- First line: what the change does, in at most 60 characters. Put the ticket in front if there is one.
- Then one empty line and at most three lines that say why.

Print the message only. Don't commit.
