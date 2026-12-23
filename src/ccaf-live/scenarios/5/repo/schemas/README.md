# schemas · The shape of every answer

| File | Exam page | One item has |
| --- | --- | --- |
| `findings.json` | S5.1 | file, line, symbol, category, severity, issue, fix |
| `reported.json` | S5.2 | the id of a reported snippet, and why |
| `ratings.json` | S5.3 | a level: high, medium, low or none |
| `verdicts.json` | S5.4 | confirmed or rejected, and how sure |
| `earlier.json` | S5.5 | fixed or still_open. `review/rerun.py` adds it to `findings.json` |
| `tests.json` | S5.5 | a test's name, what it covers, its code |

`--json-schema` takes the schema's text, not a file name: `--json-schema "$(cat schemas/findings.json)"`.

**Remember:** a schema fixes the shape, not the truth. A finding can have every field and still be wrong.
