# hooks · Rules that hold every time

| File | Exam page | What it does |
| --- | --- | --- |
| `refund_guard.py` | S1.3 | Denies an order or refund call before the customer is verified, and any refund over $500 |

| Hook | When it runs | Good for |
| --- | --- | --- |
| PreToolUse | Before the tool | Blocking: the call never happens |
| PostToolUse | After the tool | Recording, trimming or normalizing the result before Claude reads it (`agent/case_facts.py`). Too late to block |

**Remember:** a prompt makes a rule likely, a hook makes it certain. Where money moves, use the hook.
