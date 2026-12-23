# validation · Check, retry with the error, stop in time

| File | Exam page | What it does |
| --- | --- | --- |
| `retry.py` | E3.2 | The loop: validate, send document + answer + error, sort what came back |
| `rules.py` | E3.2 | The rules, and the kind of each error. The batch of E3.4 checks every record with them too |

| Error | Example | Can a retry fix it? |
| --- | --- | --- |
| `format` | `March 2024` instead of `2024-03` | Yes: the right value is in the paper |
| `invented` | A funder the paper never names | Yes: Claude can return null instead |
| `missing` | A trial that doesn't state its sample size | One try, in case Claude overlooked it. Then a person |

**Remember:** a retry can correct what the paper says. It can't find what the paper doesn't say.
