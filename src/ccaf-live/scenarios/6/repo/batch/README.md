# batch · Many documents overnight, at half the price

| File | What it does |
| --- | --- |
| `nightly.py` | Sends a batch, reads the results by `custom_id`, builds the next batch from the failures, then hands every record to `review/routing.py` |
| `failures.py` | Why a request failed, and the change that fixes it |
| `split.py` | Splits a document that is too long, and joins the records of its pages again |

| | Ordinary call | Batch |
| --- | --- | --- |
| Price | full | 50% less |
| Answer | in seconds | often minutes, at most 24 hours, no latency SLA |
| Good for | someone is waiting | a night's invoices, a weekly report |
| Your own tools in the middle | yes | no: that is a new request |

A batch replaces only the first extraction. The checks, the retries, the routing and the ledger are the ones every other document gets.

**Remember:** match by `custom_id`, never by position, and send again only what failed.
