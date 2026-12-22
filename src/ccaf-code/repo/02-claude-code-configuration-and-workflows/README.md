# Domain 2 · Claude Code Configuration & Workflows (20%)

This folder is laid out the way a real repository configures Claude Code. Each numbered
folder is one syllabus topic; inside it you find the files Claude Code actually reads
(`CLAUDE.md`, `.claude/settings.json`, `.claude/commands/`, `.claude/skills/`,
`.claude/agents/`, `.claude/hooks/`) next to a README that explains them.

| Topic | Folder / file | What it shows |
| --- | --- | --- |
| 2.1 | `01-architecture/execution_model.md` | The agent loop, the tool system and the permission layers |
| 2.2 | `02-project-setup/session_continuity.sh` | `/init`, `--continue`, `--resume`, `/compact`, `/clear` |
| 2.3 | `03-claude-md-hierarchy/` | Managed, user, project, local and subdirectory CLAUDE.md |
| 2.4 | `04-path-rules/` | `.claude/rules/*.md` with `paths:`, Read deny rules (no `.claudeignore`) |
| 2.5 | `05-team-claude-md/CLAUDE.md` | A team CLAUDE.md that is short, specific and checkable |
| 2.6 | `06-slash-commands/.claude/commands/review.md` | A custom slash command with frontmatter and `$ARGUMENTS` |
| 2.7 | `07-skills/.claude/skills/release-notes/SKILL.md` | A skill: description as trigger, scripts, progressive disclosure |
| 2.8 | `08-subagents/.claude/agents/security-reviewer.md` | A read-only subagent with its own context window |
| 2.9 | `09-hooks/.claude/hooks/guard.py` | A PreToolUse hook and the exit-code contract (0 / 2 / other) |
| 2.10 | `10-hook-patterns/hook_patterns.py` | Logging, formatting, notification and test-gate hooks |
| 2.11 | `11-agent-sdk/sdk_session.py` | Claude Agent SDK: query(), ClaudeSDKClient, resume |
| 2.12 | `12-ci-cd/.github/workflows/claude-review.yml` | `claude -p` in GitHub Actions with a JSON gate |

> Heads-up: the course description mentions `.claudeignore`, but lecture 3B.04 clarifies
> there is no `.claudeignore`. Exclusion is done with `Read(...)` deny rules in
> `settings.json` (see 2.4).

## The one idea behind the whole domain

Claude Code has two kinds of configuration:

- **Guidance** (CLAUDE.md, rules, skills, command prompts, subagent prompts). The model
  reads it and usually follows it. It can be forgotten, misread or argued away.
- **Enforcement** (permission rules in settings.json, hooks, `--allowedTools`, sandbox).
  The harness applies it in code, every time, whatever the model "wants".

Exam questions in this domain very often reduce to: *is this a job for guidance or for
enforcement?* Anything that must never happen belongs in enforcement.

## Running the examples

- Files that run offline (no API key, no Claude Code needed):
  - `09-hooks/.claude/hooks/guard.py` (pipe event JSON into it)
  - `10-hook-patterns/hook_patterns.py --demo`
  - `07-skills/.claude/skills/release-notes/scripts/collect_commits.py --demo`
  - `12-ci-cd/ci_gate.sh --demo`
- `11-agent-sdk/sdk_session.py` needs `pip install claude-agent-sdk`, Claude Code and a login.
- `02-project-setup/session_continuity.sh` prints the commands by default; `--run` executes them.
