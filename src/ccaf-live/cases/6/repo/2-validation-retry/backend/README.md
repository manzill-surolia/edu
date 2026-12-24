# backend · What happens to a record

| File | What it does |
| --- | --- |
| `store.py` | The saved figures (`SAVED`) and the reports that wait for a person (`WAITING`), in memory |

| A person gets | So that |
| --- | --- |
| `why` | they know what to decide |
| `problems` | they see the figures that don't fit |
| `claude_read` | they start from the last record, with Claude's flags |
| `retries` | they know that asking again was tried |

`save()` keeps only the three figures and refuses a record with a gap. It can't check the sum against the report: here the
report is no longer at hand.

**Remember:** a wrong figure that was saved looks like any other. Check it while the report is still there.
