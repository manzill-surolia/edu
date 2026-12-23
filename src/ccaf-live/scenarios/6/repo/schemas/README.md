# schemas · The shape of a record

| File | Exam page | What it does |
| --- | --- | --- |
| `tools.py` | S6.1 | The strict tools: one per document type (and one for anything else), or one for every type |
| `fields.py` | S6.2 | Every field once, with room for null, `other` and `unclear` |

| The document ... | The record says |
| --- | --- |
| doesn't have the value | `null` |
| is a kind nobody listed | `other`; for a document type, what it is goes in `doc_type_detail` |
| has the value, but it can't be settled (a bare `$`) | `unclear` |

One tool per type or one tool with a `doc_type` field: both work. With one per type, Claude's choice of tool is the answer to "what is this?". With one tool, there is one schema to test, batch and route. `to_record()` gives both the same shape, because a ledger wants one.

**Remember:** every key is in `required`, so it is always there. The null type is what lets its value be missing.
