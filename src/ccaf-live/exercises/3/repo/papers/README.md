# papers · What the pipeline reads

| Path | Used by | What it holds |
| --- | --- | --- |
| `gaps/` | E3.1, E3.2 | One complete paper, and two that leave things out |
| `few_shot/` | E3.3 | The two worked examples for the prompt, each with a reason |
| `layouts/` | E3.3 | Four other papers to test on, one for each mix of formats |
| `library.py` | E3.1 to E3.3 | Loads the three folders |
| `corpus.py` | E3.4, E3.5 | Makes 100 papers in four document types. Two have a long appendix, which the scripted batch treats as too long for the context window (real Claude reads them whole, so a `--live` run never splits them) |

Each folder has its papers as `.txt` files and a `labels.json`. `gold` in there is the record a careful person made from that text. `null` means the paper doesn't say. In `few_shot/` and `layouts/`, `format` names the paper's citation style and layout. In `few_shot/labels.json`, `why` is the reason that `extraction/few_shot.py` puts into the prompt next to each example. JSON can't hold a comment, so this paragraph explains these files; `library.py` loads them.

| Format | Inline citations | Bibliography |
| --- | --- | --- |
| Narrative | `few_shot/office-plants.txt`, `layouts/inline-narrative.txt` | `layouts/bibliography-narrative.txt` |
| Table | `layouts/inline-table.txt` | `few_shot/quiet-rooms.txt`, `layouts/bibliography-table.txt` |

**Remember:** without labels you can't tell a good extraction from a confident one.
