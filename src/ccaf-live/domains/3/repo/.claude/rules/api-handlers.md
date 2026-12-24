---
# D3.1 · The team's standards for the API, in Python
# Claude Code loads this rule when Claude reads or edits a Python file below src/api/: a handler, a webhook, a client or
# a test of one. Before, each of these folders had a part of it in a CLAUDE.md of its own.
# Parts: how a handler is built, what it returns, how it is tested. The last two lines help whoever writes a test: Claude in
# the pipeline can't ask which tests are worth it, or what is there to use. Claude never sees these comment lines.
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
