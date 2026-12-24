"""
The desk's earlier loops, each with one mistake.

Kept to compare with loop/agent_loop.py on the same claim.
  - The tests hold what each one does wrong.
  - No real claim runs through them.
They show the mistakes to avoid:
  - reads_the_words: parsing natural language signals to
    determine loop termination, or checking for assistant text
    content as a completion indicator.
  - stops_at_five: setting arbitrary iteration caps as the
    primary stopping mechanism.
  - forgets_results and fixed_order: results kept out of the
    history, and one order of tools for every claim.
Each returns a line saying what it did; where the claim ended up
is in the backend.
"""

from __future__ import annotations

from claude_env import MODEL
from loop.agent_loop import process_claim, request_for, run_tools, words
from loop.prompts import SYSTEM
from tools.claim_tools import TOOLS, call_tool, read_result


def ask(client, messages: list[dict]):
    return client.messages.create(model=MODEL, max_tokens=16000, system=SYSTEM, tools=TOOLS, messages=messages)


# An old loop that stops when Claude's text says "completed", and never looks at stop_reason.
# Called as old_loops.reads_the_words(client, "CL-301") in loop/agent_loop.py and tests/test_loop.py.
# The loop of today, process_claim() in loop/agent_loop.py, ends on stop_reason "end_turn" instead.
def reads_the_words(client, claim_id: str) -> str:
    """Claude says "sent to payment", the loop waits for "completed". So it sends the finished claim back in."""
    messages = [{"role": "user", "content": request_for(claim_id)}]
    for round_no in range(1, 9):
        response = ask(client, messages)
        messages.append({"role": "assistant", "content": response.content})
        if "completed" in words(response).lower():  # WRONG: the text decides, and nobody looks at stop_reason
            break
        results = run_tools(response, call_tool)
        messages.append({"role": "user", "content": results or f"Not completed yet. Go on with {claim_id}."})
    return f"{round_no} rounds, and the word never came"


def forgets_results(client, claim_id: str) -> str:
    """The tools run, but their results are thrown away. Claude never learns that the claim was read."""
    messages = [{"role": "user", "content": request_for(claim_id)}]
    calls = []
    for _ in range(5):
        response = ask(client, messages)  # WRONG: messages never grows, so every round is the first one again
        if response.stop_reason != "tool_use":
            break
        run_tools(response, call_tool)
        calls += [b.name for b in response.content if b.type == "tool_use"]
    return f"{len(calls)} rounds: {', '.join(calls)}"


def fixed_order(client, claim_id: str) -> str:
    """Read, check, pay: the order is written in code, so Claude isn't asked and nothing can change it."""
    claim = read_result(call_tool("read_claim", {"claim_id": claim_id})["content"])
    policy = read_result(call_tool("check_policy", {k: claim[k] for k in ("policy_id", "damage", "amount")})["content"])
    # WRONG: whatever the check has found, the next line sends the claim to payment
    call_tool("route_for_payment", {"claim_id": claim_id, "amount": claim["amount"], "tier": "standard", "approved_by": None})
    return f"read, check (policy on file: {'yes' if policy['on_file'] else 'no'}), pay"


def stops_at_five(client, claim_id: str) -> str:
    """The right loop with a low limit. WRONG: a number ends the run, not Claude's end_turn."""
    run = process_claim(client, claim_id, max_rounds=5)
    return f"cut off after round {run.rounds}: {', '.join(run.calls)}"
