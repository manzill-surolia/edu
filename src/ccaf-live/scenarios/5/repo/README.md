# Scenario 5: Claude Code for Continuous Integration

A CI pipeline that uses Claude Code to review pull requests and suggest tests. The aim is feedback
developers can act on, with few false positives.

| Page | What it shows |
| --- | --- |
| `01_headless_review.py` | S5.1 `claude -p` with a JSON schema, and how to tell that a run failed |
| `02_criteria.py` | S5.2 Explicit criteria, with false positives counted on labelled findings |
| `03_few_shot_severity.py` | S5.3 Few-shot examples and severity levels that stay the same between runs |
| `04_multi_pass_review.py` | S5.4 A pass per file, a pass across files, an independent reviewer |
| `05_rerun_and_tests.py` | S5.5 No repeated comments after a push, and tests that add something |
| `06_pipeline/` | S5.6 The GitHub Actions workflow, the gate, and sync or batch |

The other files:

- `claude_cli.py` runs `claude -p`, or reads a saved reply when you leave out `--live`.
- `pr/` is the sample pull request (with bugs in it) and its `CLAUDE.md`. `push2/` is the code after the author's next push.
- `schemas/` holds the JSON schemas, and `posted_findings.json` the comments already on the pull request.
- `replays/` holds the saved replies. They were written by hand in the shape `claude -p --output-format json`
  prints. No model ran, so cost, time and token counts are 0.

## Try the suggested tests (page S5.5)

1. `pip install pytest`
2. Save the two kept tests from `replays/s5_tests.json` as `pr/tests/test_new.py`, with `from shop.cart import total` as the first line
3. In `pr/`, run `python -m pytest`: 2 fail, because the code has two real bugs
4. Copy `pr/tests` into `push2/` and run it there: all 4 pass

## Run it

```bash
python 01_headless_review.py
```

That uses the saved replies: no key, no cost, the same output every time.

## Run it with real Claude

These pages call the `claude` command, so they need Claude Code as well as a key.

1. Install [Claude Code](https://code.claude.com/docs/en/setup)
2. Copy `.env.example` to `.env` (Windows: `copy .env.example .env`, Mac/Linux: `cp .env.example .env`)
3. Open `.env` and paste your key after `ANTHROPIC_API_KEY=`
4. `python 01_headless_review.py --live`

If you already use `claude` with a login, skip steps 2 and 3. Your own user settings and `~/.claude/CLAUDE.md` apply
to these runs too.

Only `06_pipeline/nightly_batch.py` calls the API directly. It needs `pip install -r requirements.txt` and a key, and
sends a real, billed batch: `python 06_pipeline/nightly_batch.py submit`.
