# Scenario 2: Code Generation with Claude Code

Parcelo is a made-up parcel tracking shop. Its team uses Claude Code for new code, refactoring, debugging and documentation. This is the team's repository: the app, the files that set up Claude Code for everyone, and the way the team works with it.

| Folder | What it does | Exam page |
| --- | --- | --- |
| `CLAUDE.md`, `docs/` | The team's standards, and the files they import | S2.1 |
| `.claude/rules/` | Standards that load only for matching files | S2.2 |
| `.claude/commands/`, `.claude/skills/` | `/pr-check`, `/fix-issue`, `/api:endpoint`, `/changelog`, `/map-legacy` and `/release` | S2.3 |
| `.claude/settings.json` | A deny rule and a hook, which Claude Code enforces | S2.1 |
| `checks/` | Programs that show what Claude Code loads from those files | S2.1, S2.2, S2.3 |
| `workflow/` | Plan or edit directly, iterate with tests, keep long sessions reliable | S2.4, S2.5, S2.6 |
| `src/` | The app: orders, quotes, refunds, the parcel card (TypeScript) | |
| `legacy/` | The old carrier feed, with its own `CLAUDE.md` | S2.1, S2.3 |
| `home-example/` | A pretend `~`, for the personal level | S2.1, S2.3 |
| `demo/` | Sample tickets and scripted Claude replies, so everything runs without a key | |
| `tests/` | One test file per exam page: `python -m unittest` | |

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

## Run it

```bash
python -m checks.what_loads
```

No key, no cost, the same output every time. The other pages: `checks.path_rules`, `checks.commands_and_skills`, `workflow.plan_or_direct`, `workflow.iterate`, `workflow.long_sessions`.

## Run it with real Claude

`workflow.iterate` can call the Claude API. The other programs only read files and have no `--live`.

1. `pip install -r requirements.txt`
2. Copy `.env.example` to `.env` (Windows: `copy .env.example .env`, Mac/Linux: `cp .env.example .env`)
3. Open `.env` and paste your key after `ANTHROPIC_API_KEY=`
4. `python -m workflow.iterate --live`

It shows you the code Claude wrote and asks before it runs it. If you already use the `ant` CLI, `ant auth login` works instead of steps 2 and 3 ([quickstart](https://platform.claude.com/docs/en/cli-sdks-libraries/cli/quickstart)).

## Open it in Claude Code

| File | What Claude Code does with it |
| --- | --- |
| `CLAUDE.md` | Reads it at the start of every session, together with the files it imports from `docs/` |
| `CLAUDE.local.md` | Reads it too. It is one person's file, so `.gitignore` keeps it out of git |
| `legacy/CLAUDE.md` | Reads it when Claude works on a file in `legacy/` |
| `.claude/rules/` | `security.md` at the start; the others when Claude opens a file that matches their `paths` |
| `.claude/commands/` | Offers `/pr-check`, `/fix-issue`, `/changelog`, and `/api:endpoint` from the file in `commands/api/`, in the `/` menu. `/changelog` runs only when you type it, on Haiku. How names and arguments work: [skills docs](https://code.claude.com/docs/en/skills) |
| `.claude/skills/` | Offers `/map-legacy`, which runs in a subagent, and `/release`, which only you can start |
| `.claude/settings.json` | Runs the test and typecheck commands without asking, stops Claude's file tools from reading `.env`, and typechecks after every edit. Run `pnpm install` first, or that hook reports errors |

`/pr-check`, `/fix-issue`, `/changelog` and `/map-legacy` use git, and the download isn't a git repository. Make one first:

```bash
git init -b main
git add .
git commit -m "start"
claude
```

Type `/context all` to see which files were loaded. Change a line in `legacy/feed.js` before you type `/pr-check`, so that there is something to check.
