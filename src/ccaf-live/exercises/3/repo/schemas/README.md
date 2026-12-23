# schemas · The tool whose arguments are the data

| File | Exam page | What it does |
| --- | --- | --- |
| `study_record.py` | E3.1 | The `record_study` tool, used by every step |
| `with_confidence.py` | E3.5 | The same tool plus a score from 0 to 1 for each field |

| In the paper | In the schema | Example |
| --- | --- | --- |
| Always there | A plain type | `title` |
| May be missing | The type or null, still in `required` | `sample_size`, `funder` |
| One of a known list | An enum with `other`, plus a detail field | `study_type` |
| Any number of them | A list, which may be empty | `cited_works` |

**Remember:** a field that can't be null gets filled, whether the paper says it or not.
