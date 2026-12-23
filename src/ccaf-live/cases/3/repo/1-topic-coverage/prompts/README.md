# prompts · What the coordinator is told, in files

| File | Exam page | What it does |
| --- | --- | --- |
| `decomposition_template.md` | C3.1 | The first message for a topic: go through every angle, map, then start |
| `coordinator_before.md` | | The system prompt before the fix. It never says that the subtasks must cover the topic |
| `files.py` | | Reads these files and the agent files, and cuts off the comments |

| Prompt | Where it is | Changes with the topic? |
| --- | --- | --- |
| How the coordinator works | `.claude/agents/research-coordinator.md` | No: it is the system prompt |
| What to research now | `decomposition_template.md` | Yes: `{topic}` and `{angles}` are filled in |

**Remember:** "split the topic" asks for subtasks. "Go through every angle" asks for the whole topic.
