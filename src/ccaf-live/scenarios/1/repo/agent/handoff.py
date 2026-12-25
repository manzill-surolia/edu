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

# hand_over(): opens a hand-over ticket with escalate_to_human() and adds exact values from the case facts and the guard.
#   def hand_over(...)           makes a function with this name;
#                                Conversation.call() runs it for
#                                the tool escalate_to_human
#   facts: CaseFacts             input: the exact values of this case
#   guard: RefundGuard           input: the case's guard, with the
#                                refunds it stopped
#   customer_id: str | None      input: "C-501", or None
#   reason: str                  input: why, "over_limit"
#   root_cause: str              input: "Chair A-1002 wobbles. ..."
#   refund_amount: float | None  input: 780.0, or None
#   recommended_action: str      input: "Approve or refuse the
#                                refund."
#   -> dict                      returns the ticket, with its
#                                ticket_id "H-001" and the note
def hand_over(facts: CaseFacts, guard: RefundGuard, customer_id: str | None, reason: str, root_cause: str,
              refund_amount: float | None, recommended_action: str) -> dict:
    # Step 2:

    # If the case facts hold a verified customer, the note names that customer.
    if facts.customer:
        customer = facts.customer
    else:
        # If not, the note says "not verified" in its place, so the colleague sees that nobody checked who is asking.
        customer = "not verified"

    # We copy the short orders of the facts (facts.orders.values()) into a list of their own.
    orders = list(facts.orders.values())

    # We return escalate_to_human() with the model's five fields plus exact values: the verified customer and short orders from the facts, the refunds paid and those guard.denied stopped.
    #   customer_id, ... recommended_action  the five fields the model wrote
    #   customer=customer                    the verified customer, by code
    #   already_refunded=facts.refunds       the refunds paid in this case
    #   blocked=guard.denied                 the refunds the guard stopped
    return escalate_to_human(customer_id, reason, root_cause, refund_amount, recommended_action,
                             customer=customer, orders=orders,
                             already_refunded=facts.refunds, blocked=guard.denied)


def as_text(ticket: dict) -> str:
    """The note as the colleague reads it."""
    lines = [f"{ticket['ticket_id']} for {ticket['customer_id']}, reason: {ticket['reason']}"]
    for key, value in ticket["summary"].items():
        for item in value if isinstance(value, list) else [value]:
            lines.append(f"  {key}: " + (", ".join(str(v) for v in item.values()) if isinstance(item, dict) else str(item)))
    return "\n".join(lines)
