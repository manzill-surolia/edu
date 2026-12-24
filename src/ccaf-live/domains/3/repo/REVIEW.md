<!--
REVIEW.md: the team's rules for code review, and nothing else.
  - Code Review and /code-review read it; ci/ appends it to the prompt.
  - This header goes to Claude too: the file is passed as it is.
  - Repository review instructions: they tune what automated code
    review flags and skips.
-->
# Review instructions

## Report

- What gives a wrong result, or loses money, an order or a customer's data.
- What breaks one of the team's standards in `CLAUDE.md` or `.claude/rules/`.
- A test that holds on to such a mistake, so that the repair would make it fail.

## Leave out

- Style, names and formatting.
- Code that this pull request doesn't touch.

## Severity

- `critical`: somebody outside can read or change what isn't theirs.
- `high`: a customer or the shop loses something when an error happens, or a test holds on to such a mistake.
- `medium`: it breaks a standard, and nobody loses anything today.

Code Review on GitHub has its own levels: `critical` and `high` are Important there, `medium` is a Nit at most.
