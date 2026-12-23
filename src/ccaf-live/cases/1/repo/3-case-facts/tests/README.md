# tests · What this project holds

| File | Exam page | The rule it holds |
| --- | --- | --- |
| `test_case_facts.py` | C1.3 | Without the facts, the amount, the status and the references are in no part of the last request; with them, every request holds what is known so far. Values come from results, a failed call is never a value, and a vague or wrong last reply is not sent. An empty reply is left out |

```bash
python -m unittest
```

**Remember:** the tests read `client.requests`, so they check what Claude was really sent, not what it answered.
