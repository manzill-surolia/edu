# subagents · Two kinds, each with one job

| File | Exam page | What it does |
| --- | --- | --- |
| `runner.py` | C3.5 | The loop that runs one subagent in a conversation of its own |
| `search.py` | C3.5 | web-search: one area or region, the tool `search_web`, findings with their sources |
| `synthesis.py` | C3.5 | synthesis: the report, and its gaps in the field `coverage_gaps` |

| Subagent | Gets | Hands over |
| --- | --- | --- |
| web-search | One area or one region | Findings: a claim, the source's id and its region |
| synthesis | All findings, and what the report has to cover | Statements with source ids, and the gaps |

```
"The report has no EU sources, by the way."            a sentence: easy to read past
{"note": "I found no EU sources.", "missing": "EU"}    a field: coordinator and code can act on it
```

A finding counts only if a search of this subagent returned its source. A subagent that was cut off, refused or never
searched hands over an error, not an empty result.

**Remember:** synthesis names a gap and doesn't fill it. It has no search tool, so it could only fill it from memory.
