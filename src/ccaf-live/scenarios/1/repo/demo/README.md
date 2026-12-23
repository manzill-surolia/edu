# demo · Scripted Claude, so everything runs without a key

| File | Used by |
| --- | --- |
| `loop_replies.py` | `agent/loop.py` |
| `mcp_calls.py` | `mcp_server/server.py` |
| `refund_replies.py` | `hooks/refund_guard.py` and `agent/sdk_agent.py` |
| `escalation_cases.py` | `policies/escalation.py` |
| `long_case.py` | `agent/case_facts.py` |
| `ticket_replies.py` | `evals/score.py` |

Each file has a sample message and the replies a scripted Claude gives, in the shape of the SDK's response objects. With `--live`, `claude_env.get_client()` ignores the replies and returns the real client.

**Remember:** scripted replies prove what the code does. They say nothing about how well Claude does.
