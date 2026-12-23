"""For workflow/long_sessions.py: two days of work on a refund bug, with a sample report and a sample summary."""

NAME = "refund-bug"
EXACT = ["PX-7731", "14999 cents", "09:12:36", "30 seconds", "amount_cents"]  # details the fix depends on
FIXES = {"refund-lock": "a lock per order", "refund-idempotency": "an idempotency key"}  # branch: fix

# What the Explore subagent hands back (written for this page).
EXPLORE_REPORT = """\
Refund path: webhook.ts `onReturnReceived` calls refunds.ts `refund`, which checks ledger.ts, calls provider.ts,
then saves. The check and the save are two separate steps with a slow call between them.
The provider repeats its webhook after 30 seconds without an answer, so two runs can overlap.
"""

# What /compact could leave of Monday (written for this page). A real summary can keep more or less.
COMPACT_SUMMARY = """\
We looked into a customer who got a refund twice. The refund function checks the ledger before a slow provider call
and saves afterwards. The webhook repeats after 30 seconds, so two runs can overlap. Two fixes are possible: a lock,
or an idempotency key.
"""
