# agent · How every program talks to Claude

| File | What it does |
| --- | --- |
| `loop.py` | `run_agent()` calls Claude, runs the tools it asks for and sends the results back, until Claude ends its turn. `Run` keeps every call. `as_text()` turns messages into one text, for sizes and checks |
| `answers.py` | `ask()` is one question and one text. `ask_in_shape()` returns fixed fields (structured outputs), or `None` when nothing usable came back |

```
ask Claude <--------------------------------------+
   |                                              |
   |-- "tool_use" --> run every tool --> all results in one message
   |-- "end_turn" with words --> finished: the answer
   |-- anything else, or no words --> no answer, and no tool of that reply runs
```

A program hands in its own system prompt, tools and `call_tool`. What has to happen before or after a call goes around
`call_tool`, so the loop stays the same for all of them. When a person writes again, `history` takes the messages so far.

The loop only adds to a history. Newer Claude models can refuse a request with an error 400 when the system prompt, the tools
or a message before their own replies was changed.

**Remember:** a fixed shape guarantees the fields. If a text is too long or not true, only your own code finds out.
