# demo · Scripted Claude, so everything runs without a key

| File | Used by |
| --- | --- |
| `extract_replies.py` | `extraction/extract.py` |
| `retry_replies.py` | `validation/retry.py`, with the broken draft it starts from |
| `few_shot_replies.py` | `extraction/few_shot.py` |
| `batch_replies.py` | `batch/pipeline.py`: a stand-in for the batch endpoint, with a simulated clock |
| `review_replies.py` | `review/routing.py` |
| `checks.py` | Every step: prints its `PASS` and `FAIL` lines |

The replies have the shape of the SDK's response objects. Some contain planted mistakes, so that there is something to catch. With `--live`, `claude_env.get_client()` ignores them and returns the real client.

**Remember:** scripted replies prove what the code does. They say nothing about how well Claude does.
