# Refund bug: what we know (Claude updates this file as it works)

- Order PX-7731 was refunded twice: 14999 cents at 09:12:04 and at 09:12:36.
- Cause: refunds.js `refund` checks the ledger, waits for the provider, then saves. The provider's webhook
  repeats after 30 seconds, so a second run passes the check before the first one saves.
- Don't touch the `amount_cents` column: finance exports it every night.
- Next: choose between a lock per order and an idempotency key sent to the provider.
