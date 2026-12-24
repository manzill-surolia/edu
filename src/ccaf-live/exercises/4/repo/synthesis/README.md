# synthesis · From findings to a report that shows its doubts

| File | What it does |
| --- | --- |
| `conflicts.py` | Gives every statement a status, sends a draft back once when it drops or invents a percentage, and marks the report if the second one does too |
| `report.py` | Prints one section per status, with both figures where sources disagree |
| `drafts.py` | Sends the findings to the synthesis subagent; one retry with the problems spelled out |

The subagent itself is defined in `subagents/synthesis.py`. This folder is about what goes in and what comes out: a conflict that a research subagent marked is named in the brief, and its sources must share one contested statement.

| Status | When | What the report must have |
| --- | --- | --- |
| `established` | Two or more sources point the same way | At least two sources |
| `contested` | Sources point different ways | Every figure, every source, and why they may differ |
| `single_source` | Only one source | That source |

**Remember:** when credible sources disagree, the disagreement is the finding. Report both, choose none.
