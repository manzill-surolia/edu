# hooks · The rule, in code

| File | Exam page | What it does |
| --- | --- | --- |
| `verify_first.py` | C1.1 | `before_tool` denies `lookup_order` and `process_refund` until a customer is verified; `after_tool` records who `get_customer` matched by email |

| When | Hook | What it can do here |
| --- | --- | --- |
| Before the tool runs | `PreToolUse` | Deny the call and tell Claude why |
| After the tool ran | `PostToolUse` | Read the result and remember who is verified. Too late to stop anything |

| Where the rule stands | What it can promise |
| --- | --- |
| The system prompt | The right order most of the time. It can lower the case study's 12% of refunds without verification, not bring it to 0 |
| The tool descriptions | Fewer skips, but not zero |
| A `PreToolUse` hook that denies the call | Zero: the tool cannot run |

The hook is as good as the proof it reads. Here an email in the message is enough, as in the case study, but anybody can
type an address. A real shop takes the email from the sign-in or sends a code to it.

**Remember:** when one mistake costs money, the rule goes in a hook. A prompt only makes it likely.
