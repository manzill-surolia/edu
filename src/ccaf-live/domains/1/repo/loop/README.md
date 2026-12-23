# loop · Task 1.1: the agent loop

| File | Exam page | What it does |
| --- | --- | --- |
| `agent_loop.py` | D1.1 | The program. `run_agent()` is the loop, `process_claim()` runs one claim through it |
| `old_loops.py` | D1.1 | The desk's earlier loops, each with one mistake, run on the same claims |
| `prompts.py` | | The system prompt: the goal, and no order of steps |

```
messages = [request]
   |
   v
ask Claude <-------------------------------------------+
   |                                                   |
   |-- "tool_use" --> run every tool --> add the reply and the results
   |-- "end_turn" --> finished: the answer. A claim that was sent nowhere goes to a person
   |-- another value, or the round limit --> unfinished: a person gets the claim
```

| The mistake | What it does to a claim | What the loop does now |
| --- | --- | --- |
| Goes on until the text says "completed" | CL-301 is paid twice | Reads `stop_reason` |
| Leaves the results out of the history | CL-301 is read five times and never decided | Adds the reply and the results before the next call |
| The same three calls for every claim | CL-302 is paid although its policy isn't on file | Claude picks the next tool from the last result |
| Ends after five rounds | CL-303 is paid, and still counts as unfinished | Ends on `end_turn`; the limit of 20 is a safety net |

The program runs the old loops with scripted replies only. With `--live` it runs the loop as it is now, on all four claims.

When one reply asks for several tools, `run_calls` runs them. The default takes them in their order; `subagents/` hands
in its own, which runs subagents side by side.

The Claude Agent SDK runs this same loop for you: `query()` calls Claude, runs the tools and sends the results back until
Claude is done, and `max_turns` is its safety net.

**Remember:** `stop_reason` says whether Claude is done. The words in a reply and the number of rounds don't.
