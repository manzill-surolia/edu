# claims · Last month's claims, and the ones people checked

| File | What it holds |
| --- | --- |
| `month.py` | The ids of last month's 5,000 automatic claims: 4,400 medical, 250 property, 350 vehicle |
| `labelled.jsonl` | The 125 labelled claims, one per line: what Claude recorded with the old prompt, a confidence for every field, and the truth |
| `vehicle_texts.txt` | The text of the 50 labelled vehicle claims, so they can be extracted again |
| `reader.py` | Reads both files. A sampled claim that nobody has checked is an error |

One line of `labelled.jsonl`, shortened:

```
VEH-0029   record      claimAmount 9000   dateOfLoss 2024-03-03   Volkswagen   Passat
           confidence  0.97               0.99                    0.98         0.99
           truth       claimAmount null   dateOfLoss 2024-03-03   Volkswagen   Passat
```

The claim says "between $7,000 and $9,000". That is not one amount, so the right answer is null.

What went wrong in the 11 vehicle claims (one of them has two mistakes):

| Claims | The claim says | The old prompt recorded | Right |
| --- | --- | --- | --- |
| 5 | A range for the amount | The higher number | null |
| 4 | No day for the damage, only the day of the report | The day of the report | null |
| 3 | A long model name, such as Mustang Mach-E | The first part, Mustang | The full name |

All claims are invented. The labels were made so that the counts are the case study's: 49 of 50, 23 of 25 and 39 of 50.

**Remember:** a label is what a person can read in the document. Never change one to make a number better.
