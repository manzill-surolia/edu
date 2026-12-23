# agent · The support agent itself

| File | Exam page | What it does |
| --- | --- | --- |
| `loop.py` | S1.1 | Calls Claude, runs the tools it asks for, stops on `end_turn` |
| `sdk_agent.py` | S1.1 | The same agent on the Claude Agent SDK, which runs that loop for you |
| `prompts.py` | | The system prompt, put together from the policy and the escalation criteria |
| `case_facts.py` | S1.5 | Trims and normalizes tool results, and keeps exact values in a block that is never summarised |
| `handoff.py` | S1.6 | The note for the person who takes over |
| `support_agent.py` | S1.6 | `Conversation`: all parts together, for one customer's case over any number of messages |

```
request -> model -> stop_reason == "tool_use" -> hook before -> tool -> hook after -> results in ONE user message -> model ...
                    stop_reason == "end_turn" -> answer
                    anything else             -> "stopped early", never passed off as an answer
```

**Remember:** only `stop_reason` says whether Claude is done. Text in the reply says nothing about it.
