# backend · The pretend web and the pretend website

| File | What it does |
| --- | --- |
| `library.py` | 13 invented sources on AI regulation in healthcare, each with a region and the seconds it takes to read. `search()` finds up to 3 |
| `website.py` | `PUBLISHED`, the reports that readers can see. `publish()` takes whatever it gets |

| A search about | Finds | Takes |
| --- | --- | --- |
| devices | R-01, R-02 (US), R-03 (UK) | 2:00 |
| patient data | R-04 (US), R-05, R-06 (UK) | 2:30 |
| liability | R-07 (US), R-08 (UK) | 1:30 |
| daily use | R-09, R-10 (US) | 2:00 |
| a search that names the EU | R-11, R-12, R-13 (EU) | 1:30 |

The four areas together take 8 minutes, and one draft of synthesis takes 1 more (`subagents/synthesis.py`). That is how the
old way gets to the case study's 9 minutes. The numbers are written down here, nobody measured them.

The EU sources speak of conformity and oversight, not of approval or patients. So the four searches work well and still
bring no EU source.

**Remember:** a search finds what its words ask for. Only the finished picture shows which part nobody asked for.
