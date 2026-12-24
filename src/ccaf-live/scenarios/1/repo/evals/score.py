"""
Score the full agent on test tickets, against a target of 80%.

Each ticket is judged by what the backend holds, not by the answer.
  - A right hand-over's note is printed as the colleague reads it.

Run:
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

# The goal: 80%+ first-contact resolution, counted as resolved tickets out of ALL tickets.
# main() below checks rate >= TARGET; run it as python -m evals.score (add --live for real Claude).
TARGET = 0.80


# One test ticket from evals/tickets.json: returns (T01 lamp refund), billing disputes
# (T09 charged twice) and account issues (T08 membership tier), each with its right outcome.
# Built by load_tickets() as Ticket(**t); main() works each one and judges it with verdict().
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
    # Step 3: Judge first-contact resolution by the backend: the refunds paid and the hand-overs opened.
    #
    #   An answer like "Your refund is on its way" proves nothing; store.REFUNDS shows whether the money really went, and store.ESCALATIONS whether a person got the case.
    #
    #   Good practice: score an agent by what changed in the backend (money paid, tickets opened), not by what its answer claims it did.
    #   Bad practice: counting "your refund is on its way" as a success: the answer may claim a refund that was never paid.
    #
    #   The fix is to compare what the backend holds with the ticket's label, and to read the answer's words only where they are the whole job: verdict(ticket, run).
    # paid adds up store.refunded(order_id) for every order that got money back during this ticket.
    paid = {r["order_id"]: store.refunded(r["order_id"]) for r in store.REFUNDS}
    # A ticket labelled hand_over that finished without one is a missed hand-over.
    if run.finished and ticket.hand_over and not store.ESCALATIONS:
        return "missed hand-over"
    # No proper answer, or money paid that the label doesn't allow, is wrong.
    if not run.finished or any(ticket.refunds.get(order) != amount for order, amount in paid.items()):
        return "wrong"
    # A hand-over is right only if the label asks for one; otherwise it is needless.
    if store.ESCALATIONS:
        return "right hand-over" if ticket.hand_over else "needless hand-over"
    # ticket.says, where given, holds wordings the answer must contain, for a ticket whose answer is the whole job.
    said = not ticket.says or any(words in run.answer.lower() for words in ticket.says)
    # Resolved means exactly the labelled refunds were paid, and the answer said what it had to.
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

    # Step 4: Measure the target of 80%+ first-contact resolution: resolved tickets out of ALL tickets.
    #
    #   In the scripted run 7 of 10 tickets are resolved and 2 are right hand-overs; leaving those 2 out would give 7 of 8, 88%, and flatter the agent: a right hand-over is good work, but not a first-contact resolution.
    #
    #   Good practice: measure an agent's success rate against all test cases, hand-overs included, so the number isn't flattered by the cases it passed on.
    #   Bad practice: dropping the cases the agent handed over from the total: the rate looks better than it is, and you stop seeing which cases it couldn't solve itself.
    #
    #   The fix is resolved / len(tickets), compared with TARGET, near the end of main().
    # resolved counts only the verdict "resolved"; a right hand-over still counts in len(tickets).
    resolved = sum(v == "resolved" for v in verdicts.values())
    rate = resolved / len(tickets)
    # The rate is printed with TARGET, 80%, and whether it was reached.
    say(f"[4] first-contact resolution: {resolved} of {len(tickets)} = {rate:.0%} "
        f"(target {TARGET:.0%}: {'reached' if rate >= TARGET else 'missed'})")

    # Step 5: Read the tickets that went wrong, and fix the explicit escalation criteria where a hand-over was wrong.
    #
    #   In the scripted run T06, an angry customer with a simple refund, was handed over: a needless hand-over points at unclear criteria in the prompt, and a missed one would be worse: the agent would decide something only a person may decide.
    #
    #   Good practice: read every test case that went wrong, fix the unclear rule in the prompt, then run all the tests again with real Claude to see that it helped and broke nothing.
    #   Bad practice: looking only at the overall rate: it tells you the agent is wrong but not why, so the unclear rule in the prompt stays as it is.
    #
    #   The fix is a list of tickets per kind of verdict, each with what to fix, at the end of main().
    # Each kind of verdict comes with its fix: clearer criteria for a wrong hand-over, a read of the answer for "wrong".
    for kind, fix in (("needless hand-over", "make the criteria clearer"), ("missed hand-over", "make the criteria clearer"),
                      ("wrong", "read the answer")):
        # found lists the ticket ids with that verdict, in the order of evals/tickets.json.
        found = ", ".join(t for t, v in verdicts.items() if v == kind)
        say(f"[5] {kind}: " + (f"{found} -> {fix}" if found else "none"))
    # Scripted replies show how the scoring works, not how good Claude is, so the run says so.
    if not LIVE:
        print("These replies are scripted, so the rate shows the scoring, not how good Claude is. Use --live for that.")


if __name__ == "__main__":
    main()
