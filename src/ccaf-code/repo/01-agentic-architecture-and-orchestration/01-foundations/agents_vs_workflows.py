"""
Answers one order question three ways: chat, workflow and agent.

  - Chat: one call, no tools, so it can only guess.
  - Workflow: code fixes the steps; the model fills each one in.
  - Agent: the model decides the steps at run time, with tools.

Run:
  python 01-foundations/agents_vs_workflows.py   offline; prints how
                                                 each design answers
"""

from __future__ import annotations

import re

ORDERS = {"A-1001": {"sku": "SKU-7", "status": "backordered"}}
STOCK = {"SKU-7": {"on_hand": 0, "restock_date": "2026-10-14"}}


def fake_llm(prompt: str) -> str:
    """
    Stand-in for one model call. In production this is client.messages.create(...).
    It only knows what is in the prompt, which is exactly the point of the comparison.
    """
    if "restock_date" in prompt:
        return "Your order is backordered and should ship after 2026-10-14."
    return "Orders usually ship within 3-5 days. (A guess: I cannot see your order.)"


# ---------------------------------------------------------------------------
# 1. Conversational system
#    One call, the user's words only. No tools => no grounding in real data.
#    Good for chit-chat, drafting, Q&A over knowledge the model already has.
# ---------------------------------------------------------------------------
def conversational(question: str) -> str:
    return fake_llm(question)


# ---------------------------------------------------------------------------
# 2. Workflow (prompt chaining with code-fixed steps)
#    Step order is decided by the developer: parse id -> look up order -> look up
#    stock -> ask the model to phrase the answer. Every run takes the same path,
#    so it is easy to test, log and cost-estimate. If a customer asks something
#    the path did not anticipate (e.g. "cancel it"), the workflow cannot adapt.
# ---------------------------------------------------------------------------
def workflow(question: str) -> str:
    match = re.search(r"A-\d+", question)
    if not match:
        return "Please include your order id (A-1234)."
    order = ORDERS[match.group()]                 # step 1: fixed tool call
    stock = STOCK[order["sku"]]                   # step 2: fixed tool call
    prompt = f"Question: {question}\nOrder: {order}\nStock: {stock}\nWrite a short reply."
    return fake_llm(prompt)                       # step 3: model only writes the reply


# ---------------------------------------------------------------------------
# 3. Agent
#    The model is given tools and a goal and chooses the next action each turn.
#    Here a tiny policy function plays the model's role so it runs offline; the
#    real loop is in action_loop.py. Note the run-time decision: the agent only
#    checks stock BECAUSE it observed status == "backordered".
# ---------------------------------------------------------------------------
def agent(question: str) -> str:
    observations: dict = {}
    trace = []
    for _ in range(5):  # hard limit on autonomy
        # "decide": what the model would choose given what it has seen
        if "order" not in observations:
            action = ("get_order", re.search(r"A-\d+", question).group())
        elif observations["order"]["status"] == "backordered" and "stock" not in observations:
            action = ("get_stock", observations["order"]["sku"])
        else:
            action = ("answer", None)
        trace.append(action[0])

        # "act" + "observe": code runs the tool, the result is fed back
        if action[0] == "get_order":
            observations["order"] = ORDERS[action[1]]
        elif action[0] == "get_stock":
            observations["stock"] = STOCK[action[1]]
        else:
            prompt = f"Question: {question}\nFacts: {observations}"
            return f"{fake_llm(prompt)}  [path chosen at run time: {' -> '.join(trace)}]"
    return "[stopped: limit]"


if __name__ == "__main__":
    q = "Where is order A-1001?"
    print("conversational:", conversational(q))
    print("workflow:      ", workflow(q))
    print("agent:         ", agent(q))
