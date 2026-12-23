# coordinator · Maps the topic, starts the subagents, writes the report

| File | Exam page | What it does |
| --- | --- | --- |
| `research.py` | C3.1 | The program: `Research` is the coordinator's loop. `mapped=False` is the loop before the fix |
| `topic_map.py` | C3.1 | The angles, the tool `think_about_decomposition`, and the checks `read_map()` and `check_calls()` |
| `coverage.py` | C3.1 | The state of every domain, the note under the report, and the count by label |

| Claude does this | Code answers |
| --- | --- |
| Hands in a map that skips an angle, or has one subject in two domains | An error that names the angle or the subject. Nothing starts |
| Starts subagents without a map | An error: hand in a map first |
| Sends Agent calls that forget a domain of the map | An error for every call. None of them starts |
| Hands in a later map without an accepted domain | An error: that domain is gone |
| Leaves an angle out and says why | Accepted. The reason goes into the note under the report |

| State of a domain in the note | What happened |
| --- | --- |
| In the report | Its subagent found something, and the report cites it |
| Researched, but the report doesn't use it | There are findings, and the report left them out |
| Searched, nothing found | The subagent searched and has no finding |
| No result, the subagent stopped early | For example `max_tokens`, or it never searched |
| Not researched | No subagent worked on it |

**Remember:** check the split before you pay for the research. Afterwards a missing domain is easy to overlook.
