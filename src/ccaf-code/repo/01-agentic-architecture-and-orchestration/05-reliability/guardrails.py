"""
Topic 1.13 · Programmatic enforcement vs. prompt-based guardrails
Domain 1 · Agentic Architecture & Orchestration (27%)

WHAT THE EXAM TESTS
  - Prompt-based guardrails ("never refund more than $500") are guidance: the model usually
    follows them, but they are probabilistic and can be overridden by injection or confusion.
  - Programmatic enforcement (code that checks every tool call before it runs) is deterministic.
  - Rule of thumb: anything with financial, legal, security or safety impact MUST be enforced
    in code. Use the prompt as well, so the model rarely hits the hard stop.
  - Where enforcement lives: in the tool executor / a pre-tool-use hook, NOT in the model's output.

KEY IDEAS
  - Defence in depth: prompt (steer) + schema (shape) + code check (enforce) + audit log (prove).
  - When code blocks a call, return a tool_result is_error=True explaining the limit, so the
    model can choose a compliant path (e.g. escalate instead of refunding).
  - The same idea in Claude Code: permissions deny rules and PreToolUse hooks (Domain 2).
  - Distractor: "make the system prompt more emphatic (CAPS, 'CRITICAL')". Still not enforcement.

RUN
  python 05-reliability/guardrails.py     # offline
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
