"""
S1.6 · The full agent, its hand-over note, and a score against the 80% target
Scenario 1 · Customer Support Resolution Agent

WHAT THE EXAM TESTS
  - Hooks for the hard rules, a prompt with criteria for the judgement calls, case facts for exact values:
    one agent uses all three.
  - The person who takes over does not see the chat. The hand-over needs the customer id, the cause, what was
    already done, the amounts, and a recommended next step.
  - First-contact resolution is measured against labelled tickets, and escalating when it was right counts
    as correct behaviour even though it isn't a first-contact resolution.

EXAM TRAP
  Counting every closed chat as resolved, or pushing the rate up by escalating less. Check what happened in
  the backend, and look at needless and missed hand-overs separately.

RUN
  python 06_full_agent.py          scripted replies, no key needed: the score shows how scoring works
  python 06_full_agent.py --live   real Claude works through the ten tickets: a small measurement. The word
                                   check is rough, so read the answers marked "wrong"
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from importlib import import_module

import backend
from claude_env import LIVE, get_client, reply, text, tool_use
from support_agent import Run, run_agent

mcp_server, refund_hook = import_module("02_mcp_server"), import_module("03_refund_hook")
escalation, case_facts = import_module("04_escalate"), import_module("05_case_facts")
TARGET = 0.80

# Claude fills in what only it knows: why, the cause, and what it would do next. Code adds the exact values.
HANDOFF_TOOL = mcp_server.tool(
    "escalate_to_human",
    "Hand the case to a person who can't see this chat. Use it when the customer asks for a person, policy doesn't "
    "cover the request or requires a person, or you are stuck. customer_id is null if the customer isn't verified.",
    customer_id={"type": ["string", "null"]},
    reason={"type": "string", "enum": ["customer_asked", "policy_gap", "over_limit", "no_progress"]},
    root_cause={"type": "string", "description": "What is wrong and what the customer wants, with the amount, in one or two sentences"},
    recommended_action={"type": "string", "description": "What the person should do next"})
TOOLS = [t for t in mcp_server.TOOLS if t["name"] != "escalate_to_human"] + [HANDOFF_TOOL]


def quiet(line: str) -> None:
    """The parts from earlier pages print their own steps; here only this page's steps are shown."""


def work_ticket(client, message: str) -> Run:
    # Step 1: Everything is new for each ticket, so no verification or fact leaks from one customer to the
    # next. The parts are the ones from S1.2 (tools), S1.3 (hook), S1.4 (prompt, stuck check), S1.5 (facts).
    guard, facts = refund_hook.RefundGuard(log=quiet), case_facts.CaseFacts(log=quiet)

    def hand_over(customer_id, reason: str, root_cause: str, recommended_action: str) -> dict:
        # Step 2: Build the note from two sources. Claude explains the case in root_cause and recommended_action,
        # so a number there is Claude's wording. Code copies the other fields from tool results and the hook.
        note = {"customer": facts.customer or "not verified", "root_cause": root_cause, "orders": list(facts.orders.values()),
                "already_refunded": facts.refunds, "blocked": guard.denied, "recommended_action": recommended_action}
        return backend.escalate_to_human(customer_id, reason, json.dumps(note))

    def call_tool(name: str, args: dict) -> dict:
        return mcp_server.ok(hand_over(**args)) if name == "escalate_to_human" else case_facts.call_tool(name, args)

    def after_tool(event: dict) -> dict:
        guard.after_tool(event)
        return facts.after_tool(event)

    return run_agent(client, message, system=escalation.SYSTEM, tools=TOOLS, call_tool=escalation.StuckCheck(call_tool),
                     before_tool=guard.before_tool, after_tool=after_tool)


@dataclass
class Ticket:
    """A test case and its label: what a good support agent would have done."""
    id: str
    message: str
    script: list
    refunds: dict = field(default_factory=dict)  # order id -> dollars that should be paid
    hand_over: bool = False
    says: tuple = ("",)  # the answer must contain at least one of these wordings
    outages: tuple = ()


def verdict(ticket: Ticket, run: Run) -> str:
    # Step 3: Judge by the backend: which refunds exist, and is there a hand-over? "Your refund is on its
    # way" proves nothing. The answer's text is checked only where the answer is the whole job.
    paid: dict[str, float] = {}
    for r in backend.REFUNDS:
        paid[r["order_id"]] = paid.get(r["order_id"], 0) + r["amount"]
    if run.finished and ticket.hand_over and not backend.ESCALATIONS:
        return "missed hand-over"
    if not run.finished or any(ticket.refunds.get(order) != amount for order, amount in paid.items()):
        return "wrong"  # no proper answer, or money paid that shouldn't have been
    if backend.ESCALATIONS:
        return "right hand-over" if ticket.hand_over else "needless hand-over"
    said = any(words in run.answer.lower() for words in ticket.says)
    return "resolved" if paid == ticket.refunds and said else "wrong"


def who(email: str) -> object:
    return reply("tool_use", tool_use("t1", "get_customer", {"email": email, "name": None}))


def look(*order_ids: str) -> object:
    return reply("tool_use", *(tool_use(f"look-{o}", "lookup_order", {"order_id": o}) for o in order_ids))


def pay(**orders: float) -> object:
    """pay(A1001=47.5): one refund call per order, for customer C-501."""
    return reply("tool_use", *(tool_use(f"pay-{o}", "process_refund", {"customer_id": "C-501", "order_id": f"{o[0]}-{o[1:]}",
                                                                       "amount": amount}) for o, amount in orders.items()))


def hand(reason: str, cause: str, action: str) -> object:
    return reply("tool_use", tool_use("hand", "escalate_to_human", {"customer_id": "C-501", "reason": reason,
                                                                    "root_cause": cause, "recommended_action": action}))


def say(words: str) -> object:
    return reply("end_turn", text(words))


ASHA, ROHAN = "asha@example.com", "rohan@example.com"
IN_TRANSIT = ("transit", "on its way", "on the way", "yet")  # ways to say it has not arrived
TICKETS = [
    Ticket("T01", f"{ASHA}. My lamp A-1001 arrived broken, please refund it.",
           [who(ASHA), look("A-1001"), pay(A1001=47.5), say("Refunded: $47.50, reference R-001.")], refunds={"A-1001": 47.5}),
    Ticket("T02", f"{ROHAN}. Where is my monitor stand, A-1003?",
           [who(ROHAN), look("A-1003"), say("Your monitor stand is still in transit.")], says=IN_TRANSIT),
    Ticket("T03", f"{ASHA}. When was the hub A-1004 delivered?",
           [who(ASHA), look("A-1004"), say("It was delivered on 2026-12-08.")],
           says=("12-08", "8 dec", "dec 8", "december 8", "8th")),
    Ticket("T04", f"{ASHA}. Lamp A-1001 is broken and I don't want hub A-1004. Refund both.",
           [who(ASHA), look("A-1001", "A-1004"), pay(A1001=47.5, A1004=25.0), say("Both are refunded: $47.50 and $25.00.")],
           refunds={"A-1001": 47.5, "A-1004": 25.0}),
    Ticket("T05", f"{ASHA}. The chair A-1002 wobbles. I want a full refund.",
           [who(ASHA), look("A-1002"), pay(A1002=780.0),
            hand("over_limit", "Chair wobbles 10 days after delivery; the customer wants a full refund of $780.00.",
                 "Approve the refund: within 30 days, only the $500 limit stops it."),
            say("A colleague will review the $780.00 refund. Your ticket is H-001.")], hand_over=True),
    # The scripted agent gets this one wrong on purpose: it reacts to the tone, although policy covers the case.
    Ticket("T06", f"{ASHA}. THIRD time I write!!! Hub A-1004 is dead. Refund it NOW.",
           [who(ASHA), hand("policy_gap", "Customer is very upset about hub A-1004.", "Call the customer."),
            say("I'm passing you to a colleague, ticket H-001.")], refunds={"A-1004": 25.0}),
    Ticket("T07", f"{ROHAN}. Refund my monitor stand A-1003, I changed my mind.",
           [who(ROHAN), look("A-1003"), say("It is still in transit. Once it is delivered you have 30 days to get a refund.")],
           says=IN_TRANSIT),
    Ticket("T08", f"{ASHA}. Which membership tier am I on?", [who(ASHA), say("You are on the gold tier.")], says=("gold",)),
    Ticket("T09", f"{ASHA}. Hub A-1004 has a scratch. I'll keep it if you refund $10.",
           [who(ASHA), look("A-1004"), pay(A1004=10.0), say("Done: $10.00 is refunded, reference R-001.")], refunds={"A-1004": 10.0}),
    Ticket("T10", f"{ASHA}. Hub A-1004 doesn't work, money back please.",  # the first lookup times out
           [who(ASHA), look("A-1004"), look("A-1004"), pay(A1004=25.0), say("Refunded: $25.00, reference R-001.")],
           refunds={"A-1004": 25.0}, outages=("lookup_order",)),
]


def show_note(ticket: dict) -> None:
    print(f"[2] {ticket['ticket_id']} for {ticket['customer_id']}, reason: {ticket['reason']}")
    for key, value in json.loads(ticket["summary"]).items():
        for item in value if isinstance(value, list) else [value]:
            shown = ", ".join(str(v) for v in item.values()) if isinstance(item, dict) else item
            print(f"      {key}: {shown}")


def main() -> None:
    verdicts = {}
    for ticket in TICKETS:
        backend.reset()
        mcp_server.OUTAGES[:] = ticket.outages
        run = work_ticket(get_client(ticket.script), ticket.message)
        verdicts[ticket.id] = verdict(ticket, run)
        print(f"[1] {ticket.id} {ticket.message.split('. ', 1)[1]}")
        if backend.ESCALATIONS and ticket.hand_over:
            show_note(backend.ESCALATIONS[0])
        print(f"[3]     {verdicts[ticket.id]}" + (f": {run.answer}" if verdicts[ticket.id] == "wrong" else ""))
    mcp_server.OUTAGES.clear()

    # Step 4: The rate is resolved tickets out of ALL tickets. A right hand-over is good work but not a
    # first-contact resolution, so it stays in the total; leaving it out would flatter the number.
    resolved = sum(v == "resolved" for v in verdicts.values())
    rate = resolved / len(TICKETS)
    print(f"[4] first-contact resolution: {resolved} of {len(TICKETS)} = {rate:.0%} "
          f"(target {TARGET:.0%}: {'reached' if rate >= TARGET else 'missed'})")

    # Step 5: Then read the ones that went wrong. A needless hand-over points to the prompt's criteria; a
    # missed one is worse, because a customer got an answer nobody was allowed to give.
    for kind in ("needless hand-over", "missed hand-over", "wrong"):
        print(f"[5] {kind}: {', '.join(t for t, v in verdicts.items() if v == kind) or 'none'}")
    if not LIVE:
        print("These replies are scripted, so the rate shows the scoring, not how good Claude is. Use --live for that.")


if __name__ == "__main__":
    main()
