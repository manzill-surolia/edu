---
# /my-analysis: Nadia thinks an idea through before she shows anybody.
#   - A personal command: ~/.claude/commands/my-analysis.md on her laptop.
#   - She can type it in every project. Git never sees it, so nobody
#     else has it, and she can change it every day.
#   - If the team wants it, it moves to .claude/commands/ in the project.
#   - She types /my-analysis gift cards at the checkout.
#     $ARGUMENTS is the idea.
description: Think an idea through with me. Three ways to do it and what speaks against each. No code.
argument-hint: "[idea]"
---

Think this idea through with me: $ARGUMENTS

Name three ways to do it. For each one, say in two lines what it costs us and what speaks against it.
Then ask me the one question whose answer would decide between them.

Don't write code and don't change a file.
