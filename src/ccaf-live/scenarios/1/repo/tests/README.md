# tests · One file per exam page

| File | Exam page | The rule it holds |
| --- | --- | --- |
| `test_loop.py` | S1.1 | Text next to a tool call doesn't end the loop; all results go back in one message; the SDK's hooks see every result |
| `test_mcp_server.py` | S1.2 | Only a timeout is worth the same call again; nobody found is a normal result; no refund after 30 days; an MCP client can't get past the guard |
| `test_refund_guard.py` | S1.3 | No refund before verification, none over $500, also not in two parts |
| `test_escalation.py` | S1.4 | Every trigger is in the prompt; the same call failing twice says stop retrying, two different wrong numbers don't |
| `test_case_facts.py` | S1.5 | Claude sees five fields of an order and one date format; the next message carries the facts; a made-up amount is caught |
| `test_score.py` | S1.6 | The hand-over note has the refund amount and exact values; words alone don't count as resolved; one needless hand-over costs the target |

```bash
python -m unittest
```
