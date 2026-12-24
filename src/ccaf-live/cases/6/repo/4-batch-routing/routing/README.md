# routing · Which path a claim takes

| File | Exam page | What it does |
| --- | --- | --- |
| `day.py` | C6.4 | The program: one morning's claims, from the inbox to a saved record or a person |
| `router.py` | C6.4 | The two decisions: who waits, and whether a second batch still fits |
| `costs.py` | C6.4 | What each plan costs a day. Change `SAME_DAY` and run the program again |

| Question | Answer | Path |
| --- | --- | --- |
| Does a person wait for this claim? | Yes, or we don't know | Messages API, now |
| | No | Message Batches API |
| A request failed in the batch. How long until the report is read? | 24 hours or more | One more batch |
| | Less | Messages API, now: a few requests at the full price |

**Remember:** ask who waits first. The price comes second.
