---
# /analyze-codebase: maps the code in a subagent, brings back a summary.
#   - Type /analyze-codebase, or /analyze-codebase loans for one area.
#   - Claude can start it too, for a question about how the code is built.
#   - name is what you type after the /; the folder's name works as well.
#   - agent picks who does the work. Explore is built into Claude Code:
#     it searches and reads, and has no tool to edit files.
#   - It starts without your conversation and without CLAUDE.md,
#     so the text below has to say everything.
name: analyze-codebase
description: Map the codebase with its entry points, folders and duplicated code. Use it before a bigger change.
argument-hint: "[area]"
# Step 7: Use the context: fork frontmatter option for running skills in an isolated sub-agent context.
#
#   Mapping the loans code takes many searches and reads; with context: fork they happen in a second conversation that starts without Dana's messages, so none of them lands in hers.
#
#   Good practice: add context: fork, and agent: Explore for read-only tools, to the frontmatter of an exploring skill, and write everything it needs in the skill's text.
#   Bad practice: forking a skill whose text says 'as discussed above': the subagent never saw your conversation, so it starts without whatever the text leaves out.
#
#   Claude Code starts that subagent when somebody types /analyze-codebase, and the check does the same: run_skill(client, skill, typed, conversation) reads this field.
# context: fork gives the skill a conversation of its own, with the text below as its first message.
context: fork
# agent: Explore picks the built-in subagent that searches and reads, and has no tool to edit files.
agent: Explore
---
Analyse the code in `src/`. Area to look at first: $ARGUMENTS
If no area is named there, look at all of it.

1. List every `.ts` and `.tsx` file. Find the entry points: files that start something and that no other file imports.
2. Search for the imports. Which file uses which?
3. Search for code that is written more than once, and for the same thing done in different ways.
4. Read the files that you say something about. Change nothing.

Whoever asked sees only your last message, never what you searched or read. Reply with this JSON and nothing else.
Give at most five findings, the most important first. Name only files that you have read.

{
  "entry_points": ["path"],
  "total_files": the number of .ts and .tsx files in src/,
  "directories": {"path/": "what it holds"},
  "key_findings": [
    {"finding": "one sentence", "files": ["path"], "action": "what to do", "severity": "HIGH, MEDIUM or LOW"}
  ]
}
