# agent · The expense agent itself

| File | Exam page | What it does |
| --- | --- | --- |
| `loop.py` | E1.2 | Calls Claude, runs the tools it asks for, stops on `end_turn` |
| `concerns.py` | E1.5 | The complete agent: splits a message into concerns, handles them, checks the one reply |
| `prompts.py` | | The system prompt, with the rules for failed tools from `mcp_server/errors.py` |
| `wiring.py` | | `agent_tools()`: the only way to the tools, with the payment hook and the capped retries in front |

| stop_reason | What the loop does |
| --- | --- |
| `tool_use` | Runs every tool asked for, sends all results in ONE user message, calls Claude again |
| `end_turn` | Returns the answer |
| anything else | Reports the run as unfinished. No tool is run |

**Remember:** `end_turn` says that Claude is done, not that every concern was answered. Check that in code.
