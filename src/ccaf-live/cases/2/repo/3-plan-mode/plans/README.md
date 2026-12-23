# plans · Approved plans, as files

| File | Exam page | What it does |
| --- | --- | --- |
| `express-to-fastify.md` | C2.3 | The approved plan: the decisions, four phases with their files and tests, how a route moves, what must stay the same |

Claude Code writes the plans of plan mode into this folder, because `.claude/settings.json` says
`"plansDirectory": "./plans"`. Give a file a clear name and commit it when the plan is approved.

| A new session knows | Without the plan file | With `@plans/express-to-fastify.md` |
| --- | --- | --- |
| Which files belong to phase 2 | no | yes |
| That `authenticate.js` has two entrances for now | only if it looks | yes, and why |
| That the tests stay as they are | from `CLAUDE.md` | yes |

`python -m session.plan_file` prints the plan from `demo/plan-2.json`. A test compares it with this file.

**Remember:** the conversation ends, the file stays. A long migration needs its plan in the repository.
