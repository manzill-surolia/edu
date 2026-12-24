# calibration · How good is each claim type, and when can a claim go on alone?

| File | Exam page | What it does |
| --- | --- | --- |
| `report.py` | C6.3 | The program: the average, the sample, the accuracy per type, the examples, the new thresholds |
| `sample.py` | C6.3 | Picks the claims people check: a fixed number from every type |
| `accuracy.py` | C6.3 | Compares each field with the truth, and the accuracy with the confidence Claude gave |
| `thresholds.py` | C6.3 | How sure Claude must be: the lowest confidence at which the labelled claims were right often enough, or none |

```
last month's claims --> sample.py --> people check them --> accuracy.py --> thresholds.py
      by type          50 / 25 / 50     labelled.jsonl        per type        per type
```

| Word | What it means here |
| --- | --- |
| accuracy | How many claims are right in every field |
| stated confidence | How sure Claude said it was, for the weakest field of a claim |
| gap (calibration error) | How many points lie between the two. 94% stated and 78% right is a gap of 16 |
| calibration | Finding out from labelled claims what a stated confidence is worth, and setting the threshold by it |

How to read the table of step 5, the records of the old prompt:

| Vehicle claims with | were right | So |
| --- | --- | --- |
| 0.90 to 0.92 | 80% | |
| 0.93 to 0.95 | 79% | |
| 0.96 and more | 75% | A higher confidence is no better sign. No threshold can help |

**Remember:** a confidence is a claim about quality. The labelled claims are the proof.
