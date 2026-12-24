# schemas · The shape of every answer

| File | One item has |
| --- | --- |
| `findings.json` | file, line, symbol, category, severity, issue, fix |
| `reported.json` | the id of a reported snippet, and why |
| `ratings.json` | a level: high, medium, low or none |
| `verdicts.json` | confirmed or rejected, and how sure |
| `earlier.json` | fixed or still_open. `review/rerun.py` adds it to `findings.json` |
| `tests.json` | a test's name, what it covers, its code |

`--json-schema` takes the schema's text, not a file name: `--json-schema "$(cat schemas/findings.json)"`.

**Remember:** a schema fixes the shape, not the truth. A finding can have every field and still be wrong.
