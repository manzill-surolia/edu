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

<!-- Step 2: Write the team's CLAUDE.md configurations at project-level (.claude/CLAUDE.md or root CLAUDE.md).

The team wants every session to know where new code goes and how to run the tests. This file sits at the root of the repository and is in git, so Tom gets exactly the same lines as Priya the moment he clones it and starts claude, with nothing to copy by hand.

Good practice: write team standards in the project's CLAUDE.md and commit it, as short lines anyone can check, because each session starts knowing only what files tell it.
Bad practice: leaving where code goes and the test commands out of the shared file: each session, and each teammate's Claude, has to guess them.

So the standards every teammate needs go here, one short line each that anyone can check; load_at_launch(home, fresh_clone, say) in checks/what_loads.py loads this file for Priya and for Tom alike.
-->
<!-- Where new code goes, and which old code not to copy: legacy/ has its own CLAUDE.md for the rules inside it. -->
- New app code goes in `src/` (TypeScript). `legacy/` is still live. Don't copy its patterns into new code.
- Office scripts, such as the seller import, are Python and live in another repository.
<!-- How to run the tests and the checks, as exact commands that Claude can run without guessing. -->
- Run one test file: `pnpm vitest run src/api/orders.test.ts`
- A hook runs `pnpm tsc --noEmit` after every edit. Fix what it reports before you say a change is done.
- `checks/`, `workflow/` and `tests/` are Python: `python -m checks.what_loads`, `python -m unittest`

<!-- Step 3: Use the @import syntax for referencing external files to keep CLAUDE.md modular.

The code style and the pull request checklist are longer than the lines above, and each has its own file in docs/. An at sign followed by a path, at the start of a line or after a space, pulls that file in, and coding-standards.md pulls in log-format.md in turn. Claude Code loads them all at launch with this file, so CLAUDE.md is tidier, but the context is the same size.

Good practice: use @imports to split a long CLAUDE.md into topic files, and keep those files short, because imported files load at launch and cost the same context.
Bad practice: thinking an @import saves context and importing a long manual: it loads in full at the start of every session and crowds out your work.

So the two standards files are imported here, each on its own line; with_imports(path, hops, say) in checks/what_loads.py follows every import, up to MAX_HOPS (4) hops deep.
-->
<!-- Hop 1: the code style, which imports docs/log-format.md (hop 2), so with_imports(path, hops, say) calls itself for it. -->
@docs/coding-standards.md
<!-- Hop 1: what a pull request needs, such as a test that fails before the fix. -->
@docs/pull-requests.md

People read `@README.md` first. (In backticks a path is only mentioned, not imported.)
