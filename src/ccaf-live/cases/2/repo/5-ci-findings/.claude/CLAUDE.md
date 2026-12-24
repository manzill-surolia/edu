<!--
The project's memory for Claude Code: what a CI review reports, how serious.
  - Loaded by: Claude Code, at the start of every session in this repo.
  - The `claude -p` run of .github/workflows/pr-review.yml is one,
    so the reviewer gets the team's rules without a word in the prompt.
  - A run with --bare doesn't load this file.
  - Parts: the project, the standards, the rules for a review.
  - The shape of a review is in .claude/schemas/pr-review-schema.json.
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

<!-- Step 2: Update CLAUDE.md with CI/CD-specific instructions: say what each severity level means for this team.

The schema lets a review say CRITICAL, HIGH, MEDIUM or LOW but not what they mean, so one run could call a 500 that should be a 404 HIGH, and the next run LOW; written here, the levels mean the same in every review.

Good practice: write in CLAUDE.md what each severity level means for your team; a schema only lists the names, so without the meanings Claude has to guess them.
Bad practice: leaving the levels undefined: the same bug can be HIGH in one run and LOW in the next, so nobody can sort or block on them.

The claude -p run of the workflow loads this file like any session in this folder, so the reviewer gets the rules with no word in the prompt, and levels() in ci/review_pr.py reads both lists, so the run can show that these levels are the schema's.
-->
<!-- Each level is one line that starts with its name, the same four names as in .claude/schemas/pr-review-schema.json. -->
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
