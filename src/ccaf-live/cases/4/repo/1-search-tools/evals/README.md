# evals · How good was a search?

| File | Exam page | What it does |
| --- | --- | --- |
| `noise.py` | C4.1 | Says what each match of a text search is, with Python's own tokenizer. Needs no Claude |
| `questions.json` | | Five questions. `tool` is the one that fits, `name` what the question is about, `places` the right answer |

| Number | How it is counted | What it tells you |
| --- | --- | --- |
| Right tool | The first tool called is the one on the label | Did the descriptions do their work? |
| Right places | Matches that are on the list in `questions.json` | Is the answer complete? |
| Noise | Matches that are not on the list | How much has to be read for nothing? |

The places were written down by reading `codebase/teamcal/`, not by running `find_references`. If the tool made its own
list of right answers, it could never be wrong. JSON can't hold comments, so this file explains it.

**Remember:** a wrong pick is not an error. Count what came back, or you will not see it.
