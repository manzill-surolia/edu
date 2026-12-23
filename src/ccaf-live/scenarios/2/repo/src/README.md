# src · The Parcelo app

A small part of a parcel tracking shop, in TypeScript. It is the code that `CLAUDE.md`, the rules, the commands and the tickets talk about.

| Part | What it does | Used by exam page |
| --- | --- | --- |
| `server.ts` | Starts the API on port 3000 | |
| `api/` | Orders and shipping quotes, and `openapi.yaml` | S2.2, S2.4 |
| `web/` | The parcel card and its colours | S2.2 |
| `refunds/` | A refund when a return arrives. It has a bug: one customer got two refunds | S2.6 |
| `jobs/` | The nightly report, and messages to partners | S2.4 |
| `shared/` | Database, HTTP, the carrier, log lines | S2.2, S2.4 |
| `testing/` | Builders: test data with sensible defaults | S2.2 |

Tests sit next to the code they test: `orders.ts` and `orders.test.ts`. That is why the test rules are a path rule and not a `CLAUDE.md` per folder.

The scheduler that runs `jobs/` and the web page that shows the parcel card are not part of this repository.

```bash
pnpm install
pnpm vitest run
pnpm tsc --noEmit
pnpm start
```

Orders and refunds are saved in Postgres: set `DATABASE_URL` before `pnpm start` if you want to try them.

**Remember:** the exam pages don't need any of this installed. They only read the files.
