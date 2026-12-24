# Exercise 2: Configure Claude Code for a Team Development Workflow

Pinewood is a small campsite booking app with three developers: Alice, Ben, and Carla, who started today. This is their shared repository. It holds the app, the Claude Code setup the whole team gets by cloning it, and a check for every part of that setup.

## Set up on your computer

1. Install **Python 3.10 or newer** from [python.org](https://www.python.org/downloads/). Check it in a terminal: `python --version` (Mac/Linux: `python3 --version`; use `python3` wherever this file says `python`).
2. Get the code: **Download code** on the page, unzip it, and open a terminal in the `ccaf-exercise2` folder.
3. Optional, so the packages stay inside this project: `python -m venv .venv`, then `.venv\Scripts\activate` (Windows) or `source .venv/bin/activate` (Mac/Linux).
4. `pip install -r requirements.txt` installs `claude-agent-sdk` (starts real Claude Code for `--live`, and brings Claude Code with it), `mcp` (the team's tracker server and Alice's forecast server) and `anthropic` (the Claude API client that `claude_env.py` can return; the pages here start Claude Code instead). The offline runs need none of them.
5. Run the first page offline (no key, no cost, the same output every time): `python -m checks.team_memory`. The other pages: `python -m checks.rule_loading`, `checks.skill_isolation`, `checks.server_scopes`, `workflow.plan_or_direct`. Each ends in PASS or FAIL lines. `team_memory`, `rule_loading` and `server_scopes` work out from the files what Claude Code will load for each person. `skill_isolation` and `plan_or_direct` play back scripted Claude replies on a copy of the app in memory.
6. Run the tests: `python -m unittest` (offline, no key).
7. With real Claude: copy `.env.example` to `.env` (Windows: `copy .env.example .env`, Mac/Linux: `cp .env.example .env`), paste your key after `ANTHROPIC_API_KEY=`, then `python -m checks.team_memory --live`. It prints the offline run first, then starts real Claude Code once per person (3 short sessions). Every page's `--live` starts real Claude Code through the Agent SDK, on a copy of the project in your temporary folder and with a pretend home folder, so nothing of yours is read or changed. A sign-in in your own home folder isn't found there, so use a key in `.env`. `workflow.plan_or_direct --live` is the most expensive: nine sessions, each stopped at about $1.
8. To use the team's setup yourself, install [Claude Code](https://code.claude.com/docs/en/setup) (Mac/Linux: `curl -fsSL https://claude.ai/install.sh | bash`, Windows PowerShell: `irm https://claude.ai/install.ps1 | iex`) and [Node.js](https://nodejs.org/), then run `npm install` in this folder (the app and the commit hook's typecheck need it). Then start `claude` here: see **Open it in Claude Code** and **The app** below.

## Project structure

New to Python? `READING_PYTHON.md` explains the shortcuts this code uses, such as a for loop in brackets, each with a real line.

```text
ccaf-exercise2/
├── .claude/                              the team's Claude Code setup, shared by git clone
│   ├── commands/
│   │   ├── ticket.md                     /ticket PW-31: reads the ticket, says plan mode or direct
│   │   └── test-first.md                 /test-first: a bug fix that starts with a failing test
│   ├── rules/
│   │   ├── api.md                        API conventions; loads for files in src/api/ only
│   │   ├── testing.md                    test conventions; loads for any *.test.* file
│   │   └── privacy.md                    no guest details in logs; no paths: loads every session
│   ├── skills/
│   │   └── impact/
│   │       └── SKILL.md                  /impact: what a change affects; forked, can't edit
│   └── settings.json                     enforced: no reading .env, a typecheck before a commit
├── checks/                               programs that check each part of the setup: PASS or FAIL
│   ├── team_memory.py                    which CLAUDE.md files and commands reach each person
│   ├── rule_loading.py                   which rules load for which file
│   ├── skill_isolation.py                /impact keeps its search in the fork and can't edit
│   ├── server_scopes.py                  the team's server and Alice's at once; no secret
│   ├── team.py                           the team, the file paths, a rule's or skill's settings
│   ├── stand_in.py                       scripted runs: a small Claude Code on a copy in memory
│   ├── claude_code.py                    --live: real Claude Code on a copy, with a pretend home
│   ├── log_instructions.py               --live hook: logs each CLAUDE.md or rule that loads
│   └── README.md
├── demo/                                 scripted Claude replies and pretend environments (3 files)
├── home-example/                         each person's home folder (~), not shared; Carla has none
│   ├── alice/
│   │   ├── .claude/
│   │   │   ├── CLAUDE.md                 her ~/.claude/CLAUDE.md: her own preferences
│   │   │   └── commands/
│   │   │       └── diff-first.md         her own /diff-first command, in all her projects
│   │   ├── tools/
│   │   │   └── forecast_server.py        her experimental MCP server: a weather forecast
│   │   ├── .claude.json                  her ~/.claude.json: adds her forecast server
│   │   └── README.md
│   ├── ben/
│   │   └── .claude/
│   │       └── CLAUDE.md                 his ~/.claude/CLAUDE.md: explain each change plainly
│   └── README.md
├── mcp_servers/                          the team's MCP server, started by .mcp.json
│   ├── tracker_server.py                 get_ticket; refuses to work without TRACKER_TOKEN
│   ├── tickets.json                      the three tickets, PW-31 to PW-33, that get_ticket serves
│   └── README.md
├── src/                                  the booking app in TypeScript, with its tests: npm test
│   ├── api/
│   │   ├── bookings.ts                   checks a booking request and prices it
│   │   └── bookings.test.ts              a booking without dates is refused
│   ├── lib/
│   │   ├── nights.ts                     counts the nights: one too many (ticket PW-31)
│   │   ├── nights.test.ts                fails until PW-31 is fixed
│   │   └── price.ts                      2400 cents a night
│   ├── ui/
│   │   └── BookingForm.tsx               asks for the two dates and shows the price
│   └── README.md
├── tests/                                one test file per page: python -m unittest (5 files)
├── workflow/                             how the team works with Claude Code: plan, or go direct
│   ├── plan_or_direct.py                 three tickets: picks a mode, then does each both ways
│   └── README.md
├── .env.example                          copy to .env and paste your key (only for --live)
├── .gitignore                            keeps .env, node_modules/ and personal settings out of git
├── .mcp.json                             the team's tracker server; its token from ${TRACKER_TOKEN}
├── CLAUDE.md                             the team's memory: commands, coding and test standards
├── claude_env.py                         reads .env; the switch between scripted and real (--live)
├── explain.py                            prints the # lines above each step: a run explains itself
├── READING_PYTHON.md                     how to read the Python here
├── package.json                          the app's packages and its scripts: npm test, typecheck
├── requirements.txt                      the packages for --live and the MCP servers
├── tsconfig.json                         TypeScript settings for src/, used by npm run typecheck
└── README.md                             this file
```

## How it works

```
 shared: git clone gives it to everyone          personal: stays on one machine (home-example/)
 ------------------------------------------      ----------------------------------------------
 CLAUDE.md             every session             ~/.claude/CLAUDE.md    every project of yours
 .claude/settings.json enforced every time       ~/.claude/commands/    your own commands
 .claude/rules/        when the path matches     ~/.claude.json         your own MCP servers
 .claude/skills/       when you type /impact
 .claude/commands/     when you type /ticket
 .mcp.json             the team's MCP servers
                        \                         /
                         one Claude Code session: both sides are added together
```

**Remember:** if the team needs it, commit it. If only you need it, keep it in your home folder.

## Open it in Claude Code

| File | What Claude Code does with it |
| --- | --- |
| `CLAUDE.md` | Reads it at the start of every session, together with your own `~/.claude/CLAUDE.md` |
| `.claude/rules/` | Loads `privacy.md` at the start, `api.md` and `testing.md` when it works on a matching file |
| `.claude/skills/impact/` | Offers the command `/impact`. The folder's name is the command's name |
| `.claude/commands/` | Offers `/ticket` and `/test-first`. A file's name is the command's name. Your own `~/.claude/commands/` adds yours, and wins on the same name |
| `.claude/settings.json` | Blocks its file tools from reading `.env`, where your key is. Runs the typecheck before Claude commits, and an error stops the commit (run `npm install` first) |
| `.mcp.json` | Offers the `tracker` server. You approve it once, because it starts a program on your machine |

`.claude/settings.json` can't hold comments, so here is what its parts do:

| Part | What it does |
| --- | --- |
| `permissions.deny`: `Read(./.env)` | Claude's file tools refuse to read `.env`, and so do shell commands Claude Code recognizes, such as `cat .env`. `grep -r` or a script can still open it. For an operating-system limit on shell commands, turn on the sandbox and turn off its unsandboxed retry |
| `hooks.PreToolUse`, `matcher` | Runs the handlers before each call of the Bash or the PowerShell tool. On Windows without Git Bash, Claude commits with PowerShell |
| `if` | Narrows a handler to `git commit`, written as a permission rule: `Bash(git commit *)` |
| `>&2`, `[Console]::Error.Write` | Send the typecheck's errors to stderr: that is the text Claude sees when the hook blocks |
| `exit 2` | Stops the commit. Another exit code is the hook's own failure: on Mac, Linux or with Git Bash the commit goes through; on Windows without Git Bash it can be blocked instead |
| `shell` | Each handler is written for one shell. The PowerShell one says `powershell`. Without `shell`, a hook runs in bash (`sh` on Mac and Linux), or in PowerShell on Windows without Git Bash |

Set `TRACKER_TOKEN` to any text, start `claude` in this folder and accept the `tracker` server (it needs `mcp`, from step 4). On Mac or Linux, also set `PYTHON=python3` if `python` isn't found. Then type:

| Command | Shows |
| --- | --- |
| `/context all` | Which CLAUDE.md files and rules loaded (`/memory` lists and opens them) |
| `/mcp` | Which servers are connected |
| `/impact moment` | The skill: at most five lines come back, the search stays in the fork |
| `/ticket PW-31` | A team command: reads the ticket with the tracker's tool, then says plan or direct |

Let Claude change files in a copy of this folder: the checks expect the app with its three tickets still open.

## The app

`npm install`, then `npm test` and `npm run typecheck`. One test fails on purpose: that is ticket PW-31, the bug fix that `workflow/plan_or_direct.py` does both ways. `.gitignore` keeps the `node_modules/` folder that `npm install` makes out of git.
