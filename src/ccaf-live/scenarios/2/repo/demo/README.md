# demo · Sample data and scripted Claude

| File | Used by |
| --- | --- |
| `config_session.py` | The three programs in `checks/`: who starts Claude Code, which files get opened, what is typed after each command |
| `draft-rules/jobs.md` | `checks/path_rules.py`: a rule with a field that Claude Code ignores |
| `tickets.json` | `workflow/plan_or_direct.py`: four tickets |
| `weight_replies.py` | `workflow/iterate.py`: the task, our answers, and Claude's scripted replies |
| `refund_session.py` | `workflow/long_sessions.py`: a sample report and a sample `/compact` summary |

With `--live`, `claude_env.get_client()` ignores the scripted replies and returns the real client.

**Remember:** scripted replies prove what the code does. They say nothing about how well Claude does.
