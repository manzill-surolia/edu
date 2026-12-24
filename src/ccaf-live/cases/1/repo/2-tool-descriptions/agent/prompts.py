"""
The agent's system prompt, with a decision tree and three examples.

They are added after the descriptions are clear.
  - The descriptions tell the two tools apart.
  - This text adds the case they leave open: neither tool fits.
  - It is in the system prompt because this agent calls the Claude API.
  - A CLAUDE.md is read by Claude Code only.
"""

from __future__ import annotations

BASE = """You are a customer support agent for an online shop. Be brief and friendly.
The customer is signed in. Their verified customer id is {customer_id}."""

# Step 3: Add a decision tree to the system prompt.
#   Why: "check my order" with no number fits neither tool.
#   - Rules 1 and 2 repeat the descriptions' boundary in short.
#   - Rule 3 is new: ask, because a guess would fetch the whole list.
TREE = """<order_lookup>
1. The customer gives an order number: call lookup_order, once for each number.
2. No number, and they ask to see SEVERAL orders: call lookup_customer_order_history.
3. Neither: call no tool. Ask for the order number, or offer to list all their orders.
</order_lookup>"""

# Step 4: Add a small set of examples, one per rule of the tree.
#   Why: with the reason given, Claude can carry the idea to new messages.
EXAMPLES = [
    ("Can you check order O-12345? I haven't received it yet.", "lookup_order",
     "They gave the number. One order has the status and the tracking number they need."),
    ("I'd like to see all the orders I've placed this year.", "lookup_customer_order_history",
     "They asked for a list. lookup_order needs one order number and returns one order."),
    ("Check my order for me.", "no tool, ask for the number",
     "They mean one order and don't say which. The history would bring back many orders to answer about one."),
]


def system_prompt(customer_id: str, guided: bool) -> str:
    """The base prompt; with `guided`, the decision tree and the examples too."""
    parts = [BASE.format(customer_id=customer_id)]
    if guided:
        shown = [f"<example>\nCustomer: {said}\nAction: {action}\nWhy: {why}\n</example>" for said, action, why in EXAMPLES]
        parts += [TREE, "<examples>\n" + "\n".join(shown) + "\n</examples>"]
    return "\n\n".join(parts)
