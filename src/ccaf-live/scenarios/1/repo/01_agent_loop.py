"""
S1.1 · The agent loop: let stop_reason drive the support agent
Scenario 1 · Customer Support Resolution Agent

WHAT THE EXAM TESTS
  - Claude decides which tool to call next; your code runs it and sends the result back.
  - The loop continues while stop_reason is "tool_use" and ends on "end_turn".
  - Every tool_use block gets a tool_result with the same id, all in ONE user message.

EXAM TRAP
  Ending the loop when the reply contains text, or after a fixed number of rounds. Claude often writes a
  sentence AND calls a tool in the same reply. The round limit is a safety net, not the way to finish.

RUN
  python 01_agent_loop.py          scripted replies, no key needed
  python 01_agent_loop.py --live   real Claude, with the key in your .env file
"""

from __future__ import annotations

import json

import backend
from claude_env import MODEL, get_client, reply, text, tool_use

SYSTEM = "You are a support agent. Verify the customer first, then resolve the request. Be brief."
MAX_ROUNDS = 10  # safety net only


def run_tool(block) -> dict:
    """Run one requested tool. A failure becomes an error result Claude can read, not a crash."""
    try:
        output, failed = backend.TOOL_FUNCS[block.name](**block.input), False
    except Exception as exc:  # noqa: BLE001 - every tool failure goes back to Claude
        output, failed = {"error": str(exc)}, True
    print(f"[3]   {block.name}({json.dumps(block.input)})")
    print("      -> " + " · ".join(str(v) for v in output.values()))
    return {"type": "tool_result", "tool_use_id": block.id, "content": json.dumps(output), "is_error": failed}


def run_agent(client, request: str) -> str:
    # Step 1: The conversation starts with the customer's message. The API keeps nothing between calls,
    # so this list is the agent's whole memory and is sent again every round.
    messages = [{"role": "user", "content": request}]
    print(f"[1] customer: {request}")

    for round_no in range(1, MAX_ROUNDS + 1):
        response = client.messages.create(model=MODEL, max_tokens=16000, system=SYSTEM,
                                          tools=backend.TOOLS, messages=messages)

        # Step 2: Read stop_reason, not the text. "tool_use" means Claude is waiting for results.
        # The assistant turn goes back into the history unchanged, tool_use blocks included.
        messages.append({"role": "assistant", "content": response.content})
        print(f"[2] round {round_no}: stop_reason = {response.stop_reason}")

        if response.stop_reason == "tool_use":
            # Step 3: Run every tool Claude asked for in this reply. It may ask for several at once.
            results = [run_tool(block) for block in response.content if block.type == "tool_use"]

            # Step 4: Send all the results in one user message, then go round again so Claude can
            # reason about what it just learned.
            messages.append({"role": "user", "content": results})
            print(f"[4]   {len(results)} result(s) sent back")
            continue

        # Step 5: "end_turn" is the only normal way out. Anything else (max_tokens, refusal) is
        # reported as unfinished instead of being passed off as an answer.
        if response.stop_reason == "end_turn":
            answer = "".join(block.text for block in response.content if block.type == "text")
            print(f"[5] answer: {answer}")
            return answer
        print(f"[5] no answer, stopped early: {response.stop_reason}")
        return f"[stopped early: {response.stop_reason}]"

    print("no answer: round limit reached")
    return "[stopped: round limit reached]"


# Scripted Claude. Round 2 has text AND two tool calls: a loop that stops at the first text would quit here.
SCRIPT = [
    reply("tool_use", tool_use("t1", "get_customer", {"email": "asha@example.com"})),
    reply("tool_use", text("Thanks Asha, checking both orders."),
          tool_use("t2", "lookup_order", {"order_id": "A-1001"}),
          tool_use("t3", "lookup_order", {"order_id": "A-1004"})),
    reply("tool_use", tool_use("t4", "process_refund", {"customer_id": "C-501", "order_id": "A-1001", "amount": 47.5})),
    reply("end_turn", text("Your lamp (A-1001) is refunded: $47.50, reference R-001. The USB hub (A-1004) was delivered on 8 December.")),
]

if __name__ == "__main__":
    run_agent(get_client(SCRIPT),
              "I'm asha@example.com. My lamp A-1001 arrived broken, please refund it. And did A-1004 arrive?")
