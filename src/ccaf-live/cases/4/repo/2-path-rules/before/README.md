# before · The old set-up, one file for everything

| File | Exam page | What it does |
| --- | --- | --- |
| `CLAUDE.md` | C4.2 | The project's `CLAUDE.md` before the change: the app, then the test conventions of all three areas |

The program reads this folder as if it were the project's folder. Claude Code itself doesn't load the file when a
session starts in the project, because it is in a sub-folder.

The three sets give three answers to one question, "Do I mock here?":

| Set | What it says |
| --- | --- |
| Frontend | Mock the hook or request that loads the data |
| API | Mock the models. An API test never opens a database |
| Database | Never mock a model. Run the real one on SQLite in memory |

Each answer is right for its own area. For a file of another area it is wrong.

**Remember:** a heading helps the reader of a file. It doesn't stop the rest of the file from loading.
