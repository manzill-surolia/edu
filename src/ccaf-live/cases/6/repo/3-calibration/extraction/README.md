# extraction · One vehicle claim in, one record out

| File | Exam page | What it does |
| --- | --- | --- |
| `prompt.py` | C6.3 | The instructions and the four examples, each with its reason |
| `extract.py` | C6.3 | The call to Claude, and the check that the reply holds a record |
| `schema.py` | | The fields of each claim type, and the JSON schema of a vehicle record |

| Example | What it shows | Which mistake it answers |
| --- | --- | --- |
| 1 | A claim that gives everything | None. It shows that null is not the usual answer |
| 2 | A range for the amount, an unclear day | The higher number of the range |
| 3 | Only the day of the report | The day of the report as the day of loss |
| 4 | A long model name with a trim level, a quote and a final invoice | The model name cut short |

What each part can promise:

| Part | What it does | What it can't do |
| --- | --- | --- |
| The JSON schema | Every field is there, with a confidence | Make the values right, or keep a confidence between 0 and 1 |
| The examples | Show the judgement in hard cases | Promise anything. So the labelled claims are extracted again |

**Remember:** pick each example for a mistake you have seen. More examples of what already works teach nothing new.
