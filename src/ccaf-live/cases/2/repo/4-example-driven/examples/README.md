# examples · What should come out

| File | Exam page | What it is |
| --- | --- | --- |
| `cases.json` | C2.4 | Four cases. `refine/messages.py` puts three of them into the request, `checks/run_code.py` runs all four |

Each case has four fields:

| Field | What it holds |
| --- | --- |
| `shows` | What this case is about, in a few words. Claude reads it too |
| `in_request` | `true`: an example in the request. `false`: held back, so Claude sees it only when it fails |
| `input` | What a person typed. A field may be missing |
| `output` | The exact result. `null` in JSON is `None` in Python |

| Case | Why it is there |
| --- | --- |
| 1 | The normal form. It also settles that spaces go away in every field |
| 2 | A bad address. It settles what the sentence leaves open: no exception, no flag, but an empty field and an error in words |
| 3 | A bad date. It settles the same for dates, and shows that the error repeats what was typed |
| 4 | The day is possible and the month isn't. A check that looks at the day only lets it through |

## Add a case

1. Add it at the **end** of `cases.json` (`checks/requirements.py` uses the first two), for example `"dateOfBirth": "31/02/2023"`
   with `null` and the error `"Invalid date: 31/02/2023"`.
2. Run `python -m checks.run_code demo/versions/examples_1.py`. The first version fails your case too.
3. Run `python -m checks.run_code demo/versions/examples_2.py`. The second one passes it: it repaired the rule and not only
   the one input.

**Remember:** choose examples that settle something. Three normal forms would settle nothing.
