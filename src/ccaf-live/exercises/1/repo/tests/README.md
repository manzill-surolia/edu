# tests · One file per exam page

| File | Exam page | The rule it holds |
| --- | --- | --- |
| `test_tools.py` | E1.1 | The similar tools point at each other; every schema is strict |
| `test_loop.py` | E1.2 | Text next to a tool call doesn't end the loop; a cut-off reply runs no tool |
| `test_errors.py` | E1.3 | Each failure gets its category, an empty result is no failure; after three timeouts the tool is left alone |
| `test_payment_limit.py` | E1.4 | Over $500 is blocked by the hook with one ticket, whatever amount is sent, also when the ticket system is down; $500 is paid |
| `test_concerns.py` | E1.5 | A forgotten claim is asked for again, and added by code if it is still missing; a cut-off run still reports what was paid |

```bash
python -m unittest
```

One test checks the Agent SDK version of the hook. It is skipped when `claude-agent-sdk` isn't installed.
