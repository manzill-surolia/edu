<!--
D3.1 · The first day of a new developer
For people, not for Claude: no CLAUDE.md imports this page. It says what your Claude Code session should load, so you
can see on the first day that you have the team's standards. memory/who_gets_what.py reads both lists of part 2 and
compares them with what loads. So a new rule or import that belongs in a list needs its line here, or the tests fail.
-->
# Your first day

## 1. Get the code

Clone the repository, open a terminal in its folder and start `claude`. That is all: the team's standards come with the
clone. Your own `~/.claude/CLAUDE.md` is for your taste. You don't need one to start.

## 2. See what loaded

Type `/context all`. `CLAUDE.md` and `.claude/CLAUDE.md` have to be in the list under **Memory files**. These files load
at the start; the last two are imported:

- `CLAUDE.md`
- `.claude/CLAUDE.md`
- `docs/error-contract.md`
- `docs/commits.md`

Ask Claude to read these files, one after the other. Each one brings in more:

| Ask Claude to read | This loads now |
| --- | --- |
| `src/components/BuyButton.test.tsx` | `.claude/rules/react-components.md`, `.claude/rules/react-testing.md` |
| `src/api/handlers/create_order.py` | `.claude/rules/api-handlers.md`, `.claude/rules/database-queries.md` |
| `src/database/orders.py` | `src/database/CLAUDE.md`, `docs/migrations.md` |
| `infra/main.tf` | `.claude/rules/terraform.md` |

To get a list of every rule that loads, start with `claude --settings rules/log-loaded-rules.json`. `rules/README.md` says more.

Type `/`. The team's commands are in the list: `/summarize-pr`, `/new-migration`, `/codebase-scan`, `/refactor-imports`. Two more are for
the pipeline: `/review-pr` and `/missing-tests`.

## 3. Something is missing

- Is the file on your laptop, and is it up to date? Run `git pull`.
- Does the path fit the patterns under `paths:` in the rule? A pattern starts from the project's folder.
- Do you have a standard that your neighbour doesn't have? Then it is in your home folder. Move it into the project.
