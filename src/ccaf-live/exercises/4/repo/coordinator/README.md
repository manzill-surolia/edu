# coordinator · Delegates the work, reads the reports

| File | Exam page | What it does |
| --- | --- | --- |
| `pipeline.py` | All five | The whole application: delegate, research in parallel, check, synthesise, report |
| `delegate.py` | E4.1 | The coordinator: its one tool, its prompt, and the check on every synthesis brief |
| `agent_sdk.py` | E4.1 | The same team on the Claude Agent SDK |
| `parallel.py` | E4.2 | Runs the Agent calls of one response at the same time (with `--live`), and measures the overlap and the gain |
| `calls.py` | | Carries out one Agent call. A failure becomes an error the coordinator can read, not the end of the run |
| `loop.py` | | The one agent loop, used by the coordinator and by every subagent |

| In this folder | In the Agent SDK | In the exam guide |
| --- | --- | --- |
| `ALLOWED_TOOLS = ["Agent"]` | `tools=["Agent"]` (what it can call); `allowed_tools=["Agent", ...]` only skips the permission prompt | allowedTools includes "Task" |
| `run_subagent()` starts a new conversation | Each Agent call starts a fresh context | Isolated context |
| `missing_from()` refuses a thin brief; the pipeline adds the findings itself | A PreToolUse hook on `Agent` could do this | Findings directly in the prompt |
| `run_together()` uses threads with `--live` (the scripted run calls them one by one) | The SDK runs the calls for you | Multiple Task calls in a single response |

**Remember:** a subagent knows only what is written into its brief, and subagents run in parallel when their calls are in the same response.
