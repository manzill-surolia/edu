# downstream · The system that uses the records

| File | What it does |
| --- | --- |
| `ledger.py` | Posts a record under a key made from vendor and document number |

The ledger is held in memory. A real project would call its accounting system here and send the same key along, so that a repeated email or a restarted job can't pay an invoice twice.

**Remember:** a downstream system needs one fixed shape, honest nulls, and a post that is safe to repeat.
