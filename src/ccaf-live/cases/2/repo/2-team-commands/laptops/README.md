# laptops · Four people, four home folders

Each folder stands in for `~`, one person's home folder. In real life it is outside the repository, and git never sees
it. The check reads these folders; your own home folder is never opened.

| File | Exam page | What it is |
| --- | --- | --- |
| `dana/.claude/commands/review.md` | C2.2 | Dana's first `/review`, before the fix. It works for her and for nobody else |
| `ivy/.claude/commands/plain-words.md` | | Ivy's own command. It is about her taste, so her home folder is the right place |
| `team.py` | | The four laptops: `before()` and `after()` |

Ben and Omar have no folder here: they never saved a command at home. After the move Dana has none either.

If Dana had typed `git add ~/.claude/commands/review.md`, git would have refused: the file is outside the repository.

| Put a command in | When |
| --- | --- |
| `.claude/commands/` in the project | The team should do it the same way |
| `~/.claude/commands/` | It is for you alone, in all your projects |

**Remember:** "it works for me" says only that the file is on your laptop.
