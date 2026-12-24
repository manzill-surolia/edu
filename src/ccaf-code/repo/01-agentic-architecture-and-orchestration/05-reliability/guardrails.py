"""
Checks every tool call in code before it runs, beyond the prompt's rules.

  - A prompt rule steers the model; a code check enforces the limit.
  - A blocked call returns is_error with the limit, so the model can
    take an allowed path instead.
  - Every decision is written to an audit log.

Run:
  python 05-reliability/guardrails.py     offline
"""

from __future__ import annotations

import json

# ---------------------------------------------------------------------------
# Layer 1: the prompt. Steers the model toward compliant behaviour.
# It lowers how often the hard check fires; it does not replace it.
# ---------------------------------------------------------------------------
SYSTEM_PROMPT = """You are a support agent.
Refunds above $500 need a human: call escalate_to_human instead of issue_refund.
Never change account email addresses."""

REFUND_LIMIT = 500.00
BLOCKED_TOOLS = {"change_email"}
AUDIT_LOG: list[dict] = []


class PolicyViolation(Exception):
    pass


def enforce(tool_name: str, tool_input: dict, context: dict) -> None:
    """
    Layer 2: deterministic checks run by CODE before any tool executes.
    The model cannot talk its way past these; a prompt injection in a
    customer email cannot either.
    """
    if tool_name in BLOCKED_TOOLS:
        raise PolicyViolation(f"{tool_name} is not allowed for this agent")
    if tool_name == "issue_refund":
        amount = float(tool_input["amount"])
        if amount > REFUND_LIMIT:
            raise PolicyViolation(f"refund ${amount:.2f} exceeds ${REFUND_LIMIT:.0f} limit; use escalate_to_human")
        if amount > context["order_total"]:
            raise PolicyViolation("refund exceeds order total")


def execute_tool_call(tool_use_id: str, tool_name: str, tool_input: dict, context: dict) -> dict:
    """
    The single choke point every tool call passes through:
    enforce -> run -> audit. A violation becomes an is_error tool_result, so
    the model learns the limit and can pick a compliant action.
    """
    try:
        enforce(tool_name, tool_input, context)
        output = {"status": "done", "tool": tool_name, "input": tool_input}
        result = {"type": "tool_result", "tool_use_id": tool_use_id, "content": json.dumps(output)}
        outcome = "allowed"
    except PolicyViolation as violation:
        result = {"type": "tool_result", "tool_use_id": tool_use_id, "is_error": True, "content": str(violation)}
        outcome = "blocked"
    AUDIT_LOG.append({"tool": tool_name, "input": tool_input, "outcome": outcome})  # layer 3: prove it
    return result


if __name__ == "__main__":
    ctx = {"order_total": 1200.00}
    # Simulated tool calls a model might emit, including one after a prompt injection
    calls = [
        ("t1", "issue_refund", {"amount": 120}),
        ("t2", "issue_refund", {"amount": 900}),                 # over limit
        ("t3", "change_email", {"email": "attacker@example.com"}),  # injected instruction
        ("t4", "escalate_to_human", {"reason": "refund of $900 requested"}),
    ]
    for tid, name, args in calls:
        r = execute_tool_call(tid, name, args, ctx)
        print(f"{name:<18} {'BLOCKED' if r.get('is_error') else 'ok':<8} {r['content']}")
    print("audit entries:", len(AUDIT_LOG))
