# src · A small part of the team's app

A sports club's web app. The audit reads only the names of these files: it asks what Claude Code loads when Claude opens
one. Nothing here runs, so there is no `package.json`.

| Folder | What is in it | What loads when Claude opens a file there |
| --- | --- | --- |
| `components/` | `UserCard.tsx`, a member's card, and its test | For the test: `.claude/rules/testing.md` |
| `api/` | `users.js`, which answers GET /api/users/:userId, and its test | `.claude/rules/api-conventions.md`; for the test both rules |
| `reports/` | `monthly.ts`, one line about the month's payments, its test, and a `CLAUDE.md` (C2.1) | `src/reports/CLAUDE.md`; for the test `testing.md` too |

The tests sit beside the code, in three folders and with three endings: `.test.tsx`, `.spec.js` and `.test.ts`. One rule
covers them all.

**Remember:** ask where the files are. One folder: a `CLAUDE.md` in it. One kind of file in many folders: a rule with `paths`.
