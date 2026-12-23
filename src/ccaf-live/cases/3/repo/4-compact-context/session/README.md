# session · What a session keeps outside the context

| File | Exam page | What it does |
| --- | --- | --- |
| `compact.py` | C3.4 | Builds the summary from what a subagent really searched and saved, at most 500 tokens long |
| `manifest.py` | C3.4 | Writes the files with findings, keeps who covered what, and refuses a search that is done |

| In `projects/<session>/` | What it holds | Who reads it |
| --- | --- | --- |
| `web-search-1_findings_full.json` | Everything one subagent saved, with url, date and domain | Synthesis |
| `subagent_findings_manifest.json` | Every summary, what is covered, what is open | The program, and a new coordinator |
| `report.md` | The report with its sources | You |

| A domain is | When |
| --- | --- |
| covered | At least one finding is saved |
| open | There is none, and one kind of subagent hasn't looked |
| a gap | There is none, and both have looked. The report says so |

The format of a summary is `.claude/schemas/subagent_output_compact.json`. JSON can't hold comments, so here is what it is
for: `manifest.py` checks each saved summary against it when a session is opened again. A summary that doesn't fit, or whose
file is missing or has another number of findings, doesn't count. That work is done again.

**Remember:** a context can be lost at any time. A file can be read again.
