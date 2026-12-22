<!--
Topic 2.5 · Writing effective CLAUDE.md instructions for teams
Domain 2 · Claude Code Configuration & Workflows (20%)

WHAT THE EXAM TESTS
  - Specific, verifiable instructions beat general advice ("use 2-space indent" beats
    "format code properly").
  - CLAUDE.md is loaded into every session, so length has a cost: keep it lean, move
    detail into @imports, path-scoped rules or skills.
  - Put in what Claude can't discover itself: exact commands, non-obvious conventions,
    project decisions and their reasons, known traps.
  - Treat CLAUDE.md as code: commit it, review changes, prune stale lines.
  - Know when an instruction is the wrong tool: must-never rules need enforcement.

KEY IDEAS
  - Write instructions as you would brief a capable new teammate on day one.
  - Give the reason with a rule when the reason is not obvious; Claude then applies the
    rule sensibly to cases the rule did not name.
  - Distractor: "Paste the whole style guide into CLAUDE.md." Wrong: it bloats every
    session; link it with @docs/style.md or a path-scoped rule.
  - Distractor: "Write IMPORTANT before every rule." Wrong: when everything is emphasised,
    nothing is. Reserve it for one or two rules.
  - Distractor: "Add 'never commit to main' to CLAUDE.md and you are safe." Wrong: add a
    deny rule `Bash(git push origin main:*)` or a hook too.

RUN
  Reference file. Copy into a repository root and run /memory to confirm it loads.
-->

# Payments API · team instructions

Python 3.12, FastAPI, Postgres 16. Tests with pytest. Package manager: uv.

## Commands
- Set up: `uv sync`
- Run tests: `uv run pytest -q` (one file: `uv run pytest tests/test_refunds.py -q`)
- Lint + types: `uv run ruff check . && uv run mypy src` (must pass before a commit)
- Local server: `uv run uvicorn payments.app:app --reload`

## How we work
- Branch from `main` as `feat/<ticket>` or `fix/<ticket>`; open a PR, never push to `main`.
- A bug fix starts with a failing test that reproduces it.
- Keep PRs under ~400 changed lines; split larger work.

## Project decisions (and why)
- Money is integer minor units (`amount_minor: int`). Floats lost cents in 2024.
- All provider calls go through `payments/providers/base.py`, which adds idempotency keys.
  Calling a provider SDK directly can double-charge on retry.
- Timestamps are timezone-aware UTC (`datetime.now(tz=UTC)`); naive datetimes fail review.

## Traps
- `tests/conftest.py` truncates tables between tests; never point tests at a shared DB.
- The `legacy/` package is frozen; read it, do not change it.

## IMPORTANT
- Never log full card numbers or CVV, even in tests. Use `mask_pan()` from `payments/pii.py`.

## More detail (loaded only when needed)
- API conventions: `.claude/rules/api.md` (path-scoped to `src/payments/api/**`)
- Release process: the `release-notes` skill
