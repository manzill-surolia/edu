# coordinator · Decides after an error, and names every gap

| File | Exam page | What it does |
| --- | --- | --- |
| `research.py` | C3.3 | The program: the coordinator's loop, its decisions, and the report |
| `recovery.py` | C3.3 | The tool `handle_subagent_error`, and the limits that code puts on a decision |
| `gaps.py` | C3.3 | `Section`: what was read, what is missing and why. The notes under the report come from it |
| `before.py` | C3.3 | The team before the fix, kept to compare: every failure is an empty success |

| Decision | When | What the program does |
| --- | --- | --- |
| `retry_with_modification` | A timeout | Starts a new subagent for fewer years |
| `use_alternative_source` | The source said no | Starts a new subagent for the other source |
| `proceed_with_partial` | Nothing helps any more, and there are documents | Goes on. The gap is named in the report |
| `escalate` | A person has to do something first | Goes on. The gap is named, with what to do |

| Code refuses | Because |
| --- | --- |
| A source that gave an error with `is_retryable` false | It will say no again |
| The same years or more, at a source that failed on them | Nothing has changed |
| Years that are there already | There is nothing to gain |
| A fifth search for one section | It has to end some time |
| `proceed_with_partial` without a document | There is nothing to go on with |

A section is finished when no year is missing, or when there is a decision. If the coordinator ends too early, it is asked once.

**Remember:** Claude chooses the way on. Code makes sure that the way can work, and that the gap stays visible.
