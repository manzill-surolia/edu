# src/api · The shop's API

| File | What it does |
| --- | --- |
| `handlers/create_order.py` | Saves an order, charges the customer, and says so when the bank doesn't answer |
| `handlers/test_create_order.py` | Its tests, with pytest: `python -m pytest src/api` |
| `webhooks/stock.py` | The warehouse says how many copies of a book it has |
| `clients/payments.py` | The payment provider. The number of the order keeps a repeated call from charging twice |
| `refunds/check.py` | Is a request for a refund right? It has three bugs on purpose: `REFUND_BUGS` in `backend/store.py` |
| `refunds/test_check.py` | Its tests as they are today. None of them has a null, a time or a tax, so they pass |
| `middleware/error_reply.py` | What every error says: `kind`, `tried`, `next_step` |
| `requirements.txt` | The packages of the API and its tests |

## One rule instead of three CLAUDE.md files

The folders `handlers/`, `clients/` and `middleware/` had a CLAUDE.md each, with a part of the API's standards. `webhooks/` and
`refunds/` came later and had none. Now one rule, `.claude/rules/api-handlers.md`, holds for all of them: a path-specific rule
beats subdirectory CLAUDE.md files when the same standards must reach files in many folders, new ones too.

**Remember:** a new folder below `src/api/` gets the standards on the day it is made. Nobody has to copy anything.
