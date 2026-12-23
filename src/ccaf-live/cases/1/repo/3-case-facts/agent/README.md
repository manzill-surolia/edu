# agent · The support agent

| File | Exam page | What it does |
| --- | --- | --- |
| `conversation.py` | C1.3 | The program: one customer's case over several messages, with the facts in every request |
| `history.py` | C1.3 | `condense()` replaces old messages with a recap that Claude writes |
| `prompts.py` | | The job, the rule for the facts block, and the instructions for the recap |

What Claude is sent for John's third message:

| Part | Before the fix | After it |
| --- | --- | --- |
| System prompt | the job | the job, and how to read the facts |
| Case facts | nothing | 11 lines, with $47.50, the new status, R-001 and H-001 |
| Recap | "The customer had two issues. Both were looked into." | the same |
| New message | "Please sum up what you did" | the same |

A changed facts block is added after the newest tool results. When the history is replaced by a recap, the block goes
in front of it.

**Remember:** a recap is for the story of the case. The values travel next to it.
