# 07-skills · Topic 2.7

```
.claude/skills/release-notes/
  SKILL.md                    topic file: frontmatter + instructions
  reference.md                the house format, read only when SKILL.md says so
  scripts/collect_commits.py  the deterministic part: collect and group commits
```

How a skill runs (progressive disclosure):

1. At start-up only `name` and `description` of every skill are in context (a few dozen
   tokens each).
2. When a request matches the description ("write the release notes for 2.4"), Claude
   loads the body of SKILL.md. Typing `/release-notes` loads it directly.
3. The body tells Claude to run `scripts/collect_commits.py`: the script's code never
   enters context, only its output.
4. The body sends Claude to `reference.md` for the format; that file loads only now.

Where the folder lives decides who gets the skill:

| Location | Who |
| --- | --- |
| `~/.claude/skills/` | You, in every project |
| `.claude/skills/` | Everyone who clones the repo |
| A plugin's `skills/` folder | Every repo that installs the plugin |
| Managed settings / enterprise skill library | The whole organisation (enterprise deployment) |

Skills also exist on the Claude API (`container.skills`) and in claude.ai, with the same
SKILL.md format, so one skill can serve several surfaces.

Offline demo of the script: `python .claude/skills/release-notes/scripts/collect_commits.py --demo`
