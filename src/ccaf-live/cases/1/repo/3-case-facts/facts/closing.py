"""
The last reply, checked against the case facts.

When the reply fails the check, a summary made from the facts goes out.
  - The customer keeps this reply, so it has to hold the specifics.
  - The check compares values, not meaning.
  - It finds a missing amount or a made-up reference, not a rude sentence.
"""

from __future__ import annotations

import re

from facts.case_facts import MUST_SAY, NO_MONEY, CaseFacts, money, quiet

VALUE = re.compile(r"\$\d[\d,]*(?:\.\d+)?|\b(?:C|O|R|H|TRK)-\d+\b|\b\d{4}-\d\d-\d\d\b")  # an amount, an id, a date

NOT_DONE = {"get_customer": "we could not find your account", "lookup_order": "we could not read the order status",
            "check_billing": "we could not check the charge", "process_refund": "a refund did not go through",
            "escalate_to_human": "a ticket could not be opened"}  # a failed call, in words for the customer


def values(text: str) -> set[str]:
    """Every amount, id and date in a text. Amounts in one form: $1047.5 and $1,047.50 are the same."""
    return {money(float(v[1:].replace(",", ""))) if v[0] == "$" else v for v in VALUE.findall(text)}


def missing(text: str, facts: CaseFacts) -> list[str]:
    """What the last reply must say and this text doesn't."""
    found, low = values(text), text.lower()
    return [v for v in facts.must_say() if v not in found and (VALUE.fullmatch(v) or v.lower() not in low)]


#   Good practice: Before a reply goes out, check its values against the facts both ways: every needed amount and reference is there, and none that the facts don't hold.

#   Bad practice: Sending the model's last reply unchecked: a vague "We've looked into both issues", or a made-up refund number, reaches the user in writing.

# closing_reply(): checks the last reply against the facts before it goes out.
#   def closing_reply(...)  makes a function with this name; close() in
#                           agent/conversation.py and main() call it
#   draft: str              input: the model's last reply, "We've looked
#                           into both issues and will help you."
#   facts: CaseFacts        input: the case's facts, filled by after_tool()
#   log=quiet               where the log goes; quiet (no output) by default
#   -> str                  returns the text the customer gets: the draft,
#                           or a summary made from the facts
def closing_reply(draft: str, facts: CaseFacts, log=quiet) -> str:
    # Step 7:

    # missing(draft, facts) lists the values the reply must say and doesn't; we add "<tool> failed" for every call in facts.failed (the brackets are a short for loop).
    #   missing(draft, facts)  values it leaves out: ["$47.50", "R-001"]
    #   for tool, _ in ...     each failed call: (tool, order); _ is the
    #                          order, not used here
    #   f"{tool} failed"       "check_billing failed"
    #   ... + [...]            one list: the first, then the second
    gone = missing(draft, facts) + [f"{tool} failed" for tool, _ in facts.failed]

    # values() finds every amount, id and date in the draft, as a set: {"$47.50", "R-001"}.
    in_draft = values(draft)

    # We get the facts as text, the same block the requests carry, with facts.block().
    block = facts.block()

    # values() finds every amount, id and date in the facts block, as a set.
    in_facts = values(block)

    # A value in the draft but not in the facts is unknown, perhaps made up (`-` on two sets keeps what only the first has); sorted() puts them in order.
    unknown = sorted(in_draft - in_facts)

    # We log what the reply leaves out and what it says that is not in the facts.
    #   ', '.join(gone)   the values in one line: "$47.50, R-001"
    #   ... or 'nothing'  "nothing" when the list is empty
    #   {...}             the same for unknown
    log(f"[7] the reply leaves out: {', '.join(gone) or 'nothing'}; not in the facts: {', '.join(unknown) or 'nothing'}")

    # If nothing is missing and nothing is made up, we return the draft: the reply goes out as the model wrote it.
    if not gone and not unknown:
        return draft

    #   Good practice: When a reply fails the check, send a summary that code builds from the facts in its place, so the user still gets an answer with exact values.

    #   Bad practice: Asking the model to summarize the conversation again, or sending the failed draft anyway: the same vague or invented values can come back.

    # Step 8:

    # We log that the draft is not sent and the customer gets the summary instead.
    log("[8] not sent; the customer gets the summary from the facts:")

    # We return summary(facts): the case in full from the facts, each order, who did what, and what is not done yet.
    return summary(facts)


def summary(facts: CaseFacts) -> str:
    """The case in full: each order with its overcharge, then who did what, then what is not done."""
    lines, known = ["Here is your case in full:"], facts.facts
    for about in dict.fromkeys(about for about, name in known if name in MUST_SAY):
        status, tracking, over = (known.get((about, name)) for name in ("status", "tracking number", "overcharge"))
        if status:
            line = f"- Order {about}: {status.value}{f' (before: {status.was})' if status.was else ''}, due {known[about, 'due'].value}"
            lines.append(line + (f". Tracking number: {tracking.value}, added by {known[about, 'tracking added by'].value}."
                                 if tracking.value != "none" else ". It has no tracking number yet."))
        if over:
            lines.append(f"- The charge for {about} was right." if over.value == NO_MONEY else
                         f"- You were charged {over.value} too much for {about}: {known[about, 'reason'].value}.")
    label = {"automated": "Done by our agent", "escalated": "Passed to a person"}
    lines += [f"- {label[a.by]}: {a.ref}, {a.what}." for a in facts.actions]
    lines += [f"- Not done yet: {NOT_DONE.get(tool, 'one step failed')}{f' for {order}' if order else ''}." for tool, order in facts.failed]
    return "\n".join(lines)
