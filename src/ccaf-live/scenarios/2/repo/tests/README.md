# tests · One file per exam page

| File | Exam page | The rule it holds |
| --- | --- | --- |
| `test_what_loads.py` | S2.1 | A teammate never gets a standard from `~/.claude/`; every file the instructions name exists |
| `test_path_rules.py` | S2.2 | The test rules follow the file type; a rule without `paths` loads every time |
| `test_commands_and_skills.py` | S2.3 | The mapping skill is forked and can't edit; only you can start a release |
| `test_plan_or_direct.py` | S2.4 | One file with open decisions still gets a plan |
| `test_iterate.py` | S2.5 | Every failure goes back with input, result and expected value |
| `test_long_sessions.py` | S2.6 | Notes keep the exact facts; few changed files: resume and name them |

```bash
python -m unittest
```

These tests check the Claude Code setup and the programs around it. The app's own tests are the `*.test.ts` files in `src/`.
