# demo · Scripted Claude, so the project runs without a key

| File | Used by |
| --- | --- |
| `two_issues.py` | `agent/conversation.py` and the tests |

It holds John's three messages and one list of replies for both runs, with and without the case facts. The two recaps
are vague on purpose, as in the case study. The last reply is a function that reads the request: it can name the amount,
the status and the references only when the code really sent them. With `--live`, `claude_env.get_client()` ignores the
replies and returns the real client.

**Remember:** scripted replies prove what the code sends and checks. They say nothing about how often Claude loses a value.
