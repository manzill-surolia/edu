# 06-slash-commands · Topic 2.6

```
.claude/commands/
  review.md       /review [path] [focus]   topic file: frontmatter, $ARGUMENTS, !`cmd`, @file
  fix-issue.md    /fix-issue 1234          a second command: issue -> failing test -> fix
```

Where a command file lives decides who gets it:

| Location | Scope | Shown as |
| --- | --- | --- |
| `.claude/commands/review.md` | Project, shared through git | `/review` (project) |
| `~/.claude/commands/review.md` | Personal, every project | `/review` (user) |
| `.claude/commands/git/review.md` | Subfolder namespaces the command | `/git:review` |
| A plugin's `commands/` folder | Every repo that installs the plugin | `/plugin-name:review` |

Distribution at scale: bundle commands (with skills, agents, hooks and MCP servers) in a
**plugin**, publish it in a plugin **marketplace** (a git repo with
`.claude-plugin/marketplace.json`), and let teams install it with `/plugin install`.
Organisations can pre-approve marketplaces in managed settings.

Commands and skills have converged: a skill folder `.claude/skills/review/SKILL.md` also
creates `/review`. Keep simple prompts as command files; use a skill when the job needs
supporting files or should trigger automatically.
