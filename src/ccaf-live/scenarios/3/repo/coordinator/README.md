# coordinator · Plans, delegates, and is the only one that sees the whole run

| File | Exam page | What it does |
| --- | --- | --- |
| `loop.py` | S3.1 | Claude as coordinator: its one tool is Agent, and it answers from what comes back |
| `agent_tool.py` | S3.1 | The Agent tool written out: subagent_type, description, prompt |
| `sdk_team.py` | S3.1 | The same team on the Claude Agent SDK, which has all of this built in |
| `decompose.py` | S3.2 | Holds back a plan that misses an area, then runs the complete one side by side |
| `brief.py` | S3.2 | The question, the areas an answer must cover, and the measures code can compare |
| `follow_up.py` | S3.3 | Sends an open question from synthesis to web-search, then starts synthesis again with the answer |
| `recovery.py` | S3.5 | Passes failures up with details, and lists what stays open |
| `pipeline.py` | S3.6 | Plan, research, follow-up rounds, report, restart. It takes the tasks one by one; S3.2 runs them side by side |

| Who decides the next step | Where | Good for |
| --- | --- | --- |
| Claude | `loop.py`, `decompose.py`, `recovery.py`, `sdk_team.py` | Questions where the steps depend on the findings |
| Code | `pipeline.py` | Fixed steps that must survive a crash |

**Remember:** when a report misses a whole area, look at the coordinator's plan first, not at the subagents.
