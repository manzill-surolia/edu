<!--
C5.1 · The team's conventions: what a reviewer can't know from the diff
What it is for: it tells people and Claude how this API works, so a normal pattern isn't reported as a bug.
Who reads it: .claude/CLAUDE.md imports it (its last line), so it goes wherever the review standards go.
Parts: one section per convention. Each must be true in api/: a false one would hide real bugs.
-->
# Conventions of this API

## Errors go to the error middleware

The API runs on Express 5. When an `async` route handler fails, Express passes the error to the error middleware at
the end of `api/app.js`. It logs the error and answers. So a route handler has no try/catch of its own.

It catches only what the handler waits for. A promise without `await` is outside it, and so is everything in `jobs/`.

## Models check their input

`User.create(data)` and the other models keep only the fields they know, and throw an error with status 400 when one is
missing or wrong. A route passes `req.body` on as it is.

## app.js checks the login

`api/app.js` runs `requireStaff` before every route under `/api`. Those routes don't repeat it. Pages outside `/api` are
public.
