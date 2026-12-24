# schemas · The shape of a financial record

| File | Exam page | What it does |
| --- | --- | --- |
| `financial_tool.py` | C6.2 | The record as a strict tool, and `schema_errors()`, the check of a record against it |

| Field | What it holds | Who uses it |
| --- | --- | --- |
| `totalRevenue`, `totalExpenses`, `netIncome` | The figures as printed, in dollars, or null | The check, then `backend/store.py` |
| `calculatedTotal` | Claude's own sum, revenue minus expenses | Claude: a gap to `netIncome` tells it to look again. Code does its own sum |
| `flags` | Problems of the report itself | A person. A flag on a record that passes the checks sends the report there |
| `extractionConfidence` | `high`, `medium` or `low` | `low` does the same as a flag |

| The schema can check | The schema can't check |
| --- | --- |
| Every field is there | The figure is the one the report prints |
| A figure is a number or null | Revenue minus expenses is the net income |
| The confidence is one of three words | The confidence is right |

**Remember:** 1,500,000 and 2,000,000 are both numbers. The schema can't tell which one is right.
