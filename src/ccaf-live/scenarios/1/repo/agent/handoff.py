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


#   Good practice: when handing a case to a person, send a structured note (customer, cause, amount, next step) with exact values copied by code, because they can't see the chat.

#   Bad practice: handing over with no note, or a note in the model's words alone: the customer explains everything again, and a retyped amount can be wrong.

# We define hand_over(): it opens a hand-over ticket with escalate_to_human() and adds exact values from the case facts and the guard (-> dict).
def hand_over(facts: CaseFacts, guard: RefundGuard, customer_id: str | None, reason: str, root_cause: str,
              refund_amount: float | None, recommended_action: str) -> dict:
    # Step 2:

    # We return escalate_to_human() with the model's five fields plus exact values: the verified customer and short orders from the facts, the refunds paid and those guard.denied stopped.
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
