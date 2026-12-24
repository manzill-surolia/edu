# api · The code under review

| File | What it holds |
| --- | --- |
| `app.js` | The Express 5 app: the staff check, then every route, then the error middleware |
| `db.js` | One `query()` that sends values apart from the SQL text |
| `models/user.js` | In `models/`: a model that checks its own input |
| `routes/customers.js` | In `routes/`: a route as the team writes it, without try/catch |
| `package.json` | Express 5. With Express 4 the first convention would be false |

Nothing here is started. The pull requests in `evals/pull_requests/` add files to it, and it is the proof that
`CONVENTIONS.md` says the truth:

| Convention | Where you can see it |
| --- | --- |
| Errors go to the error middleware | The last `app.use` in `app.js`, and `express` 5 in `package.json` |
| Models check their input | `create()` in `models/user.js` |
| `app.js` checks the login | `app.use('/api', requireStaff)` in `app.js` |

**Remember:** a convention that isn't true hides real bugs. In Express 4 an error in an `async` handler doesn't reach the
middleware: the request gets no answer, and Node stops the process.
