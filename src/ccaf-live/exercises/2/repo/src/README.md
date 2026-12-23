# src · The booking app

| Folder | What is in it |
| --- | --- |
| `api/` | `bookings.ts` checks a request and creates the booking |
| `lib/` | `nights.ts` counts the nights, `price.ts` turns them into cents |
| `ui/` | `BookingForm.tsx` asks for the two dates and shows the price |

The app's tests sit beside the code, as CLAUDE.md asks: `nights.test.ts`, `bookings.test.ts`. Run them with `npm test`. `nights.test.ts` fails until ticket PW-31 is fixed. The Python files in `tests/` are something else: they test the Claude Code setup.

**Remember:** tests are spread over `api/` and `lib/`, so one rule with `**/*.test.*` covers them. A CLAUDE.md in a subfolder can't.
