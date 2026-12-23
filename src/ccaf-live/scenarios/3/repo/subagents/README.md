# subagents · Four roles, each in a conversation of its own

| File | Exam page | What it does | Tools |
| --- | --- | --- | --- |
| `runner.py` | S3.1 | The loop that runs one subagent: starts empty, returns one message | |
| `search.py` | | web-search: published evidence on one subtopic | `search_web` |
| `documents.py` | | document-analysis: exact numbers from the cities' PDFs | `read_document` |
| `synthesis.py` | S3.3 | synthesis: conclusions with checked numbers, plus open questions | `verify_fact` |
| `report_writer.py` | S3.6 | report-writer: plain sentences with finding ids; code adds the sources | none |
| `team.py` | | The four by name | |

| Known at the start | Not known |
| --- | --- |
| Its own system prompt | The coordinator's conversation |
| The prompt the coordinator wrote | What the other subagents found |
| Its own tools | What it found itself in an earlier call |

Claude Code can also resume a finished subagent (`SendMessage`) or give it persistent memory (the `memory` field). The code here does neither, and these four have no `memory` field.

The same four are in `.claude/agents/` for Claude Code: `name`, `description` and `tools` at the top, the prompt below.

**Remember:** isolation works both ways. The subagent sees less, and the coordinator's context stays small.
