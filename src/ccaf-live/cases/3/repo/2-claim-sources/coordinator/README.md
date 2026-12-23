# coordinator · Passes the work from one subagent to the next

| File | Exam page | What it does |
| --- | --- | --- |
| `pipeline.py` | C3.2 | The program: `before()` is the team that hands over prose, `after()` and `merge()` the team that hands over findings |

| | Before the fix | After the fix |
| --- | --- | --- |
| A research subagent is told | The topic and the documents | The topic, the domains, the documents and the fields of a finding |
| It hands over | A summary | Findings, each checked by code |
| Synthesis gets | Three summaries | Every finding with all its fields and an id |
| Synthesis returns | A text | Claims with the ids of their findings |
| A source in the report is written by | Nobody | Code, from the ids |

Whatever goes wrong ends up in `Outcome.notes`, under the report: a subagent that stopped early, a finding that was left out, a
source that was read but not used.

**Remember:** a subagent knows only what is in its prompt. What the coordinator leaves out, the subagent can't use.
