# src · The Parcelo app

A small part of a parcel tracking shop, in TypeScript, where the team's software development with Claude Code happens. It is the code that `CLAUDE.md`, the rules, the commands and the tickets talk about.

| Part | What it does | Used by |
| --- | --- | --- |
| `server.ts` | Starts the API on port 3000 | |
| `api/` | Orders and shipping quotes, and `openapi.yaml` | `checks/path_rules.py`, `workflow/plan_or_direct.py` |
| `web/` | The parcel card and its colours | `checks/path_rules.py` |
| `refunds/` | A refund when a return arrives. It has a bug: one customer got two refunds | `workflow/long_sessions.py` |
| `jobs/` | The nightly report, and messages to partners | `workflow/plan_or_direct.py` |
| `shared/` | Database, HTTP, the carrier, log lines | `checks/path_rules.py`, `workflow/plan_or_direct.py` |
| `testing/` | Builders: test data with sensible defaults | `checks/path_rules.py` |

Tests sit next to the code they test: `orders.ts` and `orders.test.ts`. That is why the test rules are a path rule and not a `CLAUDE.md` per folder.

The scheduler that runs `jobs/` and the web page that shows the parcel card are not part of this repository.

```bash
pnpm install
pnpm vitest run
pnpm tsc --noEmit
pnpm start
```

Orders and refunds are saved in Postgres: set `DATABASE_URL` before `pnpm start` if you want to try them.

**Remember:** the Python programs in `checks/` and `workflow/` don't need any of this installed. They only read the files.
