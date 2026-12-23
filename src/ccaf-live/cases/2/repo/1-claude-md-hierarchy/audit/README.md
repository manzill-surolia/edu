# audit · Who gets each team standard?

| File | Exam page | What it does |
| --- | --- | --- |
| `who_gets_it.py` | C2.1 | The program: counts who has the standards before the fix, checks the move, and counts again |
| `memory_loader.py` | C2.1 | Works out what Claude Code loads on one machine: at the start, and when Claude opens a file |
| `standards.py` | C2.1 | Compares the lead's old list with what each person gets: by topic, word for word |

```
machines/team.py: a home folder + a copy of the repository
        |
        v
at_launch()  ~/.claude/CLAUDE.md -> .claude/CLAUDE.md -> rules without paths -> CLAUDE.local.md
        |
        v
on_open("src/api/users.js")  the folder's CLAUDE.md, and the rules whose paths match
        |
        v
who_gets()  for each topic: which people have every line of it?
```

Nothing here starts Claude Code or reads your own home folder. A file that `.gitignore` lists counts as missing, because
a teammate's clone doesn't have it.

**Remember:** before you rewrite a standard that Claude doesn't follow, check that it was loaded at all.
