# backend · Where the documents come from

| File | What it does |
| --- | --- |
| `sources.py` | Two invented sources with 10 invented documents, in memory. `read()` sends them year by year and says how long each year took |

| Section | In the register | In the portal |
| --- | --- | --- |
| guidance | 5 documents, one for each year. 2022 is a big scan and takes 45 seconds | No such documents |
| payments | Nothing was ever published | No such documents |
| inspections | 3 documents, but our key has expired | Summaries of 2021 and 2023. 2024 is not there yet |

| What happens | What `read()` does |
| --- | --- |
| A year has no document | It sends an empty list for that year: a true answer |
| A year is slow | It says 45 seconds. The search stops at 30, so the years after it never arrive |
| The key has expired | `PermissionError` |
| There is no such file | `FileNotFoundError` |

Nobody waits: the seconds are numbers in the data.

**Remember:** the source knows four different things here. A search that returns `[]` for all of them has lost three.
