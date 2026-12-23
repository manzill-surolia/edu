# checks · What does Claude Code load from this project?

| File | Exam page | What it does |
| --- | --- | --- |
| `what_loads.py` | S2.1 | Lists the memory files at launch and later, for Priya and for Tom, and what the settings enforce |
| `path_rules.py` | S2.2 | Matches the files Claude opens with the rules in `.claude/rules/` |
| `commands_and_skills.py` | S2.3 | Shows who can start each command, what the words you type become, and what `context: fork` keeps out |
| `config_reader.py` | | Reads the frontmatter of rule, command and skill files, and the part of a memory file that reaches Claude |

| You want | Put it in | Loads |
| --- | --- | --- |
| A preference or standard for the whole project | `CLAUDE.md`, or a rule without `paths` | At launch |
| A standard for one folder | A `CLAUDE.md` in that folder | When Claude works in there |
| A standard for a file type in many folders | A rule with `paths` | When a file matches |
| A task you start now and then | A skill or command | When you or Claude start it |
| Your own taste | `~/.claude/CLAUDE.md` | At launch, only for you |
| Something Claude must never do | A `deny` rule in `.claude/settings.json` | It doesn't: Claude Code itself blocks the call |
| Something that must run every time | A hook in `.claude/settings.json` | It doesn't: Claude Code itself runs it |

These programs work out from the files what Claude Code does with them. They never call Claude. To see the real thing, start `claude` in the project and type `/context all`.

**Remember:** ask who needs it (you or the team), when it must load, and whether it must be certain. `CLAUDE.md` is a request, settings are enforced.
