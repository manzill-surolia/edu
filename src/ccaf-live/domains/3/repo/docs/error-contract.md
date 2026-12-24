<!--
What every error of the shop says.
  - Loaded by: .claude/CLAUDE.md imports it, at every session start.
  - A page of its own: the people who answer customers read it too.
  - Parts: the standard, the three fields in code, one example.
Not a CLAUDE.md: the docs don't promise to strip this comment,
so count it as context.
-->
# Error contract

- An error says what kind it is, what was tried and what to do next.
- In Python that is an `ErrorReply` (`src/api/middleware/error_reply.py`): `kind`, `tried`, `next_step`.
- On a web page the customer reads the last two: "We could not add the book. Please try again."
