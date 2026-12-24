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

#   Good practice: Add a short decision tree to the system prompt for messages no tool fits, with one branch "call no tool, ask the user", so Claude asks instead of guessing.

#   Bad practice: Leaving the in-between case to the descriptions alone: a message with no order number can make Claude guess and fetch the whole history.

# Step 3:

TREE = """<order_lookup>
1. The customer gives an order number: call lookup_order, once for each number.
2. No number, and they ask to see SEVERAL orders: call lookup_customer_order_history.
3. Neither: call no tool. Ask for the order number, or offer to list all their orders.
</order_lookup>"""

#   Good practice: Give Claude a few varied examples, one for each rule, each with a short "why", because Claude follows examples closely and the reason shows what matters.

#   Bad practice: Pasting many look-alike examples with no reason: Claude may copy their surface pattern instead of the rule, and every request pays for the extra tokens.

# Step 4:

EXAMPLES = [
    # Rule 1: a number is given, so lookup_order is right.
    ("Can you check order O-12345? I haven't received it yet.", "lookup_order",
     "They gave the number. One order has the status and the tracking number they need."),
    # Rule 2: a list is asked for, so the history is right.
    ("I'd like to see all the orders I've placed this year.", "lookup_customer_order_history",
     "They asked for a list. lookup_order needs one order number and returns one order."),
    # Rule 3: neither, so no tool: ask which order they mean.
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
