# choose · Plan mode or direct execution?

| File | Exam page | What it does |
| --- | --- | --- |
| `survey.py` | C2.3 | Reads `src/` and `package.json`: which files are tied to Express, which files hold a piece of text, and which shared parts a file needs |
| `mode.py` | C2.3 | Chooses `plan` or `direct` with the reasons, and writes the command to type |

What `survey.py` finds for the migration:

| Kind | Files | Why they are tied to Express |
| --- | --- | --- |
| Tests | 29 | They start the whole shop through `src/testing/shop.js` |
| Route files | 8 | `express.Router()`: 12 routes |
| Shared handlers | 6 | `(req, res, next)`, or the package `cors`: they run for many routes |
| Set-up | 4 | `src/app.js`, `src/server.js`, `src/testing/shop.js`, `package.json` |

A route file names `authenticate.js`, but no route file names `error-handler.js`. It only calls `next(err)`. So one file
alone doesn't show the part that all 12 routes share; `needs()` adds it.

**Remember:** two questions decide. Is something undecided? How many files would a wrong start cost?
