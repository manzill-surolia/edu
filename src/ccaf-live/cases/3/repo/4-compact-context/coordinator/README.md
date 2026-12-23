# coordinator · Decides from summaries

| File | Exam page | What it does |
| --- | --- | --- |
| `research.py` | C3.4 | The program. `Coordinator`: its loop, its one tool `Agent`, and the start from a manifest |
| `before.py` | C3.4 | The team before the fix, kept to compare: the same loop, but a subagent's whole conversation comes back |

| After a summary | What the coordinator does |
| --- | --- |
| `domains_covered` | Goes on. The details are in the file |
| `domains_uncovered` | Asks the other kind of subagent: papers may have what the web doesn't |
| `domains_unfinished` | Asks again: this work was not done |

| Code refuses | Because |
| --- | --- |
| The same kind of subagent for a domain it has finished | It would read the same pages again |
| A domain that isn't in the plan, no domain, or more than 3 | Nobody could say later what was covered |

If the coordinator ends while a domain is open, it is told once. `Agent` is its only tool, so it can't open a file with full
findings. That keeps them out of its context, whatever it plans.

**Remember:** the coordinator needs to know what is covered, not what every page says.
