# prompts · What each subagent is told, in files

| File | Exam page | What it does |
| --- | --- | --- |
| `coordinator_subagent_context.md` | C3.2 | The coordinator's prompt for each subagent, one part per name |
| `before_the_fix.md` | | The two system prompts before the fix. They ask for a summary and never for a source |
| `files.py` | | Reads these files and the agent files, cuts off the comments, fills in the words in braces |

| What a subagent gets | Where it is | Changes with the topic? |
| --- | --- | --- |
| How it works | `.claude/agents/<name>.md` | No: it is the system prompt |
| What to do now | Its part of `coordinator_subagent_context.md` | Yes: topic, domains, documents, findings |
| The format of its reply | `.claude/schemas/structured_finding.json` | Only the list of domains |

**Remember:** "summarize what you found" asks for prose. "Hand over findings with these fields" asks for the sources too.
