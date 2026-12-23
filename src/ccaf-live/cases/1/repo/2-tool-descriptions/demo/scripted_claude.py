"""For evals/compare.py and the tests: a stand-in for Claude, so the project runs without a key.

It is not Claude, and what it picks says nothing about how often Claude picks right. It is four small rules, written
to act out the case study. They read the descriptions and the prompt that the code really sent, so if you make a
description vague again, the pick goes wrong again. Run with --live to see what Claude does."""

import re

from claude_env import reply, text, tool_use

ONE, MANY = "lookup_order", "lookup_customer_order_history"


def scripted_claude(**request):
    """One reply. It gets the same arguments as client.messages.create()."""
    if len(request["messages"]) > 1:  # the tool's result is back
        return reply("end_turn", text("Here is what I found."))
    message, system = request["messages"][0]["content"], request["system"]
    says = {tool["name"]: tool["description"] for tool in request["tools"]}
    told_apart = MANY in says[ONE] and ONE in says[MANY]  # each description names the other tool
    number = re.search(r"\bO-\d{5}\b", message)
    customer = {"verified_customer_id": re.search(r"\bC-\d+\b", system)[0]}

    # 1. The tools can be told apart and there is an order number: the one-order tool.
    if told_apart and number:
        return reply("tool_use", tool_use("t1", ONE, customer | {"order_id": number[0]}))
    # 2. No number and no list asked for: ask, but only if the prompt says so.
    if told_apart and "call no tool" in system and not re.search(r"\b(orders|everything)\b", message):
        return reply("end_turn", text("Happy to help! What is the order number? Or shall I list all your orders?"))
    # 3 and 4. A list was asked for, or there is nothing to go by. The second is the case study's mistake.
    months = re.search(r"last (\d+) months", message)
    return reply("tool_use", tool_use("t1", MANY, customer | ({"limit_months": int(months[1])} if months else {})))
