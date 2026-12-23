# Exercise 3: Build a Structured Data Extraction Pipeline

A pipeline that turns short research papers into study records: title, study type, publication month, sample size,
funder, DOI and cited works. Each step is one page and adds to the one before. All papers are invented.

| Page | What it shows |
| --- | --- |
| `step1_extract.py` | E3.1 The extraction tool: nullable fields, `other` + detail, a check for invented values |
| `step2_validate_retry.py` | E3.2 Validate, retry with the document, the failed answer and the error, and stop when the value is absent |
| `step3_few_shot.py` | E3.3 Two examples that cover four paper formats, scored with and without them |
| `step4_batch.py` | E3.4 100 papers in one batch, failures resubmitted by `custom_id`, time checked against an SLA |
| `step5_review.py` | E3.5 Confidence per field, thresholds set from labelled papers, the rest to human review |

Helper files: `papers.py` holds the papers for steps 1 to 3 with their correct records. `corpus.py` makes the 100 papers
for steps 4 and 5. `claude_env.py` reads your key and switches between scripted and real Claude.

## Run it

```bash
pip install jsonschema
python step1_extract.py
```

That uses scripted replies: no key, no cost, the same output every time. The scripted replies test the code. They say
nothing about how well Claude reads papers: use `--live` for that.

## Run it with real Claude

1. `pip install -r requirements.txt`
2. Copy `.env.example` to `.env` (Windows: `copy .env.example .env`, Mac/Linux: `cp .env.example .env`)
3. Open `.env` and paste your key after `ANTHROPIC_API_KEY=`
4. `python step1_extract.py --live`

If you already use the `ant` CLI, `ant auth login` works instead of steps 2 and 3
([quickstart](https://platform.claude.com/docs/en/cli-sdks-libraries/cli/quickstart)).

Number of calls with `--live`: step 1 makes 3, step 2 about 4, step 3 makes 8 and step 5 makes 40. Step 4 sends a real
batch of 10 papers (`--all` sends all 100), which can take up to 24 hours.
