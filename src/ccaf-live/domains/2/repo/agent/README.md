# agent · The loop that every program uses

| File | What it does |
| --- | --- |
| `loop.py` | `run_agent()` calls Claude, runs the tools it asks for and sends the results back, until Claude ends its turn. `Run` keeps every call with its input and its result |

```
ask Claude <--------------------------------------+
   |                                              |
   |-- "tool_use" --> run every tool --> all results in one message
   |-- "end_turn" with words --> finished: the answer
   |-- anything else, or no words --> no answer, and no tool of that reply runs
```

A program hands in its own system prompt, tools and `call_tool`. A check before a call goes around `call_tool`, so the loop
stays the same for all of them. When a person writes again after an answer, `history` takes the messages so far.
`first_choice` is a `tool_choice` for the first request; the later ones go out without it. `roles/first_call.py` uses it.
`max_rounds` gives a job of many small steps more room, such as work on code in `builtin/`.

**Remember:** `Run.calls` says what happened. The answer is only Claude's own report.
