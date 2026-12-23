# tests · One file per exam page

| File | Exam page | The rule it holds |
| --- | --- | --- |
| `test_team_memory.py` | E2.1 | Every standard and team command reaches all three people; a personal line or command reaches one; `.env` and commits are guarded |
| `test_rule_loading.py` | E2.2 | Each file gets exactly its rules; a rule without `paths` is there from the start |
| `test_skill_isolation.py` | E2.3 | Only the command and the answer come back; the edit is blocked; reading needs no `allowed-tools` |
| `test_server_scopes.py` | E2.4 | Both servers for Alice, one for Carla; no secret in the shared file |
| `test_plan_or_direct.py` | E2.5 | One file goes direct; planning changes no file |

```bash
python -m unittest
```

| Tests | Language | They test | Run |
| --- | --- | --- | --- |
| `tests/test_*.py` | Python | The Claude Code setup | `python -m unittest` |
| `src/**/*.test.ts` | TypeScript | The booking app | `npm test` |

**Remember:** the rule `**/*.test.*` looks at a file's name. It loads for `nights.test.ts`, not for a file in here.
