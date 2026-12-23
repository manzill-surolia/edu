# hooks · Rules that hold every time

| File | Exam page | What it does |
| --- | --- | --- |
| `payment_limit.py` | E1.4 | Blocks a payment over $500 and opens a ticket through `escalation/workflow.py` |

```
approve_reimbursement -> look up the claim -> $500 or less -> the tool runs
                                           -> over $500    -> blocked + ticket + reason for Claude
```

| Where the limit is written | What it does |
| --- | --- |
| Tool description | Helps Claude plan. The tool still pays $1,240 if Claude asks |
| System prompt | Makes a mistake rarer |
| Permission rule (`deny`, `ask`) | Enforced by Claude Code, not by the model. It matches a tool or a fixed input value, so it can't look up the claim and compare it with $500 |
| Hook before the tool | Makes it impossible |
| Hook after the tool | Too late: the money is gone |

**Remember:** check the amount on record, not the amount in the call. Claude wrote the second one.
