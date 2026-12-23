# provenance · Where each claim comes from

| File | Exam page | What it does |
| --- | --- | --- |
| `contract.py` | C3.2 | The format of a finding, and `check()`: which findings of a hand-over are accepted, and what is wrong with the others |
| `report.py` | C3.2 | `read_draft()` checks synthesis's draft, `write()` writes the sources under each claim, `traced()` counts |

The format itself is `.claude/schemas/structured_finding.json`. JSON can't hold comments, so here is what each field is for:

| Field | Why a finding needs it |
| --- | --- |
| `claim` | The fact, in one sentence |
| `evidence_excerpt` | The proof: whole sentences of the source, word for word, with the page if there is one |
| `source_url`, `source_document_name` | Where a reader finds it. For a document, the url is its file name |
| `source_type` | A journal, a regulator, an industry group or an advert: the same words weigh differently |
| `publication_date` | Without it, a change over time looks like a conflict. `null` when the source gives none |
| `confidence_level` | How sure the subagent is. That is its own guess: synthesis sees it, the report shows the source type instead. The one field that isn't required |
| `domain` | Which part of the topic it belongs to, so findings on one subject stand side by side |

| Synthesis does this | Code answers |
| --- | --- |
| A claim without a finding, or with an id that doesn't exist | Back: no finding behind it |
| A number that none of its findings has | Back: the number is in no finding |
| A finding under no claim | Back: this finding is in no claim |
| The same mistake in the third draft | The claim is taken out, the finding is printed under the report |

**Remember:** a claim without a finding is taken out, and a finding without a claim is shown. Neither goes unnoticed.
