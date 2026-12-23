# hooks · The rule, in code

| File | Exam page | What it does |
| --- | --- | --- |
| `verify_first.py` | C1.1 | `before_tool` denies `lookup_order` and `process_refund` until a customer is verified; `after_tool` records who `get_customer` matched by email |

| When | Hook | What it can do here |
| --- | --- | --- |
| Before the tool runs | `PreToolUse` | Deny the call and tell Claude why |
| After the tool ran | `PostToolUse` | Read the result and remember who is verified. Too late to stop anything |

| Tried in the case study | Result |
| --- | --- |
| "Verify first" in the system prompt | 12% of refunds still skipped it |
| Prerequisite named in the tool descriptions | Fewer skips, not zero |
| A `PreToolUse` hook that denies the call | Zero: the tool cannot run |

**Remember:** when one mistake costs money, the rule goes in a hook. A prompt only makes it likely.
