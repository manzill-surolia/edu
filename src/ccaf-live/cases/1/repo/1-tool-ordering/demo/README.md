# demo · Scripted Claude, so the project runs without a key

| File | Used by |
| --- | --- |
| `refund_request.py` | `agent/loop.py`, `agent/options.py` and the tests |

It holds one customer message and two lists of replies in the shape of the SDK's response objects. In both,
Claude looks the customer up by name and takes the first of two people called John Smith. `WITHOUT_HOOK` ends
with the refund to the wrong account. `SCRIPT` goes on after the hook's denial. With `--live`,
`claude_env.get_client()` ignores the replies and returns the real client.

**Remember:** scripted replies prove what the code does. They say nothing about how often Claude skips a step.
