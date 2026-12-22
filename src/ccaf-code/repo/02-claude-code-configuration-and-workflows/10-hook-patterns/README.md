# 10-hook-patterns · Topic 2.10

- `hook_patterns.py` (topic file): five handlers in one script, picked by the first argument.
- `settings.json`: how each handler is registered (copy it into `.claude/settings.json`).

| Handler | Event | Pattern |
| --- | --- | --- |
| `audit` | PostToolUse, every tool, `"async": true` | Logging: one JSON line per tool call |
| `format` | PostToolUse on `Edit\|Write` | Automation: format the edited file |
| `context` | SessionStart | Automation: inject branch and open TODOs into context (stdout) |
| `prompt-check` | UserPromptSubmit | Safety net: block prompts that contain secrets |
| `tests` | Stop | Safety net: block the stop while tests fail (exit 2) |

`settings.json`, explained:

- `"matcher": "Edit|Write"` limits `format` to file edits; `audit` has no matcher, so it
  runs after every tool.
- `"async": true` on `audit` means Claude Code does not wait for it: logging never slows
  the session down. Never make a blocking guard async.
- Stop and UserPromptSubmit take no matcher.

Offline demo: `python3 hook_patterns.py --demo`
