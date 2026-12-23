# Exercise 3: Build a Structured Data Extraction Pipeline

A pipeline that turns short research papers into study records: title, study type, publication month, sample size, funder, DOI and cited works. Each step of the exercise adds a part. All papers are invented.

| Folder | What it does | Exam page |
| --- | --- | --- |
| `schemas/` | The extraction tool: which fields may be null, and a version with confidence scores | E3.1, E3.5 |
| `extraction/` | One paper to one record, the check against the text, the few-shot examples | E3.1, E3.3 |
| `validation/` | The rules a record must pass, and the retry that knows when to stop | E3.2 |
| `batch/` | 100 papers in one batch: failures by `custom_id`, and the deadline | E3.4 |
| `review/` | Which values a person checks, set from accuracy on labelled papers | E3.5 |
| `papers/` | The papers as text files with their correct records, and the generator for 100 more | |
| `demo/` | Scripted Claude replies, so everything runs without a key | |
| `tests/` | One test file per exam page: `python -m unittest` | |

```
one paper  -> extraction/extract.py -> record -> validation/rules.py
                                                   |            |
                                              rule broken    all fine -> accepted
                                                   |
                       validation/retry.py: send document + answer + error
                                 |                        |
                         fixed -> accepted      still null -> a person

100 papers -> batch/pipeline.py: the request of E3.3, one custom_id for each paper
              -> only the failures go again
              -> a record that breaks a rule of validation/rules.py goes to a person

new values -> review/routing.py: sure enough for this document type and field?
              -> accepted, or a person checks the value
```

The steps build on each other. The batch sends the prompt with the few-shot examples from `extraction/few_shot.py`. Each record that comes back must pass the rules in `validation/rules.py`, or a person gets the paper.

**Remember:** the schema makes the answer's shape right. A check against the paper catches invented values. Only labelled papers show how often the values are right.

## Run it

```bash
pip install jsonschema
python -m extraction.extract
```

That uses scripted replies: no key, no cost, the same output every time. The other pages: `validation.retry`, `extraction.few_shot`, `batch.pipeline`, `review.routing`. Each ends with `PASS` or `FAIL` lines for what the exercise asks you to verify. The scripted replies test the code. They say nothing about how well Claude reads papers: use `--live` for that.

## Run it with real Claude

1. `pip install -r requirements.txt`
2. Copy `.env.example` to `.env` (Windows: `copy .env.example .env`, Mac/Linux: `cp .env.example .env`)
3. Open `.env` and paste your key after `ANTHROPIC_API_KEY=`
4. `python -m extraction.extract --live`

If you already use the `ant` CLI, `ant auth login` works instead of steps 2 and 3 ([quickstart](https://platform.claude.com/docs/en/cli-sdks-libraries/cli/quickstart)).

| With `--live` | Calls to Claude |
| --- | --- |
| `extraction.extract` | 3 |
| `validation.retry` | About 4 |
| `extraction.few_shot` | 8 |
| `batch.pipeline` | A real batch of 10 papers (`--all` sends all 100), which can take up to 24 hours |
| `review.routing` | 40 |

## Open it in Claude Code

Claude Code reads `CLAUDE.md` at the start of every session: how to run and test this project, and where a new field or rule belongs.
