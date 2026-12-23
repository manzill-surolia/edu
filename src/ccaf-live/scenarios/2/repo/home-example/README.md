# home-example · A pretend `~`, to show the personal level

`priya/` stands in for the home folder on Priya's laptop. In real life these files are outside the project and git never sees them. The programs in `checks/` read them from here; your own home folder is never opened.

| File | In real life | What it shows |
| --- | --- | --- |
| `priya/.claude/CLAUDE.md` | `~/.claude/CLAUDE.md` | S2.1 A team standard that sits in one person's file |
| `priya/.claude/skills/map-legacy/` | `~/.claude/skills/map-legacy/` | S2.3 An old copy that hides the team's skill |
| `priya/.claude/commands/standup.md` | `~/.claude/commands/standup.md` | S2.3 A command of her own, in all her projects and nobody else's |

Tom, who just joined, has no folder here: on his new laptop `~/.claude/CLAUDE.md` doesn't exist.

**Remember:** everything under `~/.claude/` is yours alone. What the team needs belongs in the project.
