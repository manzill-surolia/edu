# hooks · Rules that hold on every write

| File | Exam page | What it does |
| --- | --- | --- |
| `write_guard.py` | S4.6 | Before a write: is it a new file in `shop/`? After it: is the new file up to standard? |
| `house_rules.py` | S4.6 | The team's rules for a new module: docstring, type hints, no import of the old names |

| Hook | When it runs | What it can do |
| --- | --- | --- |
| PreToolUse | Before the tool | Refuse the call, with a reason Claude reads |
| PostToolUse | After the tool | Change the result, or send Claude something to fix. Too late to refuse |

`agent/boilerplate.py` ties both to `Write|Edit`. They are Agent SDK hooks: Python functions the program passes in. Claude Code can run the same kind of check as a command, set up in `.claude/settings.json`.

**Remember:** protect a file before the write, check its quality after it.
