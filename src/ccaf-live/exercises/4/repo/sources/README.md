# sources · What the team can read

| File | What it does |
| --- | --- |
| `web_pages.json` | Three invented studies. Two of them disagree about output on service desks |
| `documents.json` | Two invented internal documents: a staff survey and a mentoring review |
| `library.py` | Loads both files; `search_web()` and `read_document()` |
| `tools.py` | The same two functions as tools for Claude: name, description, strict schema |

Every page and document has a `source` (address or file name), a `title`, a `published` date and its `text`. The `.pdf` names are part of the pretence: there are no PDF files, only their text.

| Topic | Web pages | Documents |
| --- | --- | --- |
| Hybrid work and resignations | hybrid-trial | council-staff-survey.pdf |
| Remote work and output | remote-output, service-desk-panel | |
| Mentoring of new starters | | mentoring-review.pdf |

**Remember:** a search that finds nothing returns an empty list. That is an answer, not an error.
