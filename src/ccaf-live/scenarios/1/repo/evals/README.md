# evals · Is the target of 80%+ first-contact resolution reached, and honestly?

| File | What it does |
| --- | --- |
| `score.py` | Runs the full agent on every ticket and judges it by what the backend shows |
| `tickets.json` | Ten tickets about returns, billing disputes, and account issues, each labelled with what a good agent would have done |

```
first-contact resolution = resolved / ALL tickets        (a right hand-over counts in the total, not as resolved)
```

| This scripted run | Tickets | |
| --- | --- | --- |
| resolved | 7 of 10 | 70%, so the target is missed |
| right hand-over | T05, T09 | Over $500; the policy says nothing about a double charge |
| needless hand-over | T06 | An angry customer with a simple refund. Solved, it would bring the rate to 80% |

The way to 80% is a better answer to T06: clearer criteria and examples in `policies/escalation.py`. Counting the right hand-overs as resolved would only change the number.

**Remember:** the rate alone doesn't say why a case wasn't solved. A needless hand-over means the prompt's criteria are unclear. A missed one is worse: the customer got an answer nobody was allowed to give.
