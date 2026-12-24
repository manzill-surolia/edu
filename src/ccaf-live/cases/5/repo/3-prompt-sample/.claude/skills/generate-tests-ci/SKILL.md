---
# The skill that writes the tests for one change, for a developer or CI.
#   - Type /generate-tests-ci billing/reports.py, or in a job:
#     claude -p "/generate-tests-ci billing/reports.py"
#     (not with --bare, which finds no skills).
#   - $ARGUMENTS below becomes what stands after the name.
#   - context: fork starts a fresh subagent. It gets this text and
#     .claude/CLAUDE.md, not your conversation; only its last answer
#     comes back. That keeps the conversation short.
#   - It doesn't make the tests better: the standards do that.
#   - allowed-tools: these calls run without a question. Anything else
#     that needs approval is denied in CI: nobody is there to give it.
#   - The batch doesn't use this skill: a batch request has no files and
#     loads no skill, so ci/batch.py sends the text.
name: generate-tests-ci
description: Write the missing unittest tests for a changed file in billing/. Use it when a change there has no test yet.
argument-hint: "[file in billing/]"
context: fork
agent: general-purpose
allowed-tools: Edit(billing/tests/**) Bash(git diff *) Bash(python -m unittest *)
---

Write the missing tests for the change in `$ARGUMENTS`. The test standards in CLAUDE.md say what a good test is.

1. See the change: `git diff HEAD -- $ARGUMENTS`. If that is empty, it is committed: `git diff HEAD^1 -- $ARGUMENTS`.
2. Read `billing/tests/fixtures.py` and every test file in `billing/tests/`. What they check already, leave out.
3. Write one new file in `billing/tests/`, named after the change: `test_day_of_the_office.py`. Change no other file.
4. Run it: `python -m unittest billing.tests.test_day_of_the_office`. If a test fails, look at the test first. If the test
   is right, keep it: it has found a bug. Don't change the code in `billing/`.

Answer with the name of the file, and for each test one line: what the code before the change gets wrong there. If the
existing tests cover the change, write nothing and name the test that does. If the change is not clear, don't ask, since
nobody can answer in CI: say what is missing, and stop.
