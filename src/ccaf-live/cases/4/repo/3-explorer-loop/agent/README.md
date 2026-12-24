# agent · The exploring agent

| File | Exam page | What it does |
| --- | --- | --- |
| `explorer.py` | C4.3 | The program: the loop that goes on at `tool_use`, answers at `end_turn`, and reports everything else as unfinished |
| `normalizer.py` | C4.3 | Turns a tool's result into the text Claude gets. Cuts long ones, and names what is missing |
| `tools.py` | C4.3 | Grep, Glob and Read: the definitions Claude reads, and the code that runs a call |
| `prompts.py` | C4.3 | The system prompt, read from `.claude/rules/codebase-exploration.md` |
| `sdk_agent.py` | C4.3 | The same agent in the Claude Agent SDK, which runs the loop itself |

```
messages:  question
           reply (text + calls)     round 1, stop_reason = tool_use
           results (one per call)
           reply (text + calls)     round 2, stop_reason = tool_use
           results (one per call)
           ...
           reply (text)             stop_reason = end_turn: the answer
```

The list only grows. Every request sends all of it, with the same prompt and the same tools. A reply that is changed or left
out later would take away what Claude knows, and newer models can answer such a request with an error.

| Result | Limit | What Claude reads instead of the rest |
| --- | --- | --- |
| A file | first 50 and last 10 lines | `[lines 51-78 are left out. To see them, Read accounts/users.py with offset 51.]` |
| Matches of a Grep | 20 | How many are left out in which file |
| Files of a Glob | 50 | How many are left out in which folder |
| One line | 300 characters | `[line cut at 300 characters]` |

**Remember:** the loop reads one field. What Claude writes is for the engineer, not for the loop.
