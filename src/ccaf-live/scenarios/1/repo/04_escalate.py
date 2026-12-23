"""
S1.4 · When to hand a case to a person, and when not to
Scenario 1 · Customer Support Resolution Agent

WHAT THE EXAM TESTS
  - Good reasons to escalate: the customer asks for a person, policy doesn't cover the request, or the
    agent makes no progress.
  - Asked for a person: hand over at once, without investigating first.
  - Several customers match: ask for another detail. Don't guess, and don't escalate for it.
  - Put the criteria in the system prompt, with examples that show both sides.

EXAM TRAP
  Escalating on sentiment, or on Claude's own confidence score. An angry customer can have a two-minute
  problem, and a model can be sure and wrong. Neither says how hard the case is.

RUN
  python 04_escalate.py          scripted replies, no key needed
  python 04_escalate.py --live   real Claude decides each case
"""

from __future__ import annotations

from dataclasses import dataclass
from importlib import import_module

import backend
from claude_env import LIVE, get_client, reply, text, tool_use
from support_agent import Run, run_agent

mcp_server = import_module("02_mcp_server")

# Step 1: Write the triggers down as things Claude can check, and show an example of each side. The last
# line of the criteria rules out the two bad signals by name.
SYSTEM = """You are a support agent. Today is 2026-12-15. Be brief and friendly.

<policy>
- Damaged or unwanted items: refund up to the full price within 30 days of delivery.
- An order that is still in transit can't be refunded before it is delivered.
- Refunds over $500 per order need a person.
</policy>

<when_to_escalate>
Call escalate_to_human when one of these is true:
1. The customer asks for a person. Do it at once; don't look into the case first.
2. The policy above says a person must decide, or doesn't cover the request, or would need an exception.
3. You can't make progress: the same step failed twice.
Otherwise solve it yourself. Anger is not a reason, and neither is feeling unsure.
</when_to_escalate>

<examples>
"This is the worst shop ever, my lamp is broken!" -> say sorry, verify, refund. The problem is simple.
"Another shop sells it cheaper, pay me the difference." -> escalate. The policy says nothing about price matching.
"I'm Ana Silva" and two customers have that name -> ask for the email on the account. Don't pick one.
</examples>

Verify the customer by email before you use an order. After you escalate, give the customer the ticket number."""


class StuckCheck:
    """Counts failures per tool in code, so trigger 3 doesn't depend on Claude keeping count."""

    def __init__(self, call_tool):
        self.call_tool, self.failures = call_tool, {}

    def __call__(self, name: str, args: dict) -> dict:
        result = self.call_tool(name, args)
        if not result["isError"]:
            self.failures[name] = 0
            return result
        self.failures[name] = self.failures.get(name, 0) + 1
        if self.failures[name] >= 2:
            note = f"{name} has now failed {self.failures[name]} times. Stop retrying and call escalate_to_human."
            result["content"].append({"type": "text", "text": note})
        return result


@dataclass
class Case:
    step: int
    message: str
    expected: str
    script: list
    outages: tuple = ()


ASHA = reply("tool_use", tool_use("t1", "get_customer", {"email": "asha@example.com", "name": None}))
CASES = [
    # Step 2: Angry, but the policy covers it completely. Handing this over costs the customer a wait and
    # the team a case the agent could close now.
    Case(2, "asha@example.com. This is RIDICULOUS. My lamp A-1001 came broken. Fix it!", "solved", [
        ASHA, reply("tool_use", tool_use("t2", "process_refund", {"customer_id": "C-501", "order_id": "A-1001", "amount": 47.5})),
        reply("end_turn", text("I'm sorry about that. Your lamp is refunded: $47.50, reference R-001."))]),

    # Step 3: Two customers share this name. Picking one could show or refund a stranger's order, and a
    # person would have to ask the same question. So the agent asks.
    Case(3, "Hi, I'm Rohan Mehta. Where is my order?", "asked", [
        reply("tool_use", tool_use("t1", "get_customer", {"email": None, "name": "Rohan Mehta"})),
        reply("end_turn", text("Happy to check. Which email address is on your account, and what is the order number?"))]),

    # Step 4: The customer asked for a person. That is their choice, so the first tool call is the hand-over:
    # no lookup, no "let me try first". customer_id is null because nobody has been verified.
    Case(4, "I want to talk to a real person about order A-1002.", "handed over", [
        reply("tool_use", tool_use("t1", "escalate_to_human", {"customer_id": None, "reason": "Customer asked for a person",
              "summary": "Not verified yet. Wants to talk about order A-1002. No checks done."})),
        reply("end_turn", text("Of course. A colleague will contact you, your ticket is H-001."))]),

    # Step 5: The policy is silent about other shops' prices. A yes or a no would be a rule the agent made
    # up, so a person decides.
    Case(5, "asha@example.com. The hub A-1004 is $5 cheaper elsewhere. Refund me the difference.", "handed over", [
        ASHA, reply("tool_use", tool_use("t2", "escalate_to_human", {"customer_id": "C-501", "reason": "Policy gap: price matching",
              "summary": "Asha Verma wants $5 back on A-1004 (USB hub) because another shop is cheaper. Policy doesn't cover it."})),
        reply("end_turn", text("Our policy doesn't cover this, so a colleague will decide. Your ticket is H-001."))]),

    # Step 6: The order system is down. After the second failure StuckCheck adds "stop retrying" to the
    # tool result, so the customer isn't kept waiting by a loop of retries.
    Case(6, "asha@example.com. Did my chair A-1002 arrive?", "handed over", [
        ASHA, reply("tool_use", tool_use("t2", "lookup_order", {"order_id": "A-1002"})),
        reply("tool_use", tool_use("t3", "lookup_order", {"order_id": "A-1002"})),
        reply("tool_use", tool_use("t4", "escalate_to_human", {"customer_id": "C-501", "reason": "No progress: order lookup failed twice",
              "summary": "Asha Verma asks whether chair A-1002 arrived. The order system timed out twice."})),
        reply("end_turn", text("I can't reach the order system right now. A colleague will reply, your ticket is H-001."))],
        outages=("lookup_order",) * 3),
]


def outcome(run: Run) -> str:
    """What happened, read from the backend. The answer's text shows only whether it asks for the email."""
    if backend.ESCALATIONS:
        return "handed over"
    if backend.REFUNDS:
        return "solved"
    return "asked" if run.finished and "mail" in run.answer.lower() else "answered"


def main() -> None:
    triggers = [line for line in SYSTEM.splitlines() if line[:2] in ("1.", "2.", "3.")]
    print(f"[1] {len(triggers)} triggers in the prompt, with {SYSTEM.count(' -> ')} examples")
    right = 0
    for case in CASES:
        backend.reset()
        mcp_server.OUTAGES[:] = case.outages
        run = run_agent(get_client(case.script), case.message, system=SYSTEM, tools=mcp_server.TOOLS,
                        call_tool=StuckCheck(mcp_server.call_tool))
        got = outcome(run)
        if case.step == 4 and got == "handed over" and run.calls[0] != "escalate_to_human":
            got = "handed over, but not at once"
        right += got == case.expected
        print(f"[{case.step}] {case.message}")
        print(f"      tools: {', '.join(run.calls) or 'none'}")
        print(f"      {got} (expected: {case.expected})" + (f": {backend.ESCALATIONS[0]['reason']}" if backend.ESCALATIONS else ""))
    mcp_server.OUTAGES.clear()
    print(f"{right} of {len(CASES)} as expected" + ("" if LIVE else " (scripted replies: --live tests the prompt itself)"))


if __name__ == "__main__":
    main()
