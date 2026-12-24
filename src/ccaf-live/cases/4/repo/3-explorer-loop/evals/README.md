# evals · How much of the flow did a run find?

| File | Exam page | What it does |
| --- | --- | --- |
| `flow_check.py` | C4.3 | Counts the steps that Claude has read, and the steps that are in the answer |
| `login_flow.json` | | The question and the six steps of the login, found by reading the code |

| Count | Where it comes from | Why both |
| --- | --- | --- |
| Steps read | The tool results in the conversation hold the function | The old loop had read all six when the cap ended it |
| Steps in the answer | The answer names the file, and the function was read | None of the six reached the engineer |

A file that the answer names, but that was never read, doesn't count: it is a guess. The check looks for file names only.
With real Claude, read the answer yourself too.

`"calls"` in `login_flow.json` lists the calls that lead on to the next steps. A test checks them against the code.

**Remember:** a loop that ends well can still bring a wrong answer. Check the result against something you know.
