<!--
D3.1 · What every error of the shop says
.claude/CLAUDE.md imports this page, so it loads at the start of every session. It is a page of its own because the
people who answer customers read it too. Parts: the standard, the three fields in code, one example.
Not a CLAUDE.md: the docs don't promise to take this comment out, so count it as context.
-->
# Error contract

- An error says what kind it is, what was tried and what to do next.
- In Python that is an `ErrorReply` (`src/api/middleware/error_reply.py`): `kind`, `tried`, `next_step`.
- On a web page the customer reads the last two: "We could not add the book. Please try again."
