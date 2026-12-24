---
# /codebase-scan: what is in a folder, and who imports what.
#   - A team skill: /codebase-scan src/api. $ARGUMENTS is the folder.
#   - Claude can start it too, when a request fits the description.
#   - It reads every code file of the folder; you need only the answer.
#   - agent: Explore is the built-in search subagent: no Edit, no Write,
#     and no CLAUDE.md files. A scan needs none of them.
name: codebase-scan
description: Map a folder of the code. Its modules, what each one offers, who imports what. Use before a change that touches many files.
argument-hint: "[folder]"

#   Good practice: give a reading-heavy skill context: fork, and put all it needs in its text: a subagent reads in its own context and only its answer comes back.

#   Bad practice: leaving the fork off, or assuming the fork sees your chat: without it the reading fills your context; with it, the skill knows only its own text.

# Step 6:

context: fork
# agent: Explore is the built-in search subagent: it reads and searches, with no Edit and no Write.
agent: Explore
---

Map the code in `$ARGUMENTS`.

If no folder is named there, answer only: "Name a folder, for example /codebase-scan src/api".

1. List the code files in the folder and in all folders below it.
2. Read each one. Note what it defines and what it imports from this repository.
3. Look for circles: A imports B, and B imports A, also over several modules.

A module is a folder. Answer with one JSON object in this form and nothing else. Name the real classes and functions,
and leave out the text of the files:

{"modules": [{"name": "src/api/clients", "files": ["payments.py"], "exports": ["PaymentClient"], "imports_from": []}], "circles": [], "file_count": 1, "summary": "One paragraph for somebody who will change this code."}
