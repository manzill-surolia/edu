# evals · Is the record right, field by field?

| File | Exam page | What it does |
| --- | --- | --- |
| `field_scores.py` | S6.3 | Runs two prompts on the same documents and names the wrong fields |
| `labels.json` | | The correct record for every document, written by a person |
| `labels.py` | | Reads `labels.json`; `demo/` builds its scripted replies from it |

`python -m extraction.few_shot` runs the comparison. Descriptions of a line may be worded freely, so only values count.

**Remember:** "issue_date is wrong in emails" tells you which example to add. "94% right" doesn't.
