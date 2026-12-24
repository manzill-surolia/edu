---
# Drafts one more Depot module and its command from the team's template.
# It is how the team uses Claude Code to automate repetitive tasks.
# A project skill: Claude Code loads it from .claude/skills/. Call it as:
#   /new-module shop/return_labels.py "price_line(weight, zone)"
#     "the price line for a RETURN parcel" return-label
# Its parts:
#   - $ARGUMENTS below becomes the words typed after the command.
#   - argument-hint shows which words to type.
#   - description tells Claude when to use it without the command.
#   - The tail command runs before Claude sees the text. It puts in only
#     the last two lines of templates/new_module.md, so the template's
#     note never reaches Claude.
#   - allowed-tools approves that one command; any other stops the skill.
# Points 1-3 fill in those two lines and answer with the code as text:
#   - The deny rule Edit(./legacy/**) in .claude/settings.json keeps
#     Edit and Write out of legacy/.
#   - Point 3 asks for the rules of hooks/house_rules.py, but no hook
#     checks them in Claude Code: the hooks run only around
#     agent/boilerplate.py.
name: new-module
description: Draft one more Depot module and its command from the team's template. Use when someone asks for a module like the ones in shop/.
argument-hint: "[module] [function] [purpose] [command]"
allowed-tools: Bash(tail -n 2 "${CLAUDE_PROJECT_DIR}/templates/new_module.md")
---
Fill in the blanks of the team's template (`templates/new_module.md`):
!`tail -n 2 "${CLAUDE_PROJECT_DIR}/templates/new_module.md"`
The words for the blanks: $ARGUMENTS

1. If the words name no pattern, take the module in `legacy/depot/shop/` that is most like it. Ask for any other
   blank you can't fill in.
2. Do what the filled-in text says. Its paths are inside `legacy/depot/`, which nobody changes in this project, so
   answer with the new file and the new lines for `run.py` instead of writing them.
3. Keep to the rules in `hooks/house_rules.py`: a docstring, type hints, nothing from `shop.compat`.
