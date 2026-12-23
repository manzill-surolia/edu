# review · Which values a person checks

| File | Exam page | What it does |
| --- | --- | --- |
| `routing.py` | E3.5 | Sets a threshold per document type and field, then accepts or sends to a person. Picks a stratified random sample of the accepted values for a person to check |
| `accuracy.py` | E3.5 | Runs the labelled papers and splits accuracy by document type and field |

The tool that asks for the scores is in `schemas/with_confidence.py`.

| On labelled papers, this segment is | Threshold |
| --- | --- |
| Right at every score | Its lowest score |
| Wrong only at low scores | The lowest score from which 95% is right |
| Wrong at high scores too | None: a person checks every value |

**Remember:** split accuracy by document type and field before you trust a score. The average hides the weak spot.
