"""
S1.6 · The full agent, its hand-over note, and a score against 80%
Domain 1 · Agentic Architecture & Orchestration (27%)

WHAT THE EXAM TESTS
  - Hooks for the hard rules, a prompt with criteria for the judgement
    calls, case facts for exact values: one agent uses all three.
  - The person who takes over does not see the chat. The hand-over needs
    the customer id, the root cause, the refund amount and a recommended
    action.
  - A message with several concerns is split into items, each is looked
    into with the same shared context, and the customer gets one answer.
  - The rate is too low and easy cases go to a person? First make the
    escalation criteria in the prompt explicit, with examples of both
    sides.

KEY IDEAS
  - Judge by the state of the backend, not by what the agent says it
    did.
  - A right hand-over is good work, but not a first-contact resolution.
    It stays in the total, so the rate is honest.
  - Distractor: "count every closed chat as resolved". Wrong: a customer
    who gave up also closes the chat.
  - Distractor: "escalate less to reach 80%". Wrong: only needless
    hand-overs should go. A missed one isn't a solved case: the customer
    got an answer nobody was allowed to give.
  - Distractor: "hand over the whole transcript". Wrong: the person has
    to find the case in it. Send a structured note.

RUN
  python -m evals.score          scripted: shows how scoring works
  python -m evals.score --live   real Claude, ten tickets; read the
                                 answers marked "wrong"
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

from agent.loop import Run
from backend import store

TARGET = 0.80


@dataclass
class Ticket:
    """A test case and its label: what a good support agent would have done."""
    id: str
    message: str
    refunds: dict = field(default_factory=dict)  # order id -> dollars that should be paid
    hand_over: bool = False
    says: list = field(default_factory=list)  # if given, the answer must contain one of these wordings
    outages: list = field(default_factory=list)  # calls that time out during this ticket


def load_tickets() -> list[Ticket]:
    return [Ticket(**t) for t in json.loads((Path(__file__).parent / "tickets.json").read_text(encoding="utf-8"))]


def verdict(ticket: Ticket, run: Run) -> str:
    # Step 3: Judge by the backend: which refunds exist, and is there a hand-over? "Your refund is on its
    # way" proves nothing. The answer's text is checked only where the answer is the whole job.
    paid = {r["order_id"]: store.refunded(r["order_id"]) for r in store.REFUNDS}
    if run.finished and ticket.hand_over and not store.ESCALATIONS:
        return "missed hand-over"
    if not run.finished or any(ticket.refunds.get(order) != amount for order, amount in paid.items()):
        return "wrong"  # no proper answer, or money paid that shouldn't have been
    if store.ESCALATIONS:
        return "right hand-over" if ticket.hand_over else "needless hand-over"
    said = not ticket.says or any(words in run.answer.lower() for words in ticket.says)
    return "resolved" if paid == ticket.refunds and said else "wrong"


def main() -> None:
    from agent.handoff import as_text
    from agent.support_agent import work_ticket
    from claude_env import LIVE, get_client
    from demo.ticket_replies import SCRIPTS
    from explain import explained

    say = explained({
        1: "The agent gets test tickets with a known right outcome. Each is a new conversation, so nothing leaks between them.",
        2: "The colleague can't see the chat, so the note holds all they need: the cause, the amount and what to do next.",
        3: "The backend shows what was done; the answer only claims it. Where an answer is the whole job, its words are checked.",
        4: "A right hand-over is good work, but not a first-contact resolution. It stays in the total.",
        5: "The ones that went wrong say what to fix. A needless hand-over means the criteria are unclear.",
    })

    tickets, verdicts = load_tickets(), {}
    for ticket in tickets:
        store.reset()
        store.OUTAGES.extend(ticket.outages)
        run = work_ticket(get_client(SCRIPTS[ticket.id]), ticket.message)
        verdicts[ticket.id] = got = verdict(ticket, run)
        say(f"[1] {ticket.id} {ticket.message.split('. ', 1)[1]}")
        if store.ESCALATIONS and ticket.hand_over:
            say("[2] " + as_text(store.ESCALATIONS[0]).replace("\n", "\n    "))
        if len(ticket.refunds) > 1:  # several concerns in one message
            print(f"    {len(ticket.refunds)} items: {', '.join(run.calls)}\n    one answer: {run.answer}")
        say(f"[3]     {got}" + (f": {run.answer}" if got == "wrong" else ""))

    # Step 4: The rate is resolved tickets out of ALL tickets. A right hand-over is good work but not a
    # first-contact resolution, so it stays in the total; leaving it out would flatter the number.
    resolved = sum(v == "resolved" for v in verdicts.values())
    rate = resolved / len(tickets)
    say(f"[4] first-contact resolution: {resolved} of {len(tickets)} = {rate:.0%} "
        f"(target {TARGET:.0%}: {'reached' if rate >= TARGET else 'missed'})")

    # Step 5: Then read the ones that went wrong: they say what to fix. A needless hand-over means the prompt's
    # criteria are unclear. A missed one is worse, because a customer got an answer nobody was allowed to give.
    for kind, fix in (("needless hand-over", "make the criteria clearer"), ("missed hand-over", "make the criteria clearer"),
                      ("wrong", "read the answer")):
        found = ", ".join(t for t, v in verdicts.items() if v == kind)
        say(f"[5] {kind}: " + (f"{found} -> {fix}" if found else "none"))
    if not LIVE:
        print("These replies are scripted, so the rate shows the scoring, not how good Claude is. Use --live for that.")


if __name__ == "__main__":
    main()
