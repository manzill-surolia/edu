# tests · One file per task

| File | Exam page | The rule it holds |
| --- | --- | --- |
| `test_loop.py` | D1.1 | `end_turn` ends a run, so a claim is paid once; every request carries the results before it; each claim takes its own path; an unfinished run pays nothing by itself and goes to a person, and so does one that ends without a decision; the old loops do what the page says they do |
| `test_coordinator.py` | D1.2 | A routine claim starts no search; a brief holds its own claim only; a timeout comes back as an error with the query and what was found, and the report says what is missing; an empty answer or a wrong search never looks like "nothing found"; a large claim then goes to a person; a gap starts one subagent again |
| `test_subagents.py` | D1.3 | Nobody starts without `Agent`; a subagent gets its prompt and nothing else; three researchers share one reply; the writer waits until every finding is in its prompt; sentences are not accepted; a point without a source is marked; missing inputs come back as errors |
| `test_workflow.py` | D1.4 | Nothing is read or paid before `verified_status` is true, and a check that says false opens only the way to a person; no concern is left out and no work is paid twice; above the limit not even a part is paid; a note with a gap is refused, and so is a plan with a blank finding; an email that ends without an answer reaches a person |
| `test_hooks.py` | D1.5 | Claude reads days and words, never a raw value; one that can't be converted is named; no payout over the cap reaches the tool, not in parts and not when the check crashes; a poor reason is paid and put on a list; no two hooks rewrite one result |
| `test_decomposition.py` | D1.6 | The steps decide the shape of a job, not its size; each document is alone in its request; the call across sees every document and none of the points; what was not read or not compared waits; only a look-up on the plan runs; a cause is filed once, and only when 80% is explained |
| `test_sessions.py` | D1.7 | Code finds what was replaced, and that decides between resume, fresh and fork; a resumed session reads nothing again; a fresh one holds no old text; two forks never see each other; an old text settles nothing; a run that breaks off is not saved |

```bash
python -m unittest
```

**Remember:** the tests look at the backend and at what Claude was sent, not at what it answered.
