<!--
Claude's scratchpad for the double refund.
  - Written by: Claude, each exact fact as soon as it finds it.
  - Read by: a new session first. When most files changed,
    workflow/long_sessions.py prints a command that starts one with
    "Read workflow/notes/refund-bug.md, then check it against the code."
  - The /compact line that program prints points here too.
  - It keeps what a /compact summary loses: the order id, the cents,
    the times, the column to leave alone, what's next.
-->
# Refund bug: what we know (Claude updates this file as it works)

<!-- Step 2: Write each exact fact to scratchpad files for persisting key findings across context boundaries.

The fix depends on exact details: the order PX-7731, the amount in cents, two times 32 seconds apart, and the column finance exports. A /compact summary or a new session can lose any of them, but this file on disk keeps them, and Claude adds each one as soon as it finds it.

So Claude writes each fact here at once, one line each, and the next session reads this file first; workflow/long_sessions.py counts the EXACT details it holds, with read(name).
-->
<!-- The facts as found: the order, the amount in cents, and both times. -->
- Order PX-7731 was refunded twice: 14999 cents at 09:12:04 and at 09:12:36.
<!-- The cause, with its file and function, so that the next session can check it against the code. -->
- Cause: `refund` in `src/refunds/refunds.ts` checks the ledger, waits for the provider, then saves. The provider's
  webhook repeats after 30 seconds, so a second run passes the check before the first one saves.
<!-- A limit that a summary would likely drop: finance exports that column every night. -->
- Don't touch the `amount_cents` column: finance exports it every night.
<!-- What comes next: the two fixes that fork_commands(session, fixes) tries, one fork each. -->
- Next: choose between a lock per order and an idempotency key sent to the provider.
