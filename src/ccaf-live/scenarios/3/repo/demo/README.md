# demo · Scripted Claude, so everything runs without a key

| File | Used by |
| --- | --- |
| `budget_question.py` | `coordinator/loop.py` |
| `narrow_plan.py` | `coordinator/decompose.py` |
| `copied_number.py` | `tools/scoped.py` |
| `two_studies.py` | `provenance/claims.py` |
| `search_outage.py` | `tools/errors.py` |
| `lost_connection.py` | `coordinator/pipeline.py` |
| `terminal.py` | Prints long lines wrapped |

The files hold sample questions and the replies a scripted Claude gives, in the shape of the SDK's response objects. With `--live`, `claude_env.get_client()` ignores the replies and returns the real client.

**Remember:** scripted replies prove what the code does. They say nothing about how well Claude does.
