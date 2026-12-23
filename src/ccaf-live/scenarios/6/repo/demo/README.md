# demo · Scripted Claude, so everything runs without a key

| File | Used by |
| --- | --- |
| `extract_replies.py` | `extraction/extract.py` |
| `missing_replies.py` | `extraction/missing_values.py` |
| `few_shot_replies.py` | `extraction/few_shot.py` |
| `retry_replies.py` | `validation/retry.py` |
| `batch_results.py` | `batch/nightly.py`: scripted results, a stand-in for the Batch API, and the reply to one retry |
| `review_replies.py` | `review/routing.py` |
| `records.py` | The files above: turns a record into a scripted reply |

Each file also names the documents its program reads. Most replies start from the right answer in `evals/labels.json`, with a mistake put in by hand where the page needs one. With `--live`, `claude_env.get_client()` ignores the replies and returns the real client.

**Remember:** scripted replies prove what the code does. They say nothing about how well Claude does.
