# demo · Scripted Claude, so everything runs without a key

| File | Used by |
| --- | --- |
| `tool_choice.py` | `mcp_server/tools.py` |
| `loop_replies.py` | `agent/loop.py` |
| `error_cases.py` | `mcp_server/errors.py` |
| `big_claim.py` | `hooks/payment_limit.py` |
| `many_concerns.py` | `agent/concerns.py` |
| `checks.py` | All of them: prints the `PASS` and `FAIL` lines, finds repeated calls |

Each file has a sample message and the replies a scripted Claude gives, in the shape of the SDK's response objects. With `--live`, `claude_env.get_client()` ignores the replies and returns the real client.

**Remember:** scripted replies prove what the code does. They say nothing about how well Claude does.
