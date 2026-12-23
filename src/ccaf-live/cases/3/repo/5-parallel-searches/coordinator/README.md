# coordinator · Starts the subagents, closes the gaps, publishes

| File | Exam page | What it does |
| --- | --- | --- |
| `research.py` | C3.5 | The program. `Research` is the coordinator's loop: it runs the calls of a reply and publishes the report |
| `spawning.py` | C3.5 | The tools `Agent` and `publish_report`, and `held_back()`: which calls of a reply may start |
| `coverage.py` | C3.5 | What the report has to cover, what is still open, and `not_yet()`: why it can't go out now |
| `clock.py` | C3.5 | The time line: pretend seconds for the scripted run, threads and measured seconds for `--live` |
| `before.py` | C3.5 | The team before the fix, kept to compare: the old instructions and no checks |

| Does it need a result that isn't there yet? | Then |
| --- | --- |
| A search for an area: no | All four in one reply |
| A search for a gap: not from another search | All gaps in one reply |
| Synthesis: yes, all findings | A reply of its own, after the searches |
| `publish_report`: yes, the last draft | A reply of its own, after synthesis |

| Claude does this | Code answers |
| --- | --- |
| Sends one search and leaves the others for later | An error that names the missing ones. Nothing starts |
| Starts synthesis next to a search, or while a gap is open | An error for that call. A complete set of searches still runs |
| Publishes while a gap has had no search | An error that names the gap |
| Publishes a report that is older than a finding | An error: start synthesis again |
| Searches again for something that is done | An error for that call |

If several searches still start one after another, the docs name two usual reasons: results sent back in a message each,
and `disable_parallel_tool_use` set in `tool_choice`
([parallel tool use](https://platform.claude.com/docs/en/agents-and-tools/tool-use/parallel-tool-use)).

**Remember:** one question decides it: does this subagent need the result of another one? If not, start both now.
