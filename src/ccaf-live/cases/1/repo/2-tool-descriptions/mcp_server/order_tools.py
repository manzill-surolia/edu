"""
The two tool definitions Claude reads: BEFORE (vague) and AFTER (clear).

A definition has a name, a description and an input_schema.
  - The API has no field for what a call returns or costs.
  - So the description says it, and when the other tool is right.
  - BEFORE and AFTER have the same names and inputs: only words differ.
"""

from __future__ import annotations

ONE, MANY = "lookup_order", "lookup_customer_order_history"

# What production had: two descriptions that say the same thing.
BEFORE = [
    {
        "name": ONE,
        "description": "Retrieves order details",
        "input_schema": {
            "type": "object",
            "properties": {"verified_customer_id": {"type": "string"}, "order_id": {"type": "string"}},
            "required": ["verified_customer_id", "order_id"], "additionalProperties": False},
    },
    {
        "name": MANY,
        "description": "Retrieves order information",
        "input_schema": {
            "type": "object",
            "properties": {"verified_customer_id": {"type": "string"}, "limit_months": {"type": "integer"}},
            "required": ["verified_customer_id"], "additionalProperties": False},
    },
]

# Step 2: Rewrite descriptions with clear differentiation: purpose, input format, output, boundary.
#
#   Two tools that do similar work are told apart by their boundary: where one stops and the other begins. "Where is order O-12345?" is one order, small and with a tracking number; "Show me all my orders" is the whole list, long and expensive. Each description has to say that, and name the other tool for the case it doesn't cover.
#
#   Good practice: Write each tool's description with its purpose, input, result, an example request and the similar tool to use instead, because the description is what Claude chooses by.
#   Bad practice: Hoping the tool names explain the rest of a short description: for a question about one order, Claude can pick the long, expensive list instead.
#
#   So AFTER keeps BEFORE's names and inputs and changes only the words: each description says its input, what it returns, when to use it, an example message, and when the other tool is right, so audit(tools) in evals/audit.py finds nothing missing.
AFTER = [
    # lookup_order: ONE order by its number, with the tracking number; for a list, it points to lookup_customer_order_history.
    {
        "name": ONE,
        "description": (
            'SINGLE ORDER. Looks up one order by its number. Input: verified_customer_id and order_id, both '
            'required. Returns ONE order: status, date, items, total in dollars and tracking number. The answer is '
            'small. Use it when the customer names a specific order, for example "Where is order O-12345?". '
            'Do not use it for "Show me all my orders": that is lookup_customer_order_history.'),
        "input_schema": {
            "type": "object",
            "properties": {
                "verified_customer_id": {"type": "string", "description": "The signed-in customer's id, for example C-123"},
                "order_id": {"type": "string", "description": "The number the customer gave, for example O-12345"}},
            "required": ["verified_customer_id", "order_id"], "additionalProperties": False},
    },
    # lookup_customer_order_history: MANY orders without items or tracking; for one order, it points to lookup_order.
    {
        "name": MANY,
        "description": (
            'ORDER HISTORY. Lists every order of the last 12 months, newest first. Input: verified_customer_id, plus '
            'limit_months for a shorter or longer period. Returns MANY orders with date, status and total each, but no '
            'items and no tracking number. The list is long and expensive to fetch. Use it when the customer asks to '
            'see several orders, for example "Show me all my orders". Do not use it to check one order, as in '
            '"Where is order O-12345?": that is lookup_order.'),
        "input_schema": {
            "type": "object",
            "properties": {
                "verified_customer_id": {"type": "string", "description": "The signed-in customer's id, for example C-123"},
                "limit_months": {"type": "integer", "description": "Only the last N months. 12 if left out"}},
            "required": ["verified_customer_id"], "additionalProperties": False},
    },
]
