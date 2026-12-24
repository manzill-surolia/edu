# tests · One file per exam page

| File | The rule it holds |
| --- | --- |
| `test_loop.py` | Text next to a tool call doesn't end the loop; all results go back in one message; the SDK's hooks see every result |
| `test_mcp_server.py` | Only a timeout is worth the same call again; nobody found is a normal result; no refund after 30 days; an MCP client can't get past the guard |
| `test_refund_guard.py` | No refund before verification, none over $500, also not in two parts |
| `test_escalation.py` | Every trigger is in the prompt; the same call failing twice says stop retrying, two different wrong numbers don't |
| `test_case_facts.py` | Claude sees five fields of an order and one date format; the next message carries the facts; a made-up amount is caught |
| `test_score.py` | The hand-over note has the refund amount and exact values; words alone don't count as resolved; one needless hand-over costs the target |

```bash
python -m unittest
```
