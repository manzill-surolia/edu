# demo · Scripted Claude, so the project runs without a key

| File | Used by |
| --- | --- |
| `scripted_claude.py` | `calibration/report.py` and the tests |
| `replies_with_examples.jsonl` | `scripted_claude.py`: 50 answers written by hand, one per labelled vehicle claim |

The stand-in looks at the prompt that the code sent:

| The prompt has | It answers with |
| --- | --- |
| examples | `replies_with_examples.jsonl`: 48 of 50 right, the nulls with a low confidence |
| no examples | The old record from `claims/labelled.jsonl`: 39 of 50 right |

Try it: `python -m calibration.report --no-examples`. Without examples the 39 stay 39, and vehicle claims get no threshold.

With `--live`, `claude_env.get_client()` ignores the stand-in and returns the real client.

**Remember:** these answers are an assumption. They show what the code does with better records, not that examples help.
