# Scenario 2: Code Generation with Claude Code

A team that builds Parcelo, a made-up parcel tracking shop, uses Claude Code for new code, refactoring, debugging and
documentation. The folders hold real configuration files. Each `run.py` reads the files beside it and shows what Claude
Code would load or do, and why.

| Page | What it shows |
| --- | --- |
| `01_claude_md/` | S2.1 CLAUDE.md levels and `@path` imports, and the rules a new teammate never gets |
| `02_path_rules/` | S2.2 Rules in `.claude/rules/` that load only for matching files |
| `03_commands_and_skills/` | S2.3 A project command, and a skill that runs in a subagent with `context: fork` |
| `04_plan_or_direct/` | S2.4 Plan mode, direct execution or the Explore subagent for four tickets |
| `05_iterate.py` | S2.5 Interview, input/output examples and tests first |
| `06_long_sessions/` | S2.6 Explore, notes, `/compact`, resume and fork |

`config_reader.py` reads the frontmatter of rule, command and skill files. `claude_env.py` holds the settings for page 5,
the only page that calls Claude.

The folders named `home` stand in for `~`. The scripts never read your real home folder.

## Run it

```bash
python 01_claude_md/run.py
```

No key, no cost, the same output every time. The other pages run the same way.

## Try the files in Claude Code

```bash
cd 01_claude_md/project
claude
```

Then type `/context all` to see which memory files were loaded. Do the same in `02_path_rules` to try the rules.

`/pr-check` and `/map-legacy` in `03_commands_and_skills` use git, and the download isn't a git repository. Make one:

```bash
cd 03_commands_and_skills
git init -b main
git add .
git commit -m "start"
claude
```

Change a line in `legacy/feed.js` before you type `/pr-check`, so that there is something to check.

## Run it with real Claude

Page 5 can call the Claude API. The other pages only read files and have no `--live`.

1. `pip install -r requirements.txt`
2. Copy `.env.example` to `.env` (Windows: `copy .env.example .env`, Mac/Linux: `cp .env.example .env`)
3. Open `.env` and paste your key after `ANTHROPIC_API_KEY=`
4. `python 05_iterate.py --live`

Page 5 shows you the code Claude wrote and asks before it runs it.

If you already use the `ant` CLI, `ant auth login` works instead of steps 2 and 3
([quickstart](https://platform.claude.com/docs/en/cli-sdks-libraries/cli/quickstart)).
