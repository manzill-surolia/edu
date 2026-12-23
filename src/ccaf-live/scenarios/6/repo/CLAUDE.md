# Structured data extraction

Turns purchase documents (`documents/inbox/`) into checked records for the accounts payable ledger.

- Run any part with `python -m folder.module`, for example `python -m extraction.extract`. Without `--live` it uses scripted replies.
- Run the tests with `python -m unittest` before you finish a change.
- A new field goes in `schemas/fields.py`, then in `evals/labels.json` and `extraction/examples.py`. If a document may not have it, allow null.
- Every document takes one path, `process()` in `review/routing.py`. Never post a record that went around it.
- What code can check exactly (sums, dates, amounts) belongs in `validation/rules.py`, not in the prompt.
- Never change a document in `documents/inbox/` to make a test pass.
- Never read or print `.env`.
