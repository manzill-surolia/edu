# extraction · One request for one claim

| File | Exam page | What it does |
| --- | --- | --- |
| `request.py` | C6.4 | The strict tool `extract_claim`, the prompt, and the request for a text, a scan or a part |

| Field | Example | When it is null |
| --- | --- | --- |
| `policy_number` | `PC-11872` | The document or this part doesn't name it |
| `loss_date` | `2026-03-05` | No date is given |
| `amount_claimed` | `6240.0` | No amount is claimed |
| `loss_type` | `storm` | The document or this part doesn't say what happened |

The Messages API takes the request as it is. A batch takes the same request with a `custom_id` beside it:

```
Messages API   {"model": ..., "max_tokens": ..., "tools": ..., "messages": ...}
batch          {"custom_id": "CLM-4101", "params": {the same request}}
```

**Remember:** the path changes the price and the waiting time. It doesn't change the request.
