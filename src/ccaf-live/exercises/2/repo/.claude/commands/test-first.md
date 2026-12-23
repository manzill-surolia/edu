---
# E2.1 · A project CLAUDE.md that reaches the whole team
# A team command for a rule in CLAUDE.md: every bug fix starts with a test that fails without the fix.
# Type /test-first src/lib/nights.ts "one night too many". $0 is the file and $1 the bug: arguments
# count from 0, and quotes keep words together. $ARGUMENTS would be everything typed after the name.
# allowed-tools pre-approves `npx vitest run ...` and `npm run typecheck`, so Claude runs them without
# asking. Editing the file still follows your permissions. These comment lines don't reach Claude.
description: Fix a bug the team's way, with a test that fails first and the fix after it
argument-hint: "[file] [what goes wrong]"
allowed-tools: Bash(npx vitest run *) Bash(npm run typecheck)
---
Fix this bug in $0: $1.

1. In the test file beside $0 (`nights.ts` has `nights.test.ts`), add one test, named after the
   behaviour, that fails because of the bug.
2. Run that test file with `npx vitest run <test file>` and show that the new test fails. If it
   passes, stop and say so.
3. Change $0 as little as possible. Run the test file again, then `npm run typecheck`.

Reply with the test's name, the diff of $0 and both results.
