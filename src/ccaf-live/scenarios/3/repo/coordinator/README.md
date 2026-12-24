# coordinator · Plans, delegates, and is the only one that sees the whole run

| File | What it does |
| --- | --- |
| `loop.py` | Claude as coordinator: its one tool is Agent, and it answers from what comes back |
| `agent_tool.py` | The Agent tool written out: subagent_type, description, prompt |
| `sdk_team.py` | The same team on the Claude Agent SDK, which has all of this built in |
| `decompose.py` | Holds back a plan that misses an area, then runs the complete one side by side |
| `brief.py` | The question, the areas an answer must cover, and the measures code can compare |
| `follow_up.py` | Sends an open question from synthesis to web-search, then starts synthesis again with the answer |
| `recovery.py` | Passes failures up with details, and lists what stays open |
| `pipeline.py` | Plan, research, follow-up rounds, report, restart. It takes the tasks one by one; `decompose.py` runs them side by side |

| Who decides the next step | Where | Good for |
| --- | --- | --- |
| Claude | `loop.py`, `decompose.py`, `recovery.py`, `sdk_team.py` | Questions where the steps depend on the findings |
| Code | `pipeline.py` | Fixed steps that must survive a crash |

**Remember:** when a report misses a whole area, look at the coordinator's plan first, not at the subagents.
