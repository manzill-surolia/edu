# validation · What code checks after Claude

| File | Exam page | What it does |
| --- | --- | --- |
| `figures.py` | C6.2 | Compares a record with its report, and sorts the errors into `fixable` and `absent` |
| `decide.py` | C6.2 | The next step: save, retry, or a person |

| What is wrong | Example | List | Next step |
| --- | --- | --- | --- |
| It doesn't fit the schema | `"$5,000,000"` as text | `fixable` | Retry |
| The three figures don't belong together | 5,000,000 - 3,000,000, but 1,500,000 | `fixable` | Retry |
| A figure isn't on its line in the report | 1,798,000, a sum that nobody printed | `fixable` | Retry |
| null, but the report has the figure | `netIncome` in FR-101 | `fixable` | Retry |
| The report has no such figure | Net income in FR-103 | `absent` | A person, no retry |
| The same figures come back | FR-104, which doesn't add up itself | | A person |
| Two retries didn't help | | | A person |
| The checks pass, but Claude doubts it | `low`, or a flag | | A person |

How `check()` reads a report:

| Question | Rule |
| --- | --- |
| What is an amount? | A number with a `$`, a thousands comma or a word like million. A year or a date is none |
| Which line is it on? | A line with a word for this figure, such as "net income" or "net profit". If there is no such line, any amount in the report counts |
| Which unit? | "in thousands", `$000` and "in millions" multiply every amount |
| How much may the sum be off? | One in the last printed digit, because each figure is rounded by itself: $1, or $1,000 in a report in thousands |

When code can't read a layout, it finds no amount, and the report goes to a person. That costs a minute, not a wrong figure.

**Remember:** first ask "is it in the report at all?". Only then is a retry worth its price.
