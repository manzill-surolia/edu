# tests · One file per exam page

| File | The rule it holds |
| --- | --- |
| `test_what_loads.py` | A teammate never gets a standard from `~/.claude/`; only a `CLAUDE.md` loses its comments; every file the instructions name exists |
| `test_path_rules.py` | The test rules follow the file type; a rule without `paths` loads every time |
| `test_commands_and_skills.py` | `$0` is the first word; a sub-folder adds a prefix; a personal command reaches only its owner; the mapping skill is forked and can't edit |
| `test_plan_or_direct.py` | One file with open decisions still gets a plan |
| `test_iterate.py` | Every failure goes back with input, result and expected value |
| `test_long_sessions.py` | Notes keep the exact facts; few changed files: resume and name them; each fork gets its own worktree |

```bash
python -m unittest
```

These tests check the Claude Code setup and the programs around it. The app's own tests are the `*.test.ts` files in `src/`.
