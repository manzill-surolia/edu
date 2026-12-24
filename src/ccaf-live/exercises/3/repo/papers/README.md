# papers · What the pipeline reads

| Path | Used by | What it holds |
| --- | --- | --- |
| `gaps/` | `extraction/extract.py`, `validation/retry.py` | One complete paper, and two that leave things out |
| `few_shot/` | `extraction/few_shot.py` | The two worked examples for the prompt, each with a reason |
| `layouts/` | `extraction/few_shot.py` | Four other papers to test on, one for each mix of formats |
| `library.py` | `extraction/`, `validation/` | Loads the three folders |
| `corpus.py` | `batch/`, `review/` | Makes 100 papers in four document types. Two have a long appendix, which the scripted batch treats as too long for the context window (real Claude reads them whole, so a `--live` run never splits them) |

Each folder has its papers as `.txt` files and a `labels.json`. `gold` in there is the record a careful person made from that text. `null` means the paper doesn't say. In `few_shot/` and `layouts/`, `format` names the paper's citation style and layout. In `few_shot/labels.json`, `why` is the reason that `extraction/few_shot.py` puts into the prompt next to each example. JSON can't hold a comment, so this paragraph explains these files; `library.py` loads them.

| Format | Inline citations | Bibliography |
| --- | --- | --- |
| Narrative | `few_shot/office-plants.txt`, `layouts/inline-narrative.txt` | `layouts/bibliography-narrative.txt` |
| Table | `layouts/inline-table.txt` | `few_shot/quiet-rooms.txt`, `layouts/bibliography-table.txt` |

**Remember:** without labels you can't tell a good extraction from a confident one.
