---
# D3.2 · /scan-and-draw: Ines's own version of the team's /codebase-scan
# A personal skill: ~/.claude/skills/scan-and-draw/SKILL.md on Ines's laptop. She wants a
# drawing, the team wants JSON. So hers has a name of its own. With the name codebase-scan it
# would replace the team's skill, for her and only for her.
# She types /scan-and-draw src/api. context: fork and agent: Explore are as in the team's skill:
# the files stay out of her conversation, and only the drawing comes back.
name: scan-and-draw
description: Draw which folders of the code import from each other, as a Mermaid diagram.
argument-hint: "[folder]"
context: fork
agent: Explore
---

Draw how the code in `$ARGUMENTS` hangs together. If no folder is named there, answer only: "Name a folder".

Read the import lines of all code files in the folder and below it. Answer with one Mermaid `graph LR` and nothing else:
one box per folder, one arrow from the folder that imports to the folder it imports from.
