# extraction · One form in, one record out

| File | Exam page | What it does |
| --- | --- | --- |
| `extract.py` | C6.1 | The program: the call to Claude, the check that a record came, and the eight claims with both schemas |

```
one claim form + the tool + the system prompt
   |
   v
Claude calls extract_claim  --> the call's input is the record
Claude answers in text      --> asked once more, in firmer words
refusal, or cut off         --> no record: rejected before, a person after
```

| `tool_choice` | What Claude may do | Which models accept it |
| --- | --- | --- |
| `auto` | Call the tool, or answer in text | All |
| `{"type": "tool", "name": "extract_claim"}` | It has to call this tool (the exam's answer when there is one tool for the job) | Claude Opus 5, Haiku 5.5 and others; Opus 5.6, Opus 5.5, Sonnet 5.6 and Sonnet 5.5 answer with a 400 error |

Both runs send the same forms through the same `extract()`. Only the tool and the prompt differ.

**Remember:** the record is the tool's input. No tool call, no record.
