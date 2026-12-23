---
name: new-module
description: Write one more Depot module and its command from the team's template. Use when someone asks for a module like the ones in shop/.
argument-hint: "[module] [purpose] [command]"
---
Fill in the blanks of `templates/new_module.md` from this request: $ARGUMENTS

1. If the request names no pattern, take the module in `legacy/depot/shop/` that is most like it. Ask for any other
   blank you can't fill in.
2. Do what the filled-in text says. Its paths are inside `legacy/depot/`, which nobody changes in this project, so
   answer with the new file and the new lines for `run.py` instead of writing them.
3. Keep to the rules in `hooks/house_rules.py`: a docstring, type hints, nothing from `shop.compat`.
