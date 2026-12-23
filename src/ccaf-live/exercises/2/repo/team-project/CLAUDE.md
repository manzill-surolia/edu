# Pinewood: campsite bookings

TypeScript service and web form for booking campsite pitches. `src/api` handles requests, `src/lib` holds the
shared date and price code, `src/ui` is the booking form.

## Commands
- Test: `npm test` (one file: `npx vitest run src/lib/nights.test.ts`)
- Check types: `npm run typecheck`. Run it and the tests before every commit.

## Coding standards
- 2-space indentation, single quotes, no `any`.
- Dates are ISO strings (`2026-07-14`) everywhere except inside `src/lib`.
- Money is a whole number of cents, never a decimal.

## Testing
- Every bug fix starts with a test that fails without the fix.
- Tests sit beside the code: `nights.ts` and `nights.test.ts`.

<!-- Maintainers: rules for one area belong in .claude/rules/, not here. This comment is not sent to Claude. -->
