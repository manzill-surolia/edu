# demo · What people type, and a scripted Claude

| File | Used by |
| --- | --- |
| `loans_session.py` | `checks/team_commands.py` and the tests |

It holds the words that people type after a command, Dana's two earlier messages, and one list of replies. The scripted
subagent calls Glob, Grep and Read on the real `src/`. Its summary takes the number of files and the three copies of the
member look-up from what those tools returned. The same replies are used with and without the fork, so the only
difference is where the reading lands. With `--live`, `claude_env.get_client()` ignores the replies and returns the real
client.

**Remember:** scripted replies prove what the code does. They say nothing about how well Claude analyses a codebase.
