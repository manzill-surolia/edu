# findings · A claim never travels without its source

| File | What it does |
| --- | --- |
| `attribution.py` | Checks that every statement cites real findings, and builds the citations |
| `schema.py` | What research and synthesis must return, as JSON schemas |
| `collect.py` | Runs the research subagents, and compares each excerpt and date with its source |

A research subagent also returns `conflicts`: the sources that disagree, and what may explain it. `synthesis/conflicts.py` uses them.

`synthesis/drafts.py` sends the findings to the synthesis subagent.

| Part of a finding | Field | Who may change it |
| --- | --- | --- |
| content | `claim` | Synthesis may reword it |
| content | `evidence` | Nobody: it is compared word for word with the source |
| metadata | `source`, `published` | Nobody: the citation is built from it |

**Remember:** a schema makes sure the source field is there. Only a comparison with the source shows that it is right.
