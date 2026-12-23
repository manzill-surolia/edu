# demo · What the audit is tried on

| File | Used by |
| --- | --- |
| `ticket.py` | `audit/who_gets_it.py` and the tests: one ticket, and the four files Claude opens for it |
| `shortcut.md` | The same two: a project file with one line, an import of `~/.claude/CLAUDE.md` |

The shortcut looks like a quick fix. But `~` is the home folder of whoever starts Claude Code: the lead gets the lead's
file, Ana gets her own, and the others get nothing. Claude Code also asks each person before it loads a file from outside
the project. An import from a home folder is for your own notes.

There are no scripted Claude replies here, because this project never calls Claude.

**Remember:** a path that starts with `~` means something else on every machine.
