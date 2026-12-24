# Scenario 2: Code Generation with Claude Code

Parcelo is a made-up parcel tracking shop. Its team uses Claude Code for new code, refactoring, debugging and documentation. This is the team's repository: the app, the files that set up Claude Code for everyone, and the way the team works with it.

## Set up on your computer

1. Install **Python 3.10 or newer** from [python.org](https://www.python.org/downloads/). Check it in a terminal: `python --version` (Mac/Linux: `python3 --version`; use `python3` wherever this file says `python`).
2. Get the code: **Download code** on the page, unzip it, and open a terminal in the `ccaf-live-example2` folder.
3. Optional, so the packages stay inside this project: `python -m venv .venv`, then `.venv\Scripts\activate` (Windows) or `source .venv/bin/activate` (Mac/Linux).
4. `pip install -r requirements.txt` installs `anthropic` (the Claude API), which only `workflow.iterate --live` uses. The other runs and the tests need no package.
5. Run the first page (no key, no cost, the same output every time): `python -m checks.what_loads`. It reads this project's files and never calls Claude. The other pages: `python -m checks.path_rules`, `checks.commands_and_skills`, `workflow.plan_or_direct`, `workflow.iterate` (with scripted Claude replies) and `workflow.long_sessions`. After `workflow.long_sessions`, edit `src/refunds/refunds.ts` and `src/refunds/webhook.ts`, run it again, and see its advice change.
6. Run the tests: `python -m unittest` (offline, no key).
7. With real Claude: copy `.env.example` to `.env` (Windows: `copy .env.example .env`, Mac/Linux: `cp .env.example .env`), paste your key after `ANTHROPIC_API_KEY=`, then `python -m workflow.iterate --live`. It shows you the code Claude wrote and asks before it runs it. It is the only page that calls Claude: the other five only read files and have no `--live`. If you use the `ant` CLI, `ant auth login` works instead of the `.env` file ([quickstart](https://platform.claude.com/docs/en/cli-sdks-libraries/cli/quickstart)).
8. To see what Claude Code itself does with these files: install [Claude Code](https://code.claude.com/docs/en/setup) (Mac/Linux: `curl -fsSL https://claude.ai/install.sh | bash`, Windows PowerShell: `irm https://claude.ai/install.ps1 | iex`). Its type check after every edit needs [Node.js](https://nodejs.org/) and pnpm: `npm install -g pnpm`, then `pnpm install` in this folder (`pnpm vitest run` then runs the app's own tests). Then follow "Open it in Claude Code" below.

## Project structure

New to Python? `READING_PYTHON.md` explains the shortcuts this code uses, such as a for loop in brackets, each with a real line.

```text
ccaf-live-example2/
├── .claude/                            the team's Claude Code files: git shares them
│   ├── commands/                       slash commands: each file is a /command
│   │   ├── api/                        a sub-folder adds a prefix: /api:endpoint
│   │   │   └── endpoint.md             /api:endpoint: handler, zod schema, test, OpenAPI entry
│   │   ├── pr-check.md                 /pr-check: the read-only check before a pull request
│   │   ├── fix-issue.md                /fix-issue 412 high: fixes an issue test first ($0, $1)
│   │   └── changelog.md                /changelog: the next changelog entry, only you, on Haiku
│   ├── rules/                          standards that load by themselves, at launch or by paths
│   │   ├── testing.md                  every **/*.test.* file: one behaviour per test, builders
│   │   ├── api.md                      src/api/ and src/**/webhook.ts: async, zod, openapi.yaml
│   │   ├── react.md                    src/web/: function components, colours from theme.ts
│   │   └── security.md                 no paths, so every session: no addresses in logs, no secrets
│   ├── skills/                         skills: one folder with a SKILL.md each
│   │   ├── map-legacy/
│   │   │   └── SKILL.md                /map-legacy: maps legacy code in a subagent, can't edit
│   │   └── release/
│   │       └── SKILL.md                /release 1.4.0: changelog, tag, push; only you start it
│   └── settings.json                   enforced: no reading .env, a typecheck after every edit
├── checks/                             what Claude Code loads from these files; never calls Claude
│   ├── what_loads.py                   the memory files at launch and later, for Priya and Tom
│   ├── path_rules.py                   matches the files Claude opens with .claude/rules/
│   ├── commands_and_skills.py          who starts each command, what your words become
│   ├── config_reader.py                reads frontmatter, and what of a memory file reaches Claude
│   └── README.md
├── demo/                               sample data and scripted Claude replies, so no key is needed
│   ├── draft-rules/
│   │   └── jobs.md                     a draft rule with globs:, a field Claude Code ignores
│   ├── config_session.py               for checks/: who starts claude, files opened, words typed
│   ├── tickets.json                    four tickets for workflow/plan_or_direct.py
│   ├── weight_replies.py               for iterate.py: the task, our answers, scripted replies
│   ├── refund_session.py               for long_sessions.py: a sample report and /compact summary
│   └── README.md
├── docs/                               the team's standards that CLAUDE.md imports
│   ├── coding-standards.md             exports, dates, logs; CLAUDE.md imports it (hop 1)
│   ├── log-format.md                   the shape of a log line; coding-standards.md imports it
│   ├── pull-requests.md                what a pull request needs; CLAUDE.md imports it (hop 1)
│   └── README.md
├── home-example/                       a pretend ~, for the personal level
│   ├── priya/                          Priya's home folder; Tom, who just joined, has none
│   │   └── .claude/                    ~/.claude/ on her laptop: hers alone, git never sees it
│   │       ├── commands/
│   │       │   └── standup.md          /standup: her own command, in all her projects
│   │       ├── skills/
│   │       │   └── map-legacy/
│   │       │       └── SKILL.md        her old copy: it hides the team's /map-legacy, for her
│   │       └── CLAUDE.md               her CLAUDE.md, with a team standard Tom never gets
│   └── README.md
├── legacy/                             the old carrier feed, still live: ES5 callbacks, MySQL
│   ├── CLAUDE.md                       rules for this folder, loaded when Claude works in it
│   ├── feed.js                         entry point: a cron job calls runFeed() with the lines
│   ├── parse.js                        one line of the feed becomes an event
│   ├── store.js                        saves and reads events in the old MySQL database
│   ├── db.js                           the MySQL connection pool
│   └── README.md
├── src/                                the Parcelo app in TypeScript; the pages only read it
│   ├── api/
│   │   ├── app.ts                      the Express app: orders, quotes and the returns webhook
│   │   ├── orders.ts                   POST /orders: saves a parcel's delivery day
│   │   ├── orders.test.ts              its tests
│   │   ├── delivery-date.ts            checks a delivery date; PAR-101: a past one gets through
│   │   ├── quotes.ts                   GET /quotes: asks the carrier for prices on every call
│   │   └── openapi.yaml                the API's documentation, one entry per endpoint
│   ├── jobs/
│   │   ├── nightly-report.ts           uploads the nightly report (the old request package)
│   │   └── partner-webhook.ts          tells a partner's system about a parcel; retries for ever
│   ├── refunds/
│   │   ├── refunds.ts                  refund(): checks the ledger, calls the provider, saves
│   │   ├── webhook.ts                  POST /webhooks/returns: a return arrived, so refund it
│   │   ├── ledger.ts                   finds and saves refunds in Postgres
│   │   └── provider.ts                 sends the refund to the payment provider
│   ├── shared/
│   │   ├── db.ts                       the Postgres pool (DATABASE_URL)
│   │   ├── http.ts                     getJson() on the old request package
│   │   ├── carrier.ts                  tracks a parcel at the carrier
│   │   ├── log.ts                      one log line: level, event and parcelId, nothing else
│   │   └── log.test.ts                 its test
│   ├── testing/
│   │   └── builders.ts                 test data with defaults: aParcel, aRequest, aResponse
│   ├── web/
│   │   ├── ParcelCard.tsx              the parcel card a customer sees
│   │   ├── ParcelCard.test.tsx         its test
│   │   └── theme.ts                    the card's colours
│   ├── server.ts                       starts the API on port 3000
│   └── README.md
├── tests/                              one test file per page: python -m unittest (6 files)
├── workflow/                           how the team works with Claude Code
│   ├── notes/
│   │   ├── refund-bug.md               Claude's scratchpad: the exact facts a summary loses
│   │   └── fingerprints.json           what src/refunds/ looked like on Monday evening
│   ├── plan_or_direct.py               plan mode, direct execution or Explore, for 4 tickets
│   ├── iterate.py                      interview, examples, tests; failures go back until all pass
│   ├── long_sessions.py                two days on one bug: Explore, notes, /compact, resume, fork
│   └── README.md
├── .env.example                        copy to .env and paste your key (only for --live)
├── .gitignore                          keeps .env, CLAUDE.local.md and node_modules/ out of git
├── CLAUDE.md                           the team's standards, read at the start of every session
├── CLAUDE.local.md                     Priya's own notes for this project; not in git
├── claude_env.py                       the switch between scripted replies and real Claude (--live)
├── explain.py                          prints the # lines above each step, so a run explains itself
├── READING_PYTHON.md                   how to read the Python here
├── package.json                        the app's packages and scripts: start, test, typecheck
├── requirements.txt                    the package for --live: anthropic
├── tsconfig.json                       TypeScript settings for src/
└── README.md                           this file
```

## How it works

```
start claude          ~/.claude/CLAUDE.md -> CLAUDE.md + docs/ + rules without paths -> CLAUDE.local.md
open a file           legacy/feed.js      -> legacy/CLAUDE.md
                      src/api/orders.ts   -> .claude/rules/api.md
                      ParcelCard.test.tsx -> .claude/rules/react.md + testing.md
type a command        /pr-check           -> .claude/commands/pr-check.md becomes the prompt
                      /fix-issue 412 high -> $0 is 412, $1 is high: positions count from 0
                      /map-legacy legacy/ -> a subagent reads, only its answer comes back
```

**Remember:** `CLAUDE.md` is for standards that always apply, a path rule for one kind of file, a skill for a task you start. What must be certain goes in `.claude/settings.json`.

## Open it in Claude Code

| File | What Claude Code does with it |
| --- | --- |
| `CLAUDE.md` | Reads it at the start of every session, together with the files it imports from `docs/` |
| `CLAUDE.local.md` | Reads it too. It is one person's file, so `.gitignore` keeps it out of git |
| `legacy/CLAUDE.md` | Reads it when Claude works on a file in `legacy/` |
| `.claude/rules/` | `security.md` at the start; the others when Claude opens a file that matches their `paths` |
| `.claude/commands/` | Offers `/pr-check`, `/fix-issue`, `/changelog`, and `/api:endpoint` from the file in `commands/api/`, in the `/` menu. `/changelog` runs only when you type it, on Haiku. How names and arguments work: [skills docs](https://code.claude.com/docs/en/skills) |
| `.claude/skills/` | Offers `/map-legacy`, which runs in a subagent, and `/release`, which only you can start |
| `.claude/settings.json` | Runs a test file (`pnpm vitest run ...`) and the type check without asking, stops Claude's file tools from reading `.env`, and type-checks after every edit. Run `pnpm install` first (step 8), or that hook reports errors |

`/pr-check`, `/fix-issue`, `/changelog` and `/map-legacy` use git, and the download isn't a git repository. Make one first:

```bash
git init -b main
git add .
git commit -m "start"
claude
```

Type `/context all` to see which files were loaded. Change a line in `legacy/feed.js` before you type `/pr-check`, so that there is something to check. `/fix-issue` also reads the issue with `gh issue view`, so it needs the [GitHub CLI](https://cli.github.com/) and a repository on GitHub.
