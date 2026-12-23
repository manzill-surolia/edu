We looked into a customer who got a refund twice. The refund function checks the ledger before a slow provider call
and saves afterwards. The webhook repeats after 30 seconds, so two runs can overlap. Two fixes are possible: a lock, or an idempotency key.
