<!--
The team's shared memory: a project CLAUDE.md that reaches everyone.
  - Committed, so everyone who clones Pinewood has it.
  - Loaded by: Claude Code, at the start of every session, after each
    person's own ~/.claude/CLAUDE.md. Neither replaces the other.
  - Parts: Commands (test, typecheck), Coding standards, Testing.
  - Claude Code strips HTML comments like this one before Claude sees it.
-->
# Pinewood: campsite bookings

TypeScript service and web form for booking campsite pitches. `src/api` handles requests, `src/lib` holds the
shared date and price code, `src/ui` is the booking form.

## Commands
- Test: `npm test` (one file: `npx vitest run src/lib/nights.test.ts`). Run it before you say a change is done.
- Check types: `npm run typecheck`. A hook runs it before you commit, and an error stops the commit.
- After a change to this file, `.claude/` or `.mcp.json`: `python -m unittest`

<!-- Step 1: Create a project-level CLAUDE.md with universal coding standards and testing conventions.

A project-level CLAUDE.md is this file at the root of the repository: it is committed to git, so Alice, Ben and Carla (who started today) all get the same standards, such as "Money is a whole number of cents", from their first session.

Good practice: put team standards in the committed project CLAUDE.md as short, concrete lines, because every teammate's Claude reads that file at the start of each session.
Bad practice: writing vague standards such as 'format code properly': Claude reads them, but there is nothing concrete to follow, and nobody can check it did.

So the standards for the whole codebase go here, as short lines concrete enough to check, under Coding standards and Testing; checks/team_memory.py reads them as Claude Code does, in memory_at_launch(person).
-->
<!-- The coding standards: each is one concrete line, so STANDARDS in checks/team_memory.py can look for it word for word. -->
## Coding standards
- TypeScript: 2-space indentation, single quotes, no `any`.
- Pass dates around as ISO strings (`2026-07-14`). Parse them only where you compare or show them.
- Money is a whole number of cents, never a decimal.
<!-- The testing conventions: a failing test first, and tests beside the code; the /test-first command in .claude/commands/test-first.md follows the first. -->
## Testing
- Every bug fix starts with a test that fails without the fix.
- Tests sit beside the code: `nights.ts` and `nights.test.ts`.
- `tests/` holds only the Python tests of this Claude Code setup.

<!-- Maintainers: rules for one area belong in .claude/rules/, not here.
     These comments are not sent to Claude. -->
