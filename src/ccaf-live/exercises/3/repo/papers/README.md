# papers · What the pipeline reads

| Path | Used by | What it holds |
| --- | --- | --- |
| `gaps/` | E3.1, E3.2 | One complete paper, and two that leave things out |
| `few_shot/` | E3.3 | The two worked examples for the prompt, each with a reason |
| `layouts/` | E3.3 | Four other papers to test on, one for each mix of formats |
| `library.py` | E3.1 to E3.3 | Loads the three folders |
| `corpus.py` | E3.4, E3.5 | Makes 100 papers in four document types; two are far too long |

Each folder has its papers as `.txt` files and a `labels.json`. `gold` in there is the record a careful person made from that text. `null` means the paper doesn't say.

| Format | Inline citations | Bibliography |
| --- | --- | --- |
| Narrative | `few_shot/office-plants.txt`, `layouts/inline-narrative.txt` | `layouts/bibliography-narrative.txt` |
| Table | `layouts/inline-table.txt` | `few_shot/quiet-rooms.txt`, `layouts/bibliography-table.txt` |

**Remember:** without labels you can't tell a good extraction from a confident one.
