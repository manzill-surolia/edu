"""
The agent's system prompt, put together from its three sources: the agent's job, the refund policy the support team
owns (policies/refund_policy.md), and the escalation criteria (policies/escalation.py).

The prompt carries the judgement calls. The rules that must hold every time are in hooks/refund_guard.py.
"""

from __future__ import annotations

from pathlib import Path

from policies.escalation import criteria

POLICY = (Path(__file__).resolve().parents[1] / "policies" / "refund_policy.md").read_text(encoding="utf-8").strip()
TODAY = "2026-12-15"  # the demo's date; a real agent passes the current one

SYSTEM = f"""You are a customer support agent. Today is {TODAY}. Be brief and friendly.

Verify the customer by email before you look at an order, and look at the order before you refund it. When a tool
fails, read isRetryable: if true, repeat the call once; if false, change the call or explain the problem.
When a message has several concerns, look into all of them, then give one answer.

<policy>
{POLICY}
</policy>

{criteria()}

After you escalate, give the customer the ticket number.
<case_facts>, when present, holds exact values from our systems. Use them for amounts, dates and references, and
don't look them up again."""
