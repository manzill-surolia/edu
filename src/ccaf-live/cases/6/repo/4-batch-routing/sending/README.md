# sending · Two ways to send the same requests

| File | Exam page | What it does |
| --- | --- | --- |
| `send.py` | C6.4 | `send_now()` for the Messages API, `send_batch()` for the Message Batches API, and the check of the ids before anything is sent |

| | `send_now()` | `send_batch()` |
| --- | --- | --- |
| Price | full | half, for input and output |
| Answer | in seconds | often within an hour, 24 hours at most, nothing sooner promised |
| A request fails | the SDK raises an error | the result says `errored`, `expired` or `canceled` |
| Paid for | answered requests | answered requests |
| Limits | 128 MB for a request | 100,000 requests or 256 MB for a batch |

Both return `{custom_id: result}` in the same shape, so the recovery is written once.

A batch checks its requests while it works, not when you send it. A mistake in all of them shows only when the batch has
ended. Here the same-day claims go first, with the same request, so such a mistake shows within seconds.

**Remember:** `ended` means that every request is finished. It doesn't mean that every request worked.
