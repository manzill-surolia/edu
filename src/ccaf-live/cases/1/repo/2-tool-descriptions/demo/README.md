# demo · A stand-in for Claude, so the project runs without a key

| File | Used by |
| --- | --- |
| `scripted_claude.py` | `evals/compare.py` and the tests |

It is a function, not a list of replies: it gets each request the code sends and answers by these rules.

| What it finds in the request | What it picks |
| --- | --- |
| The descriptions don't name each other | The history, always: the case study's mistake, acted out |
| They do, and the message has an order number | `lookup_order` |
| They do, no number and no list asked for, and the prompt says "call no tool" | No tool: it asks |
| Anything else | The history |

With `--live`, `claude_env.get_client()` ignores it and returns the real client.

**Remember:** this is not how Claude chooses. It shows that the words the code sends change the pick, and what a wrong pick costs.
