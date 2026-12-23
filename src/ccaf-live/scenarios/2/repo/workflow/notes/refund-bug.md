<!--
S2.6 · Long sessions: Explore, /compact, resume and fork
Claude's scratchpad for the double refund. Claude writes each exact fact here as soon as it finds it.
A new session reads it first: when most files changed, workflow/long_sessions.py prints a command that starts
one with "Read workflow/notes/refund-bug.md, then check it against the code."
The /compact line that program prints points here too.
It keeps what a /compact summary loses: the order id, the cents, the times, the column to leave alone, what's next.
-->
# Refund bug: what we know (Claude updates this file as it works)

<!-- Step 2: Exact facts go in a file as soon as Claude finds them. No summary and no new session can lose it. -->
- Order PX-7731 was refunded twice: 14999 cents at 09:12:04 and at 09:12:36.
- Cause: `refund` in `src/refunds/refunds.ts` checks the ledger, waits for the provider, then saves. The provider's
  webhook repeats after 30 seconds, so a second run passes the check before the first one saves.
- Don't touch the `amount_cents` column: finance exports it every night.
- Next: choose between a lock per order and an idempotency key sent to the provider.
