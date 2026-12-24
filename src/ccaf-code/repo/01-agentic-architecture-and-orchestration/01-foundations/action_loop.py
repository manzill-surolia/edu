"""
Runs an agent loop: Claude picks tools until an order question is answered.

  - The loop runs on stop_reason: on while "tool_use", done on "end_turn".
  - Each tool_use gets a tool_result with its id, all in one user message.
  - The model chooses the tool; code runs it and holds the hard stop.

Run:
  python 01-foundations/action_loop.py          offline, scripted model
  python 01-foundations/action_loop.py --live   real Claude (needs
                                                ANTHROPIC_API_KEY or
                                                `ant auth login`)
"""

from __future__ import annotations

import json
import os
import sys
from types import SimpleNamespace as NS

MODEL = os.environ.get("CLAUDE_MODEL", "claude-opus-5-6")
MAX_ITERATIONS = 8  # the hard stop lives in code, not in the prompt

# ---------------------------------------------------------------------------
# The environment the agent acts on: a tiny order database.
# The agent can only reach it through tools; it never sees this dict directly.
# That separation (model decides, code executes) is the core of an agentic system.
# ---------------------------------------------------------------------------
ORDERS = {"A-1001": {"sku": "SKU-7", "status": "backordered"}}
STOCK = {"SKU-7": {"on_hand": 0, "restock_date": "2026-10-14"}}


def get_order(order_id: str) -> dict:
    return ORDERS.get(order_id, {"error": f"order {order_id} not found"})


def get_stock(sku: str) -> dict:
    return STOCK.get(sku, {"error": f"sku {sku} not found"})


TOOL_FUNCS = {"get_order": get_order, "get_stock": get_stock}

# ---------------------------------------------------------------------------
# Tool definitions: the description tells the model WHEN to use the tool.
# strict=True makes the API guarantee the input matches the schema.
# ---------------------------------------------------------------------------
TOOLS = [
    {
        "name": "get_order",
        "description": "Look up an order by its id (format A-1234). Returns sku and status.",
        "strict": True,
        "input_schema": {
            "type": "object",
            "properties": {"order_id": {"type": "string"}},
            "required": ["order_id"],
            "additionalProperties": False,
        },
    },
    {
        "name": "get_stock",
        "description": "Check stock for a SKU. Returns on_hand count and restock_date.",
        "strict": True,
        "input_schema": {
            "type": "object",
            "properties": {"sku": {"type": "string"}},
            "required": ["sku"],
            "additionalProperties": False,
        },
    },
]


def run_agent(goal: str, call_model) -> str:
    """
    The action loop.
      1. Send the conversation (goal + everything observed so far) to the model.
      2. If stop_reason == "tool_use": run EVERY requested tool, append all results
         in a single user message, and loop.
      3. If stop_reason == "end_turn": the model is done; return its text.
      4. Anything else (max_tokens, refusal, ...) or too many iterations: stop safely.
    """
    messages = [{"role": "user", "content": goal}]
    for step in range(1, MAX_ITERATIONS + 1):
        response = call_model(messages)
        # Append the assistant turn exactly as returned (tool_use blocks included),
        # so the next request shows Claude what it asked for.
        messages.append({"role": "assistant", "content": response.content})

        if response.stop_reason == "end_turn":
            return "".join(b.text for b in response.content if b.type == "text")

        if response.stop_reason != "tool_use":
            return f"[stopped: stop_reason={response.stop_reason}]"

        # Execute every tool_use block in this turn. A failure becomes a
        # tool_result with is_error=True so the model can recover, not a crash.
        results = []
        for block in response.content:
            if block.type != "tool_use":
                continue
            try:
                output = TOOL_FUNCS[block.name](**block.input)
                results.append({"type": "tool_result", "tool_use_id": block.id, "content": json.dumps(output)})
            except Exception as exc:  # noqa: BLE001 - surface any tool failure to the model
                results.append({"type": "tool_result", "tool_use_id": block.id, "content": str(exc), "is_error": True})
            print(f"  step {step}: {block.name}({block.input}) -> {results[-1]['content']}")
        messages.append({"role": "user", "content": results})  # ONE message for all results

    return "[stopped: iteration limit reached]"


# ---------------------------------------------------------------------------
# Offline model: replays the decisions a real model would make, so the loop
# mechanics can be studied without an API key.
# ---------------------------------------------------------------------------
def tool_use(block_id: str, name: str, tool_input: dict) -> NS:
    # same attributes as the SDK's ToolUseBlock: type, id, name, input
    return NS(type="tool_use", name=name, input=tool_input, **{"id": block_id})


def scripted_model():
    script = [
        NS(stop_reason="tool_use", content=[tool_use("t1", "get_order", {"order_id": "A-1001"})]),
        NS(stop_reason="tool_use", content=[tool_use("t2", "get_stock", {"sku": "SKU-7"})]),
        NS(stop_reason="end_turn", content=[NS(type="text", text="Order A-1001 is backordered; SKU-7 restocks on 2026-10-14.")]),
    ]
    turns = iter(script)
    return lambda messages: next(turns)


def live_model():
    import anthropic

    client = anthropic.Anthropic()

    def call(messages):
        return client.messages.create(model=MODEL, max_tokens=16000, tools=TOOLS, messages=messages)

    return call


if __name__ == "__main__":
    goal = "Where is order A-1001 and when will it ship?"
    model = live_model() if "--live" in sys.argv else scripted_model()
    print(run_agent(goal, model))
