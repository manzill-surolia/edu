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

<!-- Good practice: put team standards in the committed project CLAUDE.md as short, concrete lines, because every teammate's Claude Code reads that file at the start of each session. -->
<!-- Bad practice: writing vague standards such as 'format code properly': the model reads them, but there is nothing concrete to follow, and nobody can check it did. -->
<!-- Step 1: -->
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
