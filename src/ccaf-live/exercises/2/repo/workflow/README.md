# workflow · Plan first, or start directly?

| File | Exam page | What it does |
| --- | --- | --- |
| `plan_or_direct.py` | E2.5 | Picks a mode for three tickets, then does each one both ways and compares |

| Ticket | Files | Valid approaches | Mode |
| --- | --- | --- | --- |
| PW-31, a bug fix | 1 | 1 | Direct |
| PW-32, a library migration | 4 | 1 | Plan |
| PW-33, a new feature | not known yet | 2 | Plan |

In Claude Code, `Shift+Tab` changes the mode during a session, and `claude --permission-mode plan` starts in plan mode.

**Remember:** many files or several valid approaches: plan. One small, clear change: just do it.
