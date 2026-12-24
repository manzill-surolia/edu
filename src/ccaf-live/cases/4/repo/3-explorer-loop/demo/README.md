# demo · Scripted Claude, so the project runs without a key

| File | Used by |
| --- | --- |
| `scripted_claude.py` | `agent/explorer.py` and the tests |

`claude(wording)` plays one exploration of six rounds of tool calls, and then writes its answer from the results it was really sent.

| Wording | What differs |
| --- | --- |
| `"early word"` | "Summary so far" stands beside three file requests in round 4 |
| `"no word"` | The word "summary" never comes |
| `"cut off"` | The answer stops in the middle, with `max_tokens` |

After its answer it can only be told to go on. Then it searches for the same again, in slightly different words.
`never_ends` asks for one more search in every round, to show the safety net. With `--live`, `claude_env.get_client()`
ignores all of them and returns the real client.

**Remember:** scripted replies prove what the loops do. They say nothing about how Claude words its replies.
