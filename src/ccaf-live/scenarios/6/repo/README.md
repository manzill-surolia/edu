# Scenario 6: Structured Data Extraction

Turns supplier invoices and purchase receipts into records an accounts payable ledger can use: extract with a JSON schema, check the result, retry what a retry can fix, and send the doubtful ones to a person.

| Folder | What it does | Exam page |
| --- | --- | --- |
| `schemas/` | The record's fields, and the strict tools built from them | S6.1, S6.2 |
| `extraction/` | The call to Claude, the gaps, the few-shot examples | S6.1, S6.2, S6.3 |
| `validation/` | Checks in code, and a retry that sends the errors back | S6.4 |
| `batch/` | The night run: `custom_id`, and a new batch for failures only | S6.5 |
| `review/` | The whole path of a document; thresholds, and who looks at what | S6.6 |
| `downstream/` | The ledger, which never posts the same invoice twice | S6.6 |
| `evals/` | The right answers a person wrote, and the score per field | S6.3 |
| `documents/` | The unstructured source documents, as text files (invented) | |
| `demo/` | Scripted Claude replies, so everything runs without a key | |
| `tests/` | One test file per exam page: `python -m unittest` | |

```
                documents/inbox/*.txt
                 |                 |
   one document now               many, overnight, at half the price
   extraction/extract.py          batch/nightly.py
                 |                 |
                 +--------+--------+   both send the same request,
                          |            with the tools from schemas/
                          v
              validation/rules.py      do the sums, amounts and dates hold?
              validation/retry.py      a second look can fix it: send the errors back
                          |
                          v
              review/routing.py        no errors left, and sure enough
                 |                 |   for this type and field?
                 | yes             | no
                 v                 v
   downstream/ledger.py           a person; what they find belongs
                                  in review/review_log.csv
```

Every document takes this one path: `process()` in `review/routing.py`. A night's batch only brings the first record. `python -m review.routing` takes a few documents the whole way, `python -m batch.nightly` a night's worth. The other programs show one part each, with the same request, schema, checks and documents.

**Remember:** the schema gets the shape right, code checks the values, and a person takes what neither can settle.

## Run it

```bash
python -m pip install jsonschema
python -m extraction.extract
```

That uses scripted replies: no key, no cost, the same output every time. The other pages: `extraction.missing_values`, `extraction.few_shot`, `validation.retry`, `batch.nightly`, `review.routing`. Only `extraction.missing_values` and the tests need `jsonschema`; the others run on plain Python.

## Run it with real Claude

1. `pip install -r requirements.txt`
2. Copy `.env.example` to `.env` (Windows: `copy .env.example .env`, Mac/Linux: `cp .env.example .env`)
3. Open `.env` and paste your key after `ANTHROPIC_API_KEY=`
4. `python -m extraction.extract --live`

`batch.nightly --live` sends a real batch and waits for it, then up to two more for the failures. Each one often takes minutes, and at most 24 hours. A record that fails a check is then retried with an ordinary call.

If you already use the `ant` CLI, `ant auth login` works instead of steps 2 and 3 ([quickstart](https://platform.claude.com/docs/en/cli-sdks-libraries/cli/quickstart)).

## Open it in Claude Code

| File | What Claude Code does with it |
| --- | --- |
| `CLAUDE.md` | Reads it at the start of every session: how to run, test and extend this project |
| `.claude/settings.json` | Lets the tests run without asking, and blocks reading `.env` and changing a source document |
