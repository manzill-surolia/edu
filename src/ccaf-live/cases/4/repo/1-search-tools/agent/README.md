# agent · The exploring agent

| File | Exam page | What it does |
| --- | --- | --- |
| `explore.py` | C4.1 | The program: asks each question with the old and the new descriptions, and counts right tools and right places |
| `loop.py` | | Calls Claude, runs the tool it picked, sends the result back; keeps what was called and what came back |
| `sdk_agent.py` | | One question to a real Agent SDK agent, which starts `mcp_server/server.py` itself. Only with `--live` |

| | `loop.py` | `sdk_agent.py` |
| --- | --- | --- |
| Who runs the loop | This project's code | The Agent SDK |
| Where the descriptions come from | The `tools` parameter: `BEFORE` or `AFTER` | The MCP server: always `AFTER` |
| Used for | Comparing two sets of words | Working with the result |

`explore.py` judges a run by its first call and by the places that came back, not by the answer. The answer can sound
sure in both cases: "I found 17 places" is wrong, and nothing in it says so.

**Remember:** change one thing at a time. Same question, same tools, same code; only the descriptions differ.
