<!--
D3.4 · The approved plan for QB-253: from moment to date-fns in three steps
What it is for: the session in which this plan was made is over. As a file in git, the plan is there for every later
session and for the people who review the pull requests. A step is one session:
  claude --permission-mode acceptEdits "Do step 1 of @planning/moment-to-date-fns.md"
planning/start_a_ticket.py does the same with step 1, and compares the changed files with the plan.
Parts: the ways and the choice, then the three steps with their files, then the check that ends each step.
-->
# QB-253: from moment to date-fns

- Way A, chosen: a step for each kind of use. The wrapper comes first: the one file through which other files use moment.
- Way B: search for `moment` and replace it file by file. Every page would get its own version of the same change.

Install both new packages before step 1: `npm install date-fns @date-fns/tz`. The old ones stay until step 3 is done.

date-fns writes a date in other letters: `D MMMM YYYY` becomes `d MMMM yyyy`. With the old letters the type check passes and
the page crashes.

## Step 1: the wrapper

- `src/shared/dates.ts`: use `format` and `addDays`. `dayText` and `daysLater` keep their names, their arguments and their
  results. So the pages that call them don't change.

## Step 2: the pages that call moment themselves

- `src/orders/OrderMonth.tsx`: `isSameMonth` and `format`.
- `src/components/NewBadge.tsx`: `isAfter` and `subDays`.

## Step 3: the time zone

- `src/shared/warehouse.ts`: `getHours(ordered, { in: tz("Europe/Berlin") })`, with `tz` from `@date-fns/tz`.
- Then `npm uninstall moment moment-timezone`. No file needs them any more.

## The check after each step

`npm run typecheck` and `npm test`. The tests that are there today don't change, because the pages show the same as before.
