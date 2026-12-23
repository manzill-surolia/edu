# agent · The support agent

| File | Exam page | What it does |
| --- | --- | --- |
| `loop.py` | C1.1 | The program: calls Claude, runs each tool through the hooks, sends a blocked call back as an error |
| `options.py` | C1.1 | Which hook runs for which tools: one table for this loop and for the Claude Agent SDK |
| `prompts.py` | | The system prompt. It asks for the right order; it cannot enforce it |

```
Claude asks for a tool
   |
   v
PreToolUse hook --deny--> tool_result, is_error, with the reason --> Claude calls get_customer
   |
   | no opinion
   v
the tool runs --> PostToolUse hook (records who is verified) --> tool_result --> Claude
```

**Remember:** Claude only asks for a tool. Your code runs it, so your code can refuse.
