---
# /scan-and-draw: Ines's own version of the team's /codebase-scan.
#   - Personal skill customization: personal variants live in
#     ~/.claude/skills/, here ~/.claude/skills/scan-and-draw/SKILL.md.
#   - She wants a drawing, the team wants JSON, so hers has its own name.
#     Named codebase-scan, it would replace the team's, for her only.
#   - She types /scan-and-draw src/api.
#   - context: fork and agent: Explore as in the team's skill: the files
#     stay out of her conversation; only the drawing comes back.
name: scan-and-draw
description: Draw which folders of the code import from each other, as a Mermaid diagram.
argument-hint: "[folder]"
context: fork
agent: Explore
---

Draw how the code in `$ARGUMENTS` hangs together. If no folder is named there, answer only: "Name a folder".

Read the import lines of all code files in the folder and below it. Answer with one Mermaid `graph LR` and nothing else:
one box per folder, one arrow from the folder that imports to the folder it imports from.
