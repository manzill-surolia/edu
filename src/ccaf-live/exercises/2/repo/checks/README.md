# checks · Does each part of the setup do what it should?

| File | Exam page | What it verifies |
| --- | --- | --- |
| `team_memory.py` | E2.1 | The team's standards and commands reach Alice, Ben and Carla; a deny rule and a hook enforce the rest |
| `rule_loading.py` | E2.2 | A rule loads for matching files, and for no others |
| `skill_isolation.py` | E2.3 | `/impact` leaves only its answer in the main conversation and can't edit |
| `server_scopes.py` | E2.4 | The team's server and a personal one are there at once, and no secret is committed |
| `team.py` | | Who is on the team, where the files are, how to read a rule's or skill's settings |
| `stand_in.py` | | Scripted runs: a loop and four file tools that work on a copy of the app in memory |
| `claude_code.py` | | `--live`: starts real Claude Code on a throwaway copy, with a pretend home folder |
| `log_instructions.py` | | The hook that tells the `--live` checks which files Claude Code loaded, and why |

```
without --live   the files in this project -> what Claude Code's documented rules make of them -> PASS / FAIL
with --live      a copy of the project     -> real Claude Code, watched by a hook             -> PASS / FAIL
```

**Remember:** test a setup as the person who has nothing but the repository. Your own machine hides what is missing.
