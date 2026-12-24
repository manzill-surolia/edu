<!--
Team instructions for a payments API, loaded by Claude Code every session.

  - Exact commands for setup, tests, lint and the local server.
  - How the team works: branches, failing test first, PR size.
  - Short and specific; compare with before-CLAUDE.md in this folder.

Run:
  Reference file. Copy into a repository root and run /memory to confirm
  it loads.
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
