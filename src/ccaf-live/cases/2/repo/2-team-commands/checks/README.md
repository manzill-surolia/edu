# checks · Who can type which command, and what a fork keeps out

| File | Exam page | What it does |
| --- | --- | --- |
| `team_commands.py` | C2.2 | The program: both problems of the case study, before and after the fix |
| `discovery.py` | C2.2 | Finds a person's commands and skills, and says which file runs for a name |
| `typed_text.py` | C2.2 | Fills the typed words into a command's text; says which files an `@` line adds and what the two tool lists do |
| `forked_skill.py` | C2.2 | Runs the skill in its own conversation or in yours, and checks the summary |
| `read_tools.py` | | Glob, Grep and Read for `src/`. A bad input is an error that Claude can read |
| `config_files.py` | | Reads the part between the `---` lines, and `.gitignore` |

When two files have the same name, the first of these runs:

```
~/.claude/skills/  ->  .claude/skills/  ->  ~/.claude/commands/  ->  .claude/commands/  ->  Claude Code's own
```

| The two lists in a command | What the exam says | What it does today |
| --- | --- | --- |
| `allowed-tools` | Limits the command to these tools | Approves these calls ahead of time. All other tools still work, under your permission rules |
| `disallowed-tools` | | Blocks these tools while the command works |

Nothing here starts Claude Code or opens your own home folder.

**Remember:** before you rewrite a command that "doesn't work" for a teammate, check that the file is on their laptop.
