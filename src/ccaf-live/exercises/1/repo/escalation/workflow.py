"""The escalation workflow: a claim goes to the manager as a ticket.

Two ways lead here, and both end in the same ticket:
  the hook          hooks/payment_limit.py blocks a payment over $500
                    and opens the ticket itself
  Claude's choice   the escalate_to_manager tool, for example when
                    the employee asks for a person
"""

from __future__ import annotations

from backend import expenses


def escalate(expense_id: str | None, reason: str, recommended_action: str) -> dict:
    """Open a ticket with the manager, or add to the one that is already open for this claim."""
    expenses.connect("escalate_to_manager")
    # Someone who asks for a person gets one at once, also without naming a claim.
    claim = expenses.own_claim(expense_id) if expense_id else {}
    for ticket in expenses.TICKETS:  # one open ticket per claim, however often it is escalated
        if ticket["expense_id"] == claim.get("expense_id"):
            for field, words in (("reason", reason), ("recommended_action", recommended_action)):
                if words not in ticket[field]:
                    ticket[field] += f" Also: {words}"
            return dict(ticket)

    # The manager can't see the chat, so the ticket must stand on its own.
    # The facts are copied from the claim on record.
    # Only the reason and the recommended action are in Claude's words.
    facts = {field: claim.get(field) for field in ("expense_id", "category", "amount", "receipt")}
    ticket = {"ticket_id": f"M-{len(expenses.TICKETS) + 1:03d}", "employee_id": expenses.ME, **facts,
              "reason": reason, "recommended_action": recommended_action}
    expenses.TICKETS.append(ticket)
    return dict(ticket)
