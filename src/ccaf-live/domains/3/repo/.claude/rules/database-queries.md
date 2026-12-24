---
# D3.1 · Where the shop's queries are
# Claude Code loads this rule for the database code and for the API. The second pattern is the point: a query in the
# wrong place gets written in a handler, so the standard has to be there when Claude opens a handler.
# Parts: the standard, and where to find the classes. Claude never sees these comment lines.
paths:
  - "src/database/**/*"
  - "src/api/**/*.py"
---
# Queries

- Every query is in a repository class, never in a handler.
- The repositories are in `src/database/`: `orders.py` for orders, `stock.py` for the number of copies.
