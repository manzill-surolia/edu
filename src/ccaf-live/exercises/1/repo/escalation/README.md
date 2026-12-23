# escalation · The way to a person

| File | Exam page | What it does |
| --- | --- | --- |
| `workflow.py` | E1.4 | Opens a ticket with the manager, or adds to the open one for that claim |

| Who sends a claim here | When |
| --- | --- |
| `hooks/payment_limit.py` | Always, when a payment is over $500. Claude has no say in it |
| Claude, with `escalate_to_manager` | When the policy doesn't cover the case, or the employee asks for a person. Not for a missing receipt |

**Remember:** the manager can't see the chat, so the ticket carries the claim, the amount, the reason and a recommended action.
