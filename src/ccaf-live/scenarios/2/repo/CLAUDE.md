<!-- Maintainers: keep this file under 200 lines. Claude Code removes these comments before Claude sees the file. -->
# Parcelo: parcel tracking web shop

<!-- Step 2: The project level is in git, so everyone who clones the repository has it. Team standards go here. -->
- New app code goes in `src/` (TypeScript). `legacy/` is still live. Don't copy its patterns into new code.
- Office scripts, such as the seller import, are Python and live in another repository.
- Run one test file: `pnpm vitest run src/api/orders.test.ts`
- A hook runs `pnpm tsc --noEmit` after every edit. Fix what it reports before you say a change is done.
- `checks/`, `workflow/` and `tests/` are Python: `python -m checks.what_loads`, `python -m unittest`

<!-- Step 3: An import loads at launch together with this file. It keeps the file tidy, but saves no context. -->
@docs/coding-standards.md
@docs/pull-requests.md

People read `@README.md` first. (In backticks a path is only mentioned, not imported.)
