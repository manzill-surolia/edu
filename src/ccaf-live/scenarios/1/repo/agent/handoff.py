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
    # Step 2: Compile structured handoff summaries (customer ID, root cause, refund amount, recommended action).
    #
    #   The colleague who takes over Asha's chair A-1002 can't see the chat: without a note they start again and she explains twice, and a note in Claude's words alone could get the $780.00 wrong.
    #
    #   Good practice: when handing a case to a person, send a structured note (customer, cause, amount, next step) with exact values copied by code, because they can't see the chat.
    #   Bad practice: handing over with no note, or a note in Claude's words alone: the customer explains everything again, and a retyped amount can be wrong.
    #
    #   The fix is a note of Claude's root cause, amount and next step, next to exact values copied by code: hand_over(facts, guard, customer_id, reason, root_cause, refund_amount, recommended_action).
    # escalate_to_human(...) opens the ticket; Claude's customer_id, reason, root_cause, refund_amount and recommended_action come first.
    return escalate_to_human(customer_id, reason, root_cause, refund_amount, recommended_action,
                             # The verified customer and the short orders come from the case facts, never from Claude's words.
                             customer=facts.customer or "not verified", orders=list(facts.orders.values()),
                             # already_refunded and blocked show what was paid and what guard.denied stopped, so the colleague can check.
                             already_refunded=facts.refunds, blocked=guard.denied)


def as_text(ticket: dict) -> str:
    """The note as the colleague reads it."""
    lines = [f"{ticket['ticket_id']} for {ticket['customer_id']}, reason: {ticket['reason']}"]
    for key, value in ticket["summary"].items():
        for item in value if isinstance(value, list) else [value]:
            lines.append(f"  {key}: " + (", ".join(str(v) for v in item.values()) if isinstance(item, dict) else str(item)))
    return "\n".join(lines)
