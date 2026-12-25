<!--
The project's memory for Claude Code: the team's shared standards.
  - Loaded by: Claude Code, at the start of every session, with the two
    files it imports from docs/.
  - It is in git, so everyone who clones the repository has it.
  - Parts: the team's standards, the imports, and a path in backticks,
    which is only mentioned. Maintainers: keep it under 200 lines.
  - Claude Code strips block comments like this one from CLAUDE.md
    files, so they cost no context.
-->
# Parcelo: parcel tracking web shop

<!-- Step 2: -->
<!-- Where new code goes, and which old code not to copy: legacy/ has its own CLAUDE.md for the rules inside it. -->
- New app code goes in `src/` (TypeScript). `legacy/` is still live. Don't copy its patterns into new code.
- Office scripts, such as the seller import, are Python and live in another repository.
<!-- How to run the tests and the checks, as exact commands that Claude can run without guessing. -->
- Run one test file: `pnpm vitest run src/api/orders.test.ts`
- A hook runs `pnpm tsc --noEmit` after every edit. Fix what it reports before you say a change is done.
- `checks/`, `workflow/` and `tests/` are Python: `python -m checks.what_loads`, `python -m unittest`

<!-- Step 3: -->
<!-- Hop 1: the code style, which imports docs/log-format.md (hop 2), so with_imports(path, hops, say) calls itself for it. -->
@docs/coding-standards.md
<!-- Hop 1: what a pull request needs, such as a test that fails before the fix. -->
@docs/pull-requests.md

People read `@README.md` first. (In backticks a path is only mentioned, not imported.)
