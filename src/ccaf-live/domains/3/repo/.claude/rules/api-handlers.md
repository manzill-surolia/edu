---
# The team's standards for the API, in Python.
#   - Loaded by: Claude Code, when Claude reads or edits a Python file
#     below src/api/: a handler, a webhook, a client or a test.
#   - Before, each of these folders had a part in its own CLAUDE.md.
#   - Parts: how a handler is built, what it returns, how it is tested.
#   - The last three lines are testing standards, valuable test
#     criteria and available fixtures, for whoever writes a test:
#     Claude in the pipeline can't ask which tests are worth it.
# Claude never sees these comment lines.
paths:
  - "src/api/**/*.py"
---
# API

- Handlers are async, and nothing in them blocks.
- Pass repositories and clients in as arguments.
- Return an `ErrorReply` for an expected error.
- Test the error paths too, with pytest.
- Worth a test first: what can cost money, an order or a customer's data.
- Fixtures for `orders` and `payments` are in `src/api/handlers/test_create_order.py`.
