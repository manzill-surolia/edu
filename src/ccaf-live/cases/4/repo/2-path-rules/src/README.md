# src · Part of a gym's old web app

Three areas, eight folders, and each test beside the file it tests. The program reads these files. It doesn't run
them, so there is no `package.json`.

| Area | Folder | Files | The rule its test gets |
| --- | --- | --- | --- |
| Frontend: React, function components and hooks | `components/` | `Button.tsx`, `Button.test.tsx` | `testing-frontend.md` |
| | `pages/` | `Profile.tsx`, `Profile.test.tsx` | `testing-frontend.md` |
| | `hooks/` | `useUser.ts`, `useUser.test.ts` | `testing-frontend.md` |
| API: Express, async handlers and middleware | `api/` | `routes/users.js`, `routes/users.test.js` | `testing-api.md` |
| | `routes/` | `health.js`, `health.test.js` | `testing-api.md` |
| | `middleware/` | `requireUser.js`, `requireUser.test.js` | `testing-api.md` |
| Database: Sequelize, model classes | `models/` | `User.js`, `User.test.js` | `testing-database.md` |
| | `db/` | `connection.js`, `addUsers.js`, `addUsers.test.js` | `testing-database.md` |

The same model, `User`, is in two kinds of test. `api/routes/users.test.js` puts a mock in its place.
`models/User.test.js` runs the real one on an empty database in memory. Both are right for their area.

**Remember:** the tests of one area sit in two or three folders. A pattern follows them, a file in one folder can't.
