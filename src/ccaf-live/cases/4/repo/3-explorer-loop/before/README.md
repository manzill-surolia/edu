# before · The two old loops

| File | Exam page | What it does |
| --- | --- | --- |
| `explorer.py` | C4.3 | `waits_for_a_word()` and `waits_for_no_tool_call()`: the same agent, with another way to end |

| Bug | In the code | What happens |
| --- | --- | --- |
| 1 | The word "summary" ends the run | "Summary so far" stands beside three file requests. They never run, and half a trace goes out |
| 2 | Nobody reads `stop_reason` | Claude has finished, without the word. The loop sends "Continue.", and Claude searches again |
| 3 | A reply without a tool call counts as the answer | The answer was cut off in the middle, and nobody is told |
| 4 | A cap of 10 rounds ends the run | The last sentence is returned as if it were the answer |

Both loops use the prompt, the tools and the cutting of the new one. `python -m agent.explorer` runs them on scripted replies
only.

**Remember:** a loop that guesses goes wrong in both directions. It stops too early with one wording, and too late with another.
