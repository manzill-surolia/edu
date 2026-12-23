# demo · Scripted Claude, so everything runs without a key

| File | Used by | What goes wrong in it, on purpose |
| --- | --- | --- |
| `pipeline_replies.py` | `coordinator/pipeline.py` | One search hangs, and two studies disagree |
| `delegate_replies.py` | `coordinator/delegate.py`, `agent_sdk.py` | A synthesis brief that says "the findings above" |
| `parallel_replies.py` | `coordinator/parallel.py` | Nothing: one team, two ways to call it, made-up seconds |
| `findings_replies.py` | `findings/attribution.py` | A made-up excerpt, and a draft that loses a source |
| `timeout_replies.py` | `errors/coverage.py` | The second web search hangs |
| `conflict_replies.py` | `synthesis/conflicts.py` | Two studies disagree, and a draft picks one of them |
| `shared.py` | The files above: findings and texts they share | |
| `checks.py` | All of them: prints the `PASS` and `FAIL` lines | |

Each file has a sample question and the replies a scripted Claude gives, in the shape of the SDK's response objects. With `--live`, `claude_env.get_client()` ignores the replies and returns the real client.

**Remember:** scripted replies prove what the code does. They say nothing about how well Claude does.
