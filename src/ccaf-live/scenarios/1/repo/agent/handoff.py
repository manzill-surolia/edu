"""
The note for the person who takes over a case.

Claude's explanation goes next to exact values from code.
  - That person can't see the chat.
  - Without a note they start again, and the customer explains twice.
"""

from __future__ import annotations

from agent.case_facts import CaseFacts
from hooks.refund_guard import RefundGuard
from mcp_server.server import escalate_to_human


def hand_over(facts: CaseFacts, guard: RefundGuard, customer_id: str | None, reason: str, root_cause: str,
              refund_amount: float | None, recommended_action: str) -> dict:
    # Step 2: Build the note from Claude's words and code's exact values.
    #   Why: the colleague can check Claude's words against the values.
    #   - Claude: what is wrong, the amount wanted, what to do next.
    #   - Code: exact values from the tool results and the hook.
    return escalate_to_human(customer_id, reason, root_cause, refund_amount, recommended_action,
                             customer=facts.customer or "not verified", orders=list(facts.orders.values()),
                             already_refunded=facts.refunds, blocked=guard.denied)


def as_text(ticket: dict) -> str:
    """The note as the colleague reads it."""
    lines = [f"{ticket['ticket_id']} for {ticket['customer_id']}, reason: {ticket['reason']}"]
    for key, value in ticket["summary"].items():
        for item in value if isinstance(value, list) else [value]:
            lines.append(f"  {key}: " + (", ".join(str(v) for v in item.values()) if isinstance(item, dict) else str(item)))
    return "\n".join(lines)
