# 09-hooks · Topic 2.9

```
.claude/
  settings.json      registers the hook: event PreToolUse, matcher "Bash|Edit|Write"
  hooks/guard.py     topic file: reads the event JSON on stdin, exits 0 or 2
```

`.claude/settings.json`, explained (JSON cannot hold comments):

```
"hooks": {
  "PreToolUse": [                          event: before a tool runs
    {
      "matcher": "Bash|Edit|Write",        regex on the tool name
      "hooks": [
        { "type": "command",
          "command": "python3 \"$CLAUDE_PROJECT_DIR/.claude/hooks/guard.py\"",
          "timeout": 10 }                  seconds; the hook is killed after that
      ]
    }
  ]
}
```

`$CLAUDE_PROJECT_DIR` is set by Claude Code to the project root, so the path works
whatever the current directory is.

Try it offline:

```bash
python3 .claude/hooks/guard.py --demo
echo '{"hook_event_name":"PreToolUse","tool_name":"Bash","tool_input":{"command":"rm -rf /"}}' | python3 .claude/hooks/guard.py; echo "exit=$?"
```
