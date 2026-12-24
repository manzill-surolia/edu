---
# D3.6 · /missing-tests: write the tests that a file of the API doesn't have yet
# .github/workflows/claude-tests.yml starts it: claude -p "/missing-tests" ... < request.txt
# $ARGUMENTS in the text is the request on stdin. ci/request.py writes it: the file, every test
# there is with the case it covers, and the fixtures.
# How the team tests, and which tests are worth it, is in .claude/rules/api-handlers.md.
# The form of the answer is in ci/tests-schema.json. A script adds the tests to the file.
# disable-model-invocation: the pipeline or a person starts it, and Claude never by itself.
description: Write the tests that a file of the API doesn't have yet, as data for the pipeline.
argument-hint: "[the request that ci/request.py prints]"
disable-model-invocation: true
---

Write the tests that this code doesn't have yet.

1. Read the code. Each way through it is a case.
2. Leave out every case that a test in the list covers, under another name too.
3. Write one test for each case that is left. Name it after what has to be true. Use the fixtures and helpers in the list, and no import
   that the test file doesn't have.
4. What has to come out is in the team's standards. If the code does something else, the test says what is right.

$ARGUMENTS
