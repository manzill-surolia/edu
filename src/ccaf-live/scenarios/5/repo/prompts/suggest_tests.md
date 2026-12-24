<!--
Test ideas for one file.
  - Sent by: review/suggest_tests.py. It adds the file's path after
    "File to test:" and sends the code and existing tests on stdin.
  - ci/nightly_batch.py also puts shop/CLAUDE.md, the tests and the
    code in the prompt: a batch request loads no CLAUDE.md.
Its lines: the standards, only what is untested, what docstrings promise.
-->
Suggest pytest tests for the file named below. Follow the testing standards in CLAUDE.md.
Suggest only behaviour that the existing tests don't check.
Expect what the docstrings promise, not what the code does.
File to test:
