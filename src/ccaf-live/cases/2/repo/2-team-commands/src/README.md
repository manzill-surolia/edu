# src · The loan desk app

A town library lends books, films and magazines. The commands work on this code. It is a small part of an app and nothing
here runs, so there is no `package.json`.

| File | What it does |
| --- | --- |
| `server.ts` | Starts the API with its three routes |
| `index.tsx` | Starts the page |
| `api/loans.ts` | A member borrows an item |
| `api/reservations.ts` | A member asks for an item that is out |
| `api/reminders.ts` | What a member has to bring back soon |
| `components/LoanForm.tsx` | The form at the desk |
| `lib/due-date.ts`, `lib/due-date.test.ts` | The day an item has to be back, and one test |
| `lib/db.ts` | The connection to the database |

These faults are here on purpose:

| Fault | The command that should find it |
| --- | --- |
| The member look-up by card is written in all three routes | `/analyze-codebase` |
| `handleSubmit` in `LoanForm.tsx` has no catch, so the form waits for ever without a network | `/review src/components/LoanForm.tsx` |
| The three routes don't check the body of a request | `/review src/api/loans.ts` |
| Films, magazines and the move from Sunday to Monday have no test | `/test:missing src/lib/due-date.ts dueDate` |

**Remember:** try a new command on code whose faults you know. Then you can tell whether it finds them.
