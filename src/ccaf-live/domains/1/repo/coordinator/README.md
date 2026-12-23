# coordinator · Task 1.2: a coordinator and its subagents

| File | Exam page | What it does |
| --- | --- | --- |
| `risk_desk.py` | D1.2 | The program. `RiskDesk` is the coordinator: it judges a claim, starts the subagents it needs, reads what comes back |
| `team.py` | D1.2 | The three subagents, and `run_subagent()`: one run with its own prompt, tools and history |
| `brief.py` | D1.2 | `Case`, what is known about one claim, and the brief built from it. It also says what a report was made from |
| `old_desk.py` | D1.2 | The desk as it was: every subagent for every claim, the whole history, the word TIMEOUT |

```
new claim --> coordinator: judge_claim
                 |
                 |-- routine --> policy-analysis -------------------> synthesis --> report
                 |-- unusual --> incident-search, policy-analysis --> synthesis --> report
                 |
                 |<-- every result, every error and every gap comes back here
                 |
                 |-- a gap in the report ------> one question to one subagent, then synthesis again
                 |-- a search that failed -----> below $10,000: go on, the report says what is missing
                                                 from $10,000: a person gets the claim
```

| Subagent | When the coordinator starts it | Its tools |
| --- | --- | --- |
| `incident-search` | An unusual claim: storm, flood, fire, theft, or something that doesn't fit | `search_incidents` |
| `policy-analysis` | Every claim | `read_policy`, `read_building` |
| `synthesis` | Last, for every claim | `write_report` |

| The old desk's mistake | What it does to the queue | What the coordinator does now |
| --- | --- | --- |
| The same three subagents for every claim | CL-301, a burst pipe, waits for an incident search | Judges first; a routine claim skips the search |
| The whole day's notes in every prompt | CL-301 is rated with the storm incidents of CL-303 | A brief built from this claim's own findings |
| One word for every failure | CL-305 goes to a person because of a search it could do without | An error with its kind, the query, the tries, what was found and what is still possible |

What `incident-search` can bring back, and how the report shows it:

| What happened | In the brief for `synthesis` | In the report |
| --- | --- | --- |
| It found incidents, or the archive has none | `incident-search found:` and its message | `policy and incidents` |
| The archive never answered | `incident-search: FAILED`, unknown | `policy only (incident-search failed)` |
| It was not started | `incident-search: not started`, and how the claim was judged | `policy only (routine claim, no search)` |

A subagent whose last message is empty counts as failed too: an empty finding would look like "nothing found". A search for a
kind of damage or an area that the archive doesn't know returns an error, not an empty list, for the same reason.

The old desk runs with scripted replies only. Its scripted `synthesis` uses every incident it is sent, to show what was in
the prompt; how often a real model is misled by that is not measured here. A `--live` run works through all four claims
with real Claude, about 40 calls.

**Remember:** the coordinator chooses who works, code decides what they are told, and nothing that failed looks like "nothing found".
