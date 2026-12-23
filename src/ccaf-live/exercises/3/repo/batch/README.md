# batch · 100 papers for half the price, within the deadline

| File | Exam page | What it does |
| --- | --- | --- |
| `pipeline.py` | E3.4 | Runs the rounds: submit, sort, resubmit only the failures |
| `submit.py` | E3.4 | Builds each request with the few-shot examples of E3.3. Sends them as a batch, or one by one when time is short |
| `failures.py` | E3.4 | Picks the fix for each failure; splits a long paper and merges its parts |
| `deadline.py` | E3.4 | The SLA in hours, how often to submit, and which API the retries still have time for |

| Result | What the pipeline does |
| --- | --- |
| `succeeded` with a record | Stores it under its `custom_id` |
| A record that breaks a rule of `validation/rules.py` | Gives the paper to a person |
| `succeeded`, but text instead of a tool call | Sends the same request again |
| `succeeded`, but cut off by `max_tokens` | Sends it again with more room |
| `errored`: the document is too long | Splits it, and sends the parts |
| `errored`: a server error, or `expired` | Sends the same request again |
| `errored`: another bad request | Gives it to a person: it would fail the same way again |
| `succeeded` with a refusal, or `canceled` | Gives it to a person |

Only the scripted run splits papers: its stand-in in `demo/batch_replies.py` rejects the two long papers as if they were over the context window. Real Claude reads them whole.

```
how often:  30 h SLA - 24 h batch = submit at least every 6 h. Here: every 4 h
worst case: 4 h waiting for the next batch + 24 h batch = 28 h of a 30 h SLA
            -> 2 h left, too short for another batch: retries use the Messages API
```

**Remember:** plan with 24 hours, not with the usual hour.
