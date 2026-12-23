# session · One conversation with Claude, in a permission mode

| File | Exam page | What it does |
| --- | --- | --- |
| `migrate.py` | C2.3 | The program: the edit without a plan, then plan, review, phase 1 and check |
| `loop.py` | C2.3 | Calls Claude and runs its tools. The mode decides about a Write; an approved plan changes the mode |
| `claude_code.py` | C2.3 | The same request in Claude Code's own plan mode, through the Agent SDK. It never gets as far as an edit |
| `tools.py` | | Glob, Grep, Read, Write and `present_plan`, on a copy of the shop in memory |
| `prompts.py` | | The system prompt, with the rules from `CLAUDE.md` |
| `plan_file.py` | | Writes an approved plan as Markdown: the text of `plans/express-to-fastify.md` |
| `save_copy.py` | | Writes the shop after a run to `out/`, so that `npm test` can run there |

| Claude asks for | Mode `plan` | Mode `acceptEdits` |
| --- | --- | --- |
| Glob, Grep, Read | runs | runs |
| Write | blocked, with a hint to present the plan | runs without a question |
| `present_plan` | goes to the review | there is no plan to approve |

The mode counts from the start of a message. A Write in the same message as the plan is still blocked, because nobody had
read the plan when Claude asked for it. Claude Code is a little softer here: when Claude tries to edit in plan mode, it can
also ask you.

**Remember:** plan mode is a rule in the program around Claude, not a promise by Claude.
