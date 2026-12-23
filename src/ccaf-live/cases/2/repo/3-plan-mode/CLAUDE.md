<!--
C2.3 · The project's memory for Claude Code: when to plan first, and what a migration must not change
What it is for: Claude Code reads this file at the start of every session in this folder, in plan mode and in every
other mode. session/prompts.py sends the same rules to Claude in the program's own small copy of plan mode.
What it can't do: it doesn't put a session into plan mode. You do that, with --permission-mode plan or Shift+Tab.
Parts: plan or edit, the rules of the shop's code, how a phase of a plan is done, how to run and test.
-->
# Web shop API

`src/` is the shop's API: Node.js, Express, Mongoose. The Python folders decide between plan and direct execution, and
check a plan and its phases.

## Plan first, or edit at once

- Something is undecided, or 5 files or more change together: ask for a plan and wait until it is approved.
- One clear change: write or change its test first, then edit. A plan would only repeat the request.

## The shop's code

- Every route answers `{ success: true, data }`. On an error it answers `{ success: false, error: { code, message } }`,
  and only `src/middleware/error-handler.js` writes that answer. A route throws, or hands the error on.
- `authenticate` and `requireAdmin` stand between the address and the handler of a route, where you can see them.
- Each file in `src/api/` is brought in by its own line in `src/app.js`.
- The tests call the shop over HTTP. In a migration they stay as they are: they compare the old shop with the new one.
- A new package goes into `package.json`. No new files in a migration.

## A phase of a plan

- Approved plans are kept in `plans/`. Do one phase, change only its files, then stop.
- A shared part keeps an entrance for Express until the last route that uses it has moved.
- After a phase `npm test` passes. Then commit, then the next phase.

## Run and test

- `python -m session.migrate` (scripted replies) and `python -m unittest`. Never read or print `.env`.
