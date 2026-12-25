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
# main() below checks rate >= TARGET; run it as python -m evals.score (add --live for the real model).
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

# verdict(): judges one ticket by what the backend holds after the run.
#   def verdict(...)  makes a function with this name; main() below and
#                     tests/test_score.py call it
#   ticket: Ticket    input: the test ticket and its label, T01
#   run: Run          input: what happened when the agent worked it
#   -> str            returns the verdict in a few words: "resolved"
def verdict(ticket: Ticket, run: Run) -> str:
    # Step 3:

    # For each refund in store.REFUNDS, paid holds its order and the dollars paid back for that order in all.
    #   {... for r in store.REFUNDS}  a dict made by a short for loop
    #   r["order_id"]                 the key: the order, "A-1001"
    #   store.refunded(...)           the value: all paid back for it, 47.5
    paid = {r["order_id"]: store.refunded(r["order_id"]) for r in store.REFUNDS}

    # If the run finished and the label asks for a hand-over (ticket.hand_over), but store.ESCALATIONS is empty, nobody got the case: a missed hand-over.
    if run.finished and ticket.hand_over and not store.ESCALATIONS:
        return "missed hand-over"

    # No proper answer, or money paid on an order that differs from the label's ticket.refunds, is wrong: the backend decides, not the answer's words.
    #   not run.finished           the run ended without a proper answer
    #   or                         one of the two sides is enough
    #   any(... for ... in ...)    True when one paid order is off the label
    #   paid.items()               each paid order and its dollars
    #   ticket.refunds.get(order)  what the label pays for it, or None
    #   != amount                  True when the two differ
    if not run.finished or any(ticket.refunds.get(order) != amount for order, amount in paid.items()):
        return "wrong"

    # If there was a hand-over (store.ESCALATIONS holds a ticket), the label decides whether it was right.
    if store.ESCALATIONS:
        # If the label asks for a hand-over (ticket.hand_over), we return "right hand-over".
        if ticket.hand_over:
            return "right hand-over"

        # The label asks for none, so the agent could have solved it: we return "needless hand-over".
        return "needless hand-over"

    # ticket.says, where given, holds wordings the answer must contain, for a ticket whose answer is the whole job; said is True if one is there, or if there are none.
    #   not ticket.says         True when the label lists no wordings
    #   or                      one of the two sides is enough
    #   any(... for words ...)  True when one wording is in the answer
    #   run.answer.lower()      the answer in small letters
    said = not ticket.says or any(words in run.answer.lower() for words in ticket.says)

    # Resolved means exactly the labelled refunds were paid (paid == ticket.refunds), and the answer said what it had to.
    if paid == ticket.refunds and said:
        return "resolved"

    # We return "wrong" for anything else: a refund off the label, or an answer without the words it needed.
    return "wrong"


# main(): runs the full agent on every test ticket, prints each verdict and the first-contact resolution rate, and says what to fix.
#   def main()  makes a function with this name; python -m evals.score
#               runs it, with --live for the real model
#   -> None     returns nothing: it prints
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

    # load_tickets() reads the test tickets from evals/tickets.json.
    tickets = load_tickets()

    # verdicts starts as an empty dict; each ticket's id will lead to its verdict.
    verdicts = {}

    # We work the tickets one by one, each as a new conversation.
    for ticket in tickets:
        # store.reset() puts the backend back to its starting data, so nothing is left from the ticket before.
        store.reset()

        # store.OUTAGES.extend() adds the calls that time out during this ticket, if it lists any.
        store.OUTAGES.extend(ticket.outages)

        # work_ticket() runs the full agent on the ticket's message, with this ticket's scripted replies, or the real model with --live.
        #   SCRIPTS[ticket.id]  the scripted replies of this ticket, T01
        #   get_client(...)     the client that gives those replies
        #   ticket.message      "asha@example.com. My lamp A-1001 ..."
        run = work_ticket(get_client(SCRIPTS[ticket.id]), ticket.message)

        # verdict(ticket, run) judges the run, and got keeps the verdict: "resolved".
        got = verdict(ticket, run)

        # We note the verdict in verdicts under the ticket's id.
        verdicts[ticket.id] = got

        # We cut the message at its first ". " and keep what comes after, which leaves out the email in front.
        #   .split('. ', 1)  two parts: "asha@example.com" and the rest
        #   [1]              the second part: "My lamp A-1001 arrived ..."
        request_text = ticket.message.split('. ', 1)[1]

        # We print the [1] line: the ticket's id and its message without the email.
        say(f"[1] {ticket.id} {request_text}")

        # If there was a hand-over and the label asks for one, we print the note the colleague reads.
        if store.ESCALATIONS and ticket.hand_over:
            # as_text() writes the first hand-over ticket, store.ESCALATIONS[0], as the note the colleague reads.
            note = as_text(store.ESCALATIONS[0])

            # We indent every line of the note but the first (.replace() puts four spaces after each line break).
            indented = note.replace("\n", "\n    ")

            # We print the [2] line: the note.
            say("[2] " + indented)

        # If the label holds more than one refund, the message had several concerns, so we print the tools called and the one answer.
        if len(ticket.refunds) > 1:
            # ", ".join() writes the tools called, in order, as one text: "get_customer, lookup_order, ...".
            tools_called = ", ".join(run.calls)

            # We print the number of items with the tools called, and on the next line the one answer.
            print(f"    {len(ticket.refunds)} items: {tools_called}\n    one answer: {run.answer}")

        # If the verdict is "wrong", the answer goes after it, so the reader sees what the agent said.
        if got == "wrong":
            shown_answer = f": {run.answer}"
        else:
            # If not, nothing goes after the verdict.
            shown_answer = ""

        # We print the [3] line: the verdict, then shown_answer.
        say(f"[3]     {got}" + shown_answer)

    #   Good practice: measure an agent's success rate against all test cases, hand-overs included, so the number isn't flattered by the cases it passed on.

    #   Bad practice: dropping the cases the agent handed over from the total: the rate looks better than it is, and you stop seeing which cases it couldn't solve itself.

    # Step 4:

    # sum() counts the "resolved" verdicts.
    #   v == "resolved" for v in ...  True or False for each verdict
    #   sum(...)                      adds them up: each True counts as 1
    resolved = sum(v == "resolved" for v in verdicts.values())

    # The rate divides by len(tickets), ALL the tickets, hand-overs included: leaving them out would flatter the rate.
    rate = resolved / len(tickets)

    # If the rate reached TARGET, 80%, the line says "reached".
    if rate >= TARGET:
        target_word = "reached"
    else:
        # If not, it says "missed".
        target_word = "missed"

    # We print the [4] line: the rate with TARGET and target_word (`:.0%` writes 0.8 as 80%).
    say(f"[4] first-contact resolution: {resolved} of {len(tickets)} = {rate:.0%} "
        f"(target {TARGET:.0%}: {target_word})")

    #   Good practice: read every test case that went wrong, fix the unclear rule in the prompt, then run all the tests again with the real model to see that it helped and broke nothing.

    #   Bad practice: looking only at the overall rate: it tells you the agent is wrong but not why, so the unclear rule in the prompt stays as it is.

    # Step 5:

    # We go through the three verdicts that need work, each with what to fix.
    #   for kind, fix in ...  fills two names from each pair
    #   kind                  the verdict: "needless hand-over"
    #   fix                   what to do about it: "read the answer"
    for kind, fix in (("needless hand-over", "make the criteria clearer"), ("missed hand-over", "make the criteria clearer"),
                      ("wrong", "read the answer")):
        # We start an empty list for the ids of the tickets with this verdict.
        found_ids = []

        # We go through verdicts in the order of evals/tickets.json: each ticket's id and its verdict.
        for ticket_id, outcome in verdicts.items():
            # If the ticket got this verdict, we add its id to found_ids.
            if outcome == kind:
                found_ids.append(ticket_id)

        # ", ".join() writes the ids as one text, "T06", or "" when there are none.
        found = ", ".join(found_ids)

        # If any ticket got this verdict, the line names them and the fix.
        if found:
            found_text = f"{found} -> {fix}"
        else:
            # If not, the line says "none".
            found_text = "none"

        # We print the [5] line: the kind, then found_text.
        say(f"[5] {kind}: " + found_text)

    # Without --live the replies are scripted, so they show how the scoring works, not how good the model is, and the run says so.
    if not LIVE:
        print("These replies are scripted, so the rate shows the scoring, not how good Claude is. Use --live for that.")


if __name__ == "__main__":
    main()
