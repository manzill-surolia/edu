# core2 · The code that gets explored

CORE2 is the bank's made-up core system, here only the part that keeps standing orders. Nothing in this project runs on it. It is what
the explorers of Task 5.4 read, and what `replay()` in `backend/core2_copy.py` runs at the end to see who is right.

| Folder | What it holds |
| --- | --- |
| `desks/` | Where an order comes from: `phone.py`, `branch.py`, `app.py` |
| `orders/` | `intake.py` takes every new order in. `checks.py`, `limits.py`, `double.py` and `match_key.py` decide about it, `store.py` keeps it, and `runs.py` says when it pays |
| `letters/` | `confirm.py` writes the letter for a new order |
| `migrations/` | Nine numbered changes of the saved orders, from September 2025 to March 2026. `runner.py` runs each one once |

The explorers get a copy without this file. Why did CORE2 accept SO-15 although SO-14 is the same? Look for it yourself before you run the
program. It is not one mistake, but three steps that fit together badly.

**Remember:** the check is there, and it runs. In old code the cause is often in the data, and the data were changed by a migration.
