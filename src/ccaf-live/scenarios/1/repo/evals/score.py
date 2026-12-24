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


#   Good practice: score an agent by what changed in the backend (money paid, tickets opened), not by what its answer claims it did.

#   Bad practice: counting "your refund is on its way" as a success: the answer may claim a refund that was never paid.

# We define verdict(): it judges one ticket by what the backend holds after the run, and returns the verdict as a few words (-> str).
def verdict(ticket: Ticket, run: Run) -> str:
    # Step 3:

    # For each refund in store.REFUNDS, paid holds its order_id and store.refunded(), the dollars paid back for that order in all (the braces are a short for loop that builds a dict).
    paid = {r["order_id"]: store.refunded(r["order_id"]) for r in store.REFUNDS}

    # If the run finished, the label asks for a hand-over (ticket.hand_over) and store.ESCALATIONS is empty, it is a missed hand-over.
    if run.finished and ticket.hand_over and not store.ESCALATIONS:
        return "missed hand-over"

    # No proper answer (run.finished is False), or money paid on an order that differs from the label's ticket.refunds, is wrong.
    if not run.finished or any(ticket.refunds.get(order) != amount for order, amount in paid.items()):
        return "wrong"

    # A hand-over is right only if the label asks for one; otherwise it is needless (`a if … else b` picks one of the two).
    if store.ESCALATIONS:
        return "right hand-over" if ticket.hand_over else "needless hand-over"

    # ticket.says, where given, holds wordings the answer must contain, in lower case, for a ticket whose answer is the whole job; said is True if one is there, or if there are none.
    said = not ticket.says or any(words in run.answer.lower() for words in ticket.says)

    # Resolved means exactly the labelled refunds were paid (paid == ticket.refunds), and the answer said what it had to; anything else is wrong.
    return "resolved" if paid == ticket.refunds and said else "wrong"


# We define main(): it runs the full agent on every test ticket, prints each verdict and the first-contact resolution rate, and says what to fix.
def main() -> None:
    # We import as_text(), which writes a hand-over ticket as the note the colleague reads.
    from agent.handoff import as_text

    # We import work_ticket(), which runs the full agent on a case with a single message.
    from agent.support_agent import work_ticket

    # LIVE is True when the run was started with --live; get_client() gives the scripted client, or the real one with --live.
    from claude_env import LIVE, get_client

    # SCRIPTS holds the scripted replies of each test ticket, under its id.
    from demo.ticket_replies import SCRIPTS

    # We import explained(), which makes a print() that puts a step's note above that step's first line.
    from explain import explained

    # say prints like print(), and above the first line that starts with [n] it prints note n of this dict.
    say = explained({
        1: "The agent gets test tickets with a known right outcome. Each is a new conversation, so nothing leaks between them.",
        2: "The colleague can't see the chat, so the note holds all they need: the cause, the amount and what to do next.",
        3: "The backend shows what was done; the answer only claims it. Where an answer is the whole job, its words are checked.",
        4: "A right hand-over is good work, but not a first-contact resolution. It stays in the total.",
        5: "The ones that went wrong say what to fix. A needless hand-over means the criteria are unclear.",
    })

    # load_tickets() reads the test tickets from evals/tickets.json; verdicts starts as an empty dict.
    tickets, verdicts = load_tickets(), {}

    # We work the tickets one by one, each as a new conversation.
    for ticket in tickets:
        # store.reset() puts the backend back to its starting data, so nothing is left from the ticket before.
        store.reset()

        # store.OUTAGES.extend() adds the calls that time out during this ticket, if it lists any.
        store.OUTAGES.extend(ticket.outages)

        # work_ticket() runs the full agent on the ticket's message, with this ticket's scripted replies, SCRIPTS[ticket.id], or the real model with --live.
        run = work_ticket(get_client(SCRIPTS[ticket.id]), ticket.message)

        # verdict(ticket, run) judges the run; the verdict goes into verdicts under the ticket's id, and into got (`a = b = c` sets both).
        verdicts[ticket.id] = got = verdict(ticket, run)

        # We print the [1] line: the ticket's id and its message after the first ". ", which leaves out the email in front (split('. ', 1)[1]).
        say(f"[1] {ticket.id} {ticket.message.split('. ', 1)[1]}")

        # If there was a hand-over and the label asks for one, we print the [2] line: the note as the colleague reads it, as_text(), each line indented.
        if store.ESCALATIONS and ticket.hand_over:
            say("[2] " + as_text(store.ESCALATIONS[0]).replace("\n", "\n    "))

        # If the label holds more than one refund, the message had several concerns, so we print the tools called and the one answer.
        if len(ticket.refunds) > 1:
            print(f"    {len(ticket.refunds)} items: {', '.join(run.calls)}\n    one answer: {run.answer}")

        # We print the [3] line with the verdict, and the answer too when the verdict is "wrong".
        say(f"[3]     {got}" + (f": {run.answer}" if got == "wrong" else ""))

    #   Good practice: measure an agent's success rate against all test cases, hand-overs included, so the number isn't flattered by the cases it passed on.

    #   Bad practice: dropping the cases the agent handed over from the total: the rate looks better than it is, and you stop seeing which cases it couldn't solve itself.

    # Step 4:

    # sum() counts the "resolved" verdicts (each True counts as 1).
    resolved = sum(v == "resolved" for v in verdicts.values())

    # The rate divides by len(tickets), ALL the tickets, hand-overs included.
    rate = resolved / len(tickets)

    # The rate is printed with TARGET, 80%, and whether it was reached (`:.0%` writes 0.8 as 80%).
    say(f"[4] first-contact resolution: {resolved} of {len(tickets)} = {rate:.0%} "
        f"(target {TARGET:.0%}: {'reached' if rate >= TARGET else 'missed'})")

    #   Good practice: read every test case that went wrong, fix the unclear rule in the prompt, then run all the tests again with the real model to see that it helped and broke nothing.

    #   Bad practice: looking only at the overall rate: it tells you the agent is wrong but not why, so the unclear rule in the prompt stays as it is.

    # Step 5:

    # We go through the three verdicts that need work, each with what to fix.
    for kind, fix in (("needless hand-over", "make the criteria clearer"), ("missed hand-over", "make the criteria clearer"),
                      ("wrong", "read the answer")):
        # found lists the ticket ids with that verdict, in the order of evals/tickets.json.
        found = ", ".join(t for t, v in verdicts.items() if v == kind)

        # We print the [5] line: the kind, then its ticket ids and the fix, or "none".
        say(f"[5] {kind}: " + (f"{found} -> {fix}" if found else "none"))

    # Without --live the replies are scripted, so they show how the scoring works, not how good the model is, and the run says so.
    if not LIVE:
        print("These replies are scripted, so the rate shows the scoring, not how good Claude is. Use --live for that.")


if __name__ == "__main__":
    main()
