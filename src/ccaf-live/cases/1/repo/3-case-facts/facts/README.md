# facts · What the conversation must not lose

| File | Exam page | What it does |
| --- | --- | --- |
| `case_facts.py` | C1.3 | `after_tool()` copies exact values from each tool result; `block()` writes them as text for the next request |
| `closing.py` | C1.3 | `closing_reply()` compares the last reply with the facts; `summary()` writes the reply when it fails |

| Tool | What becomes a fact |
| --- | --- |
| `get_customer` | the email |
| `lookup_order` | total, status, due date, tracking number and who added it |
| `check_billing` | the amount charged, the overcharge, the reason |
| `process_refund` | an action marked `automated`, with its reference |
| `escalate_to_human` | an action marked `escalated`, with its reference |
| any of them, when it fails | a `NOT DONE` line with the reason, until the same call works |

`after_tool()` takes the event of a `PostToolUse` or `PostToolUseFailure` hook, with the Claude Agent SDK's field names.

**Remember:** Claude reads the facts and never writes them. That is why they can't get vague.
