# Scenario 6: Structured Data Extraction

Turns supplier invoices and purchase receipts into records an accounts payable ledger can use: extract with a JSON
schema, check the result, retry what a retry can fix, and send the rest to a person.

| Page | What it shows |
| --- | --- |
| `01_tool_with_schema.py` | S6.1 The record as a tool's input, and `tool_choice` |
| `02_missing_values.py` | S6.2 Null, `other` and `unclear` |
| `03_few_shot.py` | S6.3 One example per document format, scored field by field |
| `04_validate_retry.py` | S6.4 Validate and retry, and when a retry can't help |
| `05_batch.py` | S6.5 Batch API: `custom_id`, resubmit failures only |
| `06_review_routing.py` | S6.6 Confidence thresholds, human review, posting to the ledger |

Helper files:

- `documents.py`: the sample documents and the right answers a person wrote for them. All invented.
- `extractor.py`: the shared tool, request and reply check that pages 2 to 6 use.
- `scripted_batches.py`: stands in for the Batch API when page 5 runs without `--live`.
- `review_log.csv`: invented results of earlier human checks, used by page 6 to set its thresholds.
- `claude_env.py`: reads your `.env` and switches between scripted and real Claude.

## Run it

```bash
python -m pip install jsonschema
python 01_tool_with_schema.py
```

That uses scripted replies: no key, no cost, the same output every time. Only page 2 needs `jsonschema`; the
others run on plain Python.

## Run it with real Claude

1. `pip install -r requirements.txt`
2. Copy `.env.example` to `.env` (Windows: `copy .env.example .env`, Mac/Linux: `cp .env.example .env`)
3. Open `.env` and paste your key after `ANTHROPIC_API_KEY=`
4. `python 01_tool_with_schema.py --live`

Page 5 with `--live` sends a real batch and waits for it, then up to two more for the failures. Each one often takes
minutes, and at most 24 hours.

If you already use the `ant` CLI, `ant auth login` works instead of steps 2 and 3
([quickstart](https://platform.claude.com/docs/en/cli-sdks-libraries/cli/quickstart)).
