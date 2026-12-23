# Exercise 2: Configure Claude Code for a Team Development Workflow

Pinewood is a small campsite booking app with three developers: Alice, Ben, and Carla, who started today. This is their shared repository. It holds the app, the Claude Code setup the whole team gets by cloning it, and a check for every part of that setup.

| File or folder | What it does | Exam page |
| --- | --- | --- |
| `CLAUDE.md` | Coding standards and test conventions, for everyone | E2.1 |
| `.claude/settings.json` | Enforced for everyone: Claude's file tools can't read `.env`, and its commits wait for the typecheck | E2.1 |
| `.claude/rules/` | Rules for one area or file type: `api.md`, `testing.md`; `privacy.md` always loads | E2.2 |
| `.claude/skills/` | `impact/SKILL.md` becomes the command `/impact`, which works in its own context | E2.3 |
| `.mcp.json` | The team's MCP server, with its token taken from `${TRACKER_TOKEN}` | E2.4 |
| `home-example/` | What Alice and Ben have in their own `~`, and nobody else gets | E2.1, E2.4 |
| `workflow/` | Plan mode or direct execution, tried on three tickets | E2.5 |
| `checks/` | Programs that verify pages E2.1 to E2.4, each ending in PASS or FAIL lines | E2.1 to E2.4 |
| `mcp_servers/` | The team's ticket server, started by `.mcp.json` | E2.4 |
| `src/` | The booking app itself, in TypeScript, with its own tests | |
| `demo/` | Scripted Claude replies, so everything runs without a key | |
| `tests/` | One test file per exam page: `python -m unittest` | |

```
 shared: git clone gives it to everyone          personal: stays on one machine (home-example/)
 ------------------------------------------      ----------------------------------------------
 CLAUDE.md             every session             ~/.claude/CLAUDE.md    every project of yours
 .claude/settings.json enforced every time       ~/.claude.json         your own MCP servers
 .claude/rules/        when the path matches
 .claude/skills/       when you type /impact
 .mcp.json             the team's MCP servers
                        \                         /
                         one Claude Code session: both sides are added together
```

**Remember:** if the team needs it, commit it. If only you need it, keep it in your home folder.

## Run it

```bash
python -m checks.team_memory
```

That needs no key and costs nothing. The other pages: `checks.rule_loading`, `checks.skill_isolation`, `checks.server_scopes`, `workflow.plan_or_direct`.

`team_memory`, `rule_loading` and `server_scopes` work out from the files what Claude Code will load. `skill_isolation` and `plan_or_direct` play back scripted Claude replies on a copy of the app in memory.

## Run it with real Claude

1. `pip install -r requirements.txt`
2. Copy `.env.example` to `.env` (Windows: `copy .env.example .env`, Mac/Linux: `cp .env.example .env`)
3. Open `.env` and paste your key after `ANTHROPIC_API_KEY=`
4. `python -m checks.team_memory --live`

This starts real Claude Code through the Agent SDK, on a copy of the project in your temporary folder and with a pretend home folder. A sign-in in your own home folder isn't found there, so use a key in `.env`. `workflow.plan_or_direct --live` is the most expensive: nine sessions, each stopped at about $1.

## Open it in Claude Code

| File | What Claude Code does with it |
| --- | --- |
| `CLAUDE.md` | Reads it at the start of every session, together with your own `~/.claude/CLAUDE.md` |
| `.claude/rules/` | Loads `privacy.md` at the start, `api.md` and `testing.md` when it works on a matching file |
| `.claude/skills/impact/` | Offers the command `/impact`. The folder's name is the command's name |
| `.claude/settings.json` | Blocks its file tools from reading `.env`, where your key is. Runs the typecheck before Claude commits, and an error stops the commit (run `npm install` first) |
| `.mcp.json` | Offers the `tracker` server. You approve it once, because it starts a program on your machine |

Set `TRACKER_TOKEN` to any text, run `pip install mcp`, start `claude` in this folder and accept the `tracker` server. On Mac or Linux, also set `PYTHON=python3` if `python` isn't found. Then type:

| Command | Shows |
| --- | --- |
| `/context all` | Which CLAUDE.md files and rules loaded. The exam guide names `/memory`, which lists and opens them |
| `/mcp` | Which servers are connected |
| `/impact moment` | The skill: five lines come back, the search stays in the fork |

Let Claude change files in a copy of this folder: the checks expect the app with its three tickets still open.

## The app

`npm install`, then `npm test` and `npm run typecheck`. One test fails on purpose: that is ticket PW-31, the bug fix of page E2.5. `.gitignore` keeps the `node_modules/` folder that `npm install` makes out of git.
