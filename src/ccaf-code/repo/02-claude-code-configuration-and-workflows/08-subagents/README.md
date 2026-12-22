# 08-subagents · Topic 2.8

```
.claude/agents/
  security-reviewer.md   topic file: read-only reviewer, its own context window
  test-runner.md         runs the suite and returns only the failures
```

| Location | Scope |
| --- | --- |
| `.claude/agents/` | Project (shared through git) |
| `~/.claude/agents/` | Personal, every project |
| A plugin's `agents/` folder | Every repo that installs the plugin |
| `--agents '{...}'` JSON on the CLI, or `agents=` in the Agent SDK | One session / one program |

Manage them with `/agents`. Claude delegates automatically when a task matches an agent's
`description`; you can also ask by name ("use the security-reviewer agent").

Subagent vs. skill vs. command, in one table:

| | Own context window? | Who starts it | Best for |
| --- | --- | --- | --- |
| Subagent | Yes | Claude (by description) or you | Reading-heavy side work whose details the main thread doesn't need |
| Skill | No, adds instructions to the current context | Claude (by description) or `/name` | Reusable procedures with scripts and reference files |
| Slash command | No | You, by typing `/name` | Saved prompts you run on demand |
