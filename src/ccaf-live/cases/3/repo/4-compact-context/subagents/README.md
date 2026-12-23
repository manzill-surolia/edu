# subagents · What they read and think stays here

| File | Exam page | What it does |
| --- | --- | --- |
| `research.py` | C3.4 | One research subagent: searches its domains, saves findings, hands over a summary |
| `runner.py` | C3.4 | The loop that runs any subagent in a conversation of its own |
| `synthesis.py` | C3.4 | Opens the files with the full findings and writes the report |

| Tool | Who has it | What it does |
| --- | --- | --- |
| `search` | web-search, document-analysis | Returns whole pages on one of the domains it was given |
| `save_findings` | web-search, document-analysis | Adds findings to this subagent's file. Only a page it has read can be a source |
| `read_findings` | synthesis | Opens one file, and only one that the manifest names |

```
search -> pages -> save_findings -> the file ----------------+
                        |                                    v
                        +-> code counts -> summary       synthesis
                                             |
                                             v
                                       the coordinator
```

A subagent that wants to end too early is told once what is missing. Whatever it says at the end, the summary comes from the
file: an empty last reply loses nothing, and "there is nothing" without a search counts as unfinished.

**Remember:** save while you read. What is only in a subagent's context is gone when it ends.
