# demo · A stand-in for Claude, so the project runs without a key

| File | Used by |
| --- | --- |
| `scripted_claude.py` | `agent/explore.py` and the tests |

It is a function, not a list of replies: it gets each request the code sends and answers by three rules.

| What it finds in the request | What it picks |
| --- | --- |
| The question has "use" or "used", and a description starts with "Use it to find where a name is USED" | That tool |
| The question has "defined", and a description says so | That tool |
| Anything else: a question about a text, or no description that says what it is for | `grep_files`: the case study's mistake, made on purpose |

When the result is back, it answers with the number of places in it, right or wrong. With `--live`,
`claude_env.get_client()` ignores it and returns the real client.

**Remember:** this is not how Claude chooses. It shows that the words the code sends change the pick, and what a wrong pick brings back.
