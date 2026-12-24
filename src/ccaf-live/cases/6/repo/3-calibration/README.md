# Case study 3: Confidence Calibration & Stratified Sampling

An insurer lets Claude extract claims, and a claim with a high confidence goes on without a person. The report says 96% right. That is an average: medical claims are 98% right, vehicle claims only 78%. This project measures each claim type on its own, compares the confidence Claude gives with how often it is right, adds examples to the prompt for vehicle claims, and then works out a threshold for each type from claims that people have checked.

## Set up on your computer

1. Install **Python 3.10 or newer** from [python.org](https://www.python.org/downloads/). Check it in a terminal: `python --version` (Mac/Linux: `python3 --version`; use `python3` and `pip3` wherever this file says `python` and `pip`).
2. Get the code: **Download code** on the page, unzip it, and open a terminal in the `ccaf-live-case-studies6/3-calibration` folder. Each case study is a project of its own.
3. Optional, so the packages stay inside this project: `python -m venv .venv`, then `.venv\Scripts\activate` (Windows; if PowerShell says that running scripts is disabled, type `cmd` first) or `source .venv/bin/activate` (Mac/Linux).
4. `pip install -r requirements.txt` installs `anthropic` (the Claude API, only for `--live`). The scripted run and the tests need no packages.
5. Run it with scripted replies (no key, no cost, the same output every time): `python -m calibration.report`.
6. Run the tests: `python -m unittest` (offline, no key).
7. With real Claude: copy `.env.example` to `.env` (Windows: `copy .env.example .env`, Mac/Linux: `cp .env.example .env`), paste your key after `ANTHROPIC_API_KEY=`, then `python -m calibration.report --live`. It makes 50 calls, one per labelled vehicle claim, and takes some minutes. When a reply holds no record, the code asks once more. Add `--no-examples` to send the same claims without the examples, and compare the two runs. `CLAUDE_MODEL` in `.env` picks the model.
8. Optional, to open the project in Claude Code: install it with `curl -fsSL https://claude.ai/install.sh | bash` (Mac/Linux) or `irm https://claude.ai/install.ps1 | iex` (Windows PowerShell) ([setup](https://code.claude.com/docs/en/setup)), then run `claude` in this folder.

## Project structure

New to Python? `READING_PYTHON.md` explains the shortcuts this code uses, such as a for loop in brackets, each with a real line.

```text
3-calibration/
├── .claude/
│   ├── rules/
│   │   └── vehicle-claims.md        the team's rule; loads when Claude opens a file it is about
│   └── settings.json                tests and the run don't ask; .env and the labels are safe
├── calibration/                     how good is each claim type?
│   ├── report.py                    the program: measure, repair, measure again, route
│   ├── sample.py                    a fixed number of claims from every type
│   ├── accuracy.py                  right or wrong per field, and how sure Claude said it was
│   ├── thresholds.py                how sure must Claude be? From labelled claims, or none
│   └── README.md
├── claims/
│   ├── labelled.jsonl               125 checked claims: Claude's record, its confidence, the truth
│   ├── month.py                     last month's 5,000 automatic claims, by type
│   ├── reader.py                    reads the labelled claims and the texts
│   ├── vehicle_texts.txt            the text of the 50 labelled vehicle claims
│   └── README.md
├── demo/
│   ├── replies_with_examples.jsonl  50 answers written by hand
│   ├── scripted_claude.py           the stand-in for Claude: its answer depends on the prompt
│   └── README.md
├── extraction/
│   ├── prompt.py                    the instructions and four examples, each with its reason
│   ├── extract.py                   one claim in, one record out
│   ├── schema.py                    the fields per type, and the JSON schema of a record
│   └── README.md
├── review/
│   ├── routing.py                   automatic, routine review or detailed review, and why
│   └── README.md
├── tests/
│   ├── test_calibration.py          fourteen tests of the measuring
│   ├── test_extraction.py           ten tests of the prompt, the call and the routing
│   └── README.md
├── .env.example                     copy to .env and paste your key (only for --live)
├── .gitignore                       keeps .env out of git
├── CLAUDE.md                        Claude Code reads it first: the rules of measuring
├── claude_env.py                    scripted replies or real Claude (--live); reads .env, the model
├── explain.py                       prints the # lines above each step, so a run explains itself
├── READING_PYTHON.md                how to read the Python here
├── requirements.txt                 the package for --live
└── README.md                        this file
```

## How it works

```
BEFORE   every claim type:  confidence 0.90 or more --> automatic        "96% right"

AFTER    a sample of each type --> people check it --> accuracy per type and per field
                                                          |
                 confidence and accuracy are far apart?   |
                      yes: examples in the prompt,  <-----+-----> no
                      extract the labelled                         |
                      claims again                                 |
                            |                                      |
                            v                                      v
                       a threshold for each type, from its labelled claims, or none
                                                 |
                                                 v
                    automatic   |   routine review   |   detailed review
```

| The case study's step | Where it is in this project | Steps in the run |
| --- | --- | --- |
| Labelled samples with the truth | `claims/labelled.jsonl`, picked by `calibration/sample.py` | 1, 2 |
| `calculate_field_accuracy` | `same()` and `wrong_fields()` in `calibration/accuracy.py` | 4 |
| `calibrate_confidence_by_type`: accuracy, stated confidence, calibration error, curve | `score()` and `by_confidence()` in `calibration/accuracy.py` | 3 |
| The recommended threshold | `threshold()` in `calibration/thresholds.py` | 5 |
| Few-shot enhancement | `EXAMPLES` and `system_prompt()` in `extraction/prompt.py` | 6, 7 |
| The call with calibrated thresholds: three ways | `extract()` in `extraction/extract.py`, then `route()` in `review/routing.py` | 8 |
| Configuration update: the rule file | `.claude/rules/vehicle-claims.md` | – |

**Remember:** measure each type on its own. Repair the weak one with examples. Set its threshold last, from labelled claims.

## Why not just a higher threshold for vehicle claims?

Because the confidence says nothing about them yet. With the old prompt, vehicle claims at 0.90 were right about as often as vehicle claims at 0.97. A higher threshold only sends more claims to people, and the ones that still go on alone are no better. In the scripted answers after the examples, the doubtful fields have a lower confidence than the sure ones. Only then can a threshold tell them apart.

| Vehicle claims | Right | Stated confidence | Threshold for 98% right |
| --- | --- | --- | --- |
| Old prompt | 39 of 50 | 94% | none |
| With examples, scripted | 48 of 50 | 94% (claims without a null) | 0.94 |

## Where this project differs from the case study

- The case study averages the confidences of a claim's fields. Three fields at 0.98 and an amount at 0.90 average 0.96, which passes its threshold. Here a claim counts with its weakest field.
- The case study takes the 75th percentile of the confidences as the threshold. That always lets about a quarter of the claims through, right or wrong. Here it is the lowest confidence that is good enough: at least 20 labelled claims are at or above it, and 98% of them were right.
- The case study accepts an amount that is 2% off. For $14,500 that is $290. Here an amount is right to the cent.
- The case study sends its examples as earlier messages, with a Python dictionary as Claude's answer. The API takes text or content blocks there. Here the examples are in `<example>` tags in the system prompt, as the [docs](https://platform.claude.com/docs/en/build-with-claude/prompt-engineering/claude-prompting-best-practices#use-examples-effectively) advise.
- The case study's `fieldConfidences` is a list, and its examples leave some fields out of it. Here the JSON schema wants a confidence for every field ([structured outputs](https://platform.claude.com/docs/en/build-with-claude/structured-outputs)).
- The case study writes the threshold 0.96 into its rule file. Here nobody types it in: it belongs to one prompt and one model, so code works it out again after every change.

## What the numbers mean

- The labelled claims are invented so that the counts are the case study's: 49 of 50, 23 of 25 and 39 of 50. It doesn't say how many claims of each type there are. The month's 5,000 claims are split so that the average is its 96%.
- The answers after the examples are written by hand. 48 of 50 shows what the code does with better records, not what examples achieve. `--live` sends the claims to real Claude. It may also do better than 39 of 50 without examples, and `--no-examples` shows that.
- The labelled claims are few. In the scripted run 33 vehicle claims are at or above the new threshold, and all are right. That still fits a true error rate of up to about 9%. The case study asks for 50 to 100 labelled claims; more are better.
- The examples were chosen after a look at these 50 claims, and the threshold is set on them. So the new numbers are too friendly. The next sample is the real test.
- So the sampling never ends. Take a new sample of the automatic claims every month, type by type. It shows a new layout that goes wrong with a high confidence.

## Open it in Claude Code

- `CLAUDE.md` loads at the start of every session: how to run and test, and the rules of measuring.
- `.claude/rules/vehicle-claims.md` loads when Claude reads or edits a file in `extraction/`, `calibration/` or `review/`. Try it: ask Claude to add an example for a claim with two damaged cars.
- `.claude/settings.json` lets Claude Code run the tests and the scripted program without asking. It denies reading `.env` and changing a label. Its `ask` rule makes a `--live` run ask you every time, because it costs money.
