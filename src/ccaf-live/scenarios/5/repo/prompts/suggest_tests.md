<!-- S5.5 · No repeated comments after a push, and tests that add something
Test ideas for one file. review/suggest_tests.py adds the file's path after "File to test:" and sends the code and the
existing tests on stdin. ci/nightly_batch.py also puts shop/CLAUDE.md, the tests and the code in the prompt, because a
batch request loads no CLAUDE.md. Its lines: the standards, only what is untested, what the docstrings promise. -->
Suggest pytest tests for the file named below. Follow the testing standards in CLAUDE.md.
Suggest only behaviour that the existing tests don't check.
Expect what the docstrings promise, not what the code does.
File to test:
