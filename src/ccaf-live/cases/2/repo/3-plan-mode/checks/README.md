# checks · What code can check, before and after the edits

| File | Exam page | What it does |
| --- | --- | --- |
| `plan_check.py` | C2.3 | Finds holes in a plan while nothing has changed yet |
| `contract.py` | C2.3 | Reads the 12 routes from the code, and compares them before and after a phase |

| `plan_check.py` asks | The first plan |
| --- | --- |
| Is every one of the 47 files in a phase? | `package.json` was forgotten |
| Does a shared part move no later than the first file that needs it? | `error-handler.js` and `require-admin.js` come too late |
| Does a phase that moves routes also change `app.js`? | Phases 1 and 2 don't |
| Does every phase run the tests of what it changes? | Only the last one does |

| `contract.py` reads for each route | Where it looks |
| --- | --- |
| The address, `GET /users/:id` | `src/api/*.js` |
| Who may call it | The guards between the address and the handler |
| Who answers its errors: `shared`, `own`, or the framework's `default` | The route's code, and the error handler in `src/app.js` |
| Express, Fastify, or not used at all | `use()` or `register()` in `src/app.js` |

It reads text and runs nothing. CORS, the log and the exact answers are the work of `npm test`.

**Remember:** a finding in the plan costs one sentence. The same finding after 47 files costs the work.
