# src · The booking app of a bike workshop

The app after pull request 87. It is a small part of an app and nothing here runs, so there is no `package.json`.

| File | What it does |
| --- | --- |
| `api/auth.js` | Customers sign in and out |
| `api/bookings.js` | A customer's bookings: the list, and cancelling one |
| `lib/async-route.js` | `asyncRoute()` turns an error in a route into an answer with status 500 |
| `lib/db.js` | The connection to PostgreSQL |

The folders are `api/` (the routes) and `lib/` (what the routes share). The faults are here on purpose;
`pull_request/README.md` lists them.

**Remember:** don't repair the faults. The reviewer is meant to find them, and the scripted review names their lines.
