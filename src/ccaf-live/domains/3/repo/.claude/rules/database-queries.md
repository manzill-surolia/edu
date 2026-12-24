---
# Where the shop's queries are.
#   - Loaded by: Claude Code, for the database code and for the API.
#   - The second pattern is the point: a misplaced query is written
#     in a handler, so the standard must be there when one opens.
#   - Parts: the standard, and where to find the classes.
# Claude never sees these comment lines.
paths:
  - "src/database/**/*"
  - "src/api/**/*.py"
---
# Queries

- Every query is in a repository class, never in a handler.
- The repositories are in `src/database/`: `orders.py` for orders, `stock.py` for the number of copies.
