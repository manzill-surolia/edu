<!--
C2.5 · The project's memory for Claude Code: what a review in CI reports, and how serious each issue is
What it is for: Claude Code loads this file at the start of every session in this repository. The `claude -p` run of
.github/workflows/pr-review.yml is such a session, so the reviewer gets the team's rules without a word in the prompt.
Parts: the project, the team's standards, and the rules for a review (levels, what to report, two examples). The shape
of a review is not here: .claude/schemas/pr-review-schema.json fixes it. A run with --bare doesn't load this file.
-->
# Bike workshop bookings

The booking app of a bike workshop (`src/`: sign-in, bookings, PostgreSQL), and the CI job that has Claude review every
pull request (`.github/workflows/pr-review.yml`, `ci/`).

## Standards

- A value goes into SQL as a parameter (`$1`), never into the SQL text.
- Every async route is wrapped in `asyncRoute()`. It turns an error into an answer with status 500.
- An id that doesn't exist, or that belongs to somebody else, answers 404.

## Reviewing a pull request in CI

These rules are for a review of a pull request, in GitHub Actions (`claude -p`) or on a developer's computer.

<!-- Step 2: The schema only lists the four levels. Here the team says what each one means, so a level means the same in every review. -->
### Severity levels
- CRITICAL: a security hole that somebody can use, lost data, or an app that is down
- HIGH: a wrong result, an error nobody handles, a setting that weakens security
- MEDIUM: slow with real data, or hard to change later
- LOW: a small improvement

### What to report
- Bugs, security holes, and code that breaks a standard above.
- A problem in older code only when this pull request makes it matter. Give its own file and line.
- Not: anything a linter finds, names, or a pattern the whole project uses.

### Example: errors in an async route
- Not an issue: a route inside `asyncRoute()` without a try/catch. The wrapper handles the error.
- An issue (HIGH): `rows[0].total` when no row can come back. The customer gets a 500, and it should be a 404.

## Working on this project

- Run the review offline with `python -m ci.review_pr`. Run `python -m unittest` after every change.
- A new severity level or category goes into the schema and into this file. A test compares the levels.
- The faults in `src/` are there for the reviewer to find. Don't repair them. Never read or print `.env`.
