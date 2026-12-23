# Exercise 2: Configure Claude Code for a Team Development Workflow

Pinewood is a small campsite booking app with three developers: Alice, Ben, and Carla, who started today. The five
steps set up Claude Code for the team, one part at a time, and check that each part does what it should.

| Step | What it shows |
| --- | --- |
| `step1_project_memory.py` | E2.1 A project CLAUDE.md that reaches the whole team |
| `step2_path_rules.py` | E2.2 Rules that load only for matching files |
| `step3_forked_skill.py` | E2.3 A skill that runs in its own context |
| `step4_mcp_servers.py` | E2.4 A shared MCP server and a personal one, side by side |
| `step5_plan_or_direct.py` | E2.5 Plan mode or direct execution: three tasks, both ways |

- `team-project/` is the repository the team shares: its code, `CLAUDE.md`, `.claude/rules/`, `.claude/skills/`,
  `.mcp.json`, and in `tools/` the team's MCP server and the hook that records which instruction files load.
- `home-example/` holds a pretend home folder for Alice and for Ben. Carla has none. Your own `~` is never read or changed.
- `team.py` has the helpers the steps share. It also starts real Claude Code for `--live`.

## Run it

```bash
python step1_project_memory.py
```

That needs no key and costs nothing. Steps 1, 2 and 4 work out from the files what Claude Code will load. Steps 3 and 5
play back scripted Claude replies on the real project files.

## Run it with real Claude

1. `pip install -r requirements.txt`
2. Copy `.env.example` to `.env` (Windows: `copy .env.example .env`, Mac/Linux: `cp .env.example .env`)
3. Open `.env` and paste your key after `ANTHROPIC_API_KEY=`
4. `python step1_project_memory.py --live`

This starts real Claude Code through the Agent SDK, on a copy of `team-project/` in your temporary folder and with a
pretend home folder. A sign-in in your own home folder isn't found there, so use a key in `.env`. Step 5 is the most
expensive: nine sessions, each stopped at about $1.

To try the setup by hand, copy `team-project/` to a folder of its own, start `claude` in it, and type `/context all`
(which files loaded), `/mcp` (which servers) or `/impact moment` (the skill).
