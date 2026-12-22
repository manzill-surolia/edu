# 01-foundations · What makes a system agentic (topics 1.1 – 1.3)

| File | Topic |
| --- | --- |
| `action_loop.py` | 1.1 The action loop: perceive, decide, act, observe, driven by `stop_reason` |
| `agents_vs_workflows.py` | 1.2 The same question answered by a chatbot, a workflow and an agent |
| `when_to_use_agents.py` | 1.3 A decision procedure: single call, then workflow, then agent |

**The one idea:** in a workflow, *code* fixes the path; in an agent, the *model* picks the path at
run time. Tools alone don't make something an agent.

```
goal -> model -> stop_reason == "tool_use"? -> code runs tool(s) -> results (one user message) -> model ...
                 stop_reason == "end_turn"  -> answer
```
