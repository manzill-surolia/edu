"""
C1.3 · The last reply, checked against the case facts, and a summary made from the facts when it fails

The customer keeps this reply, so it has to hold the specifics. The check compares values, not meaning: it finds a missing
amount or a made-up reference, not a rude sentence.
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


def closing_reply(draft: str, facts: CaseFacts, log=quiet) -> str:
    # Step 7: Compare the last reply with the facts before the customer gets it. Nothing that matters may be
    # missing, and no amount, id or date may be in it that the facts don't have. Code can't see whether a
    # reply admits that a call failed, so an open failure always counts as left out.
    gone = missing(draft, facts) + [f"{tool} failed" for tool, _ in facts.failed]
    unknown = sorted(values(draft) - values(facts.block()))
    log(f"[7] the reply leaves out: {', '.join(gone) or 'nothing'}; not in the facts: {', '.join(unknown) or 'nothing'}")
    if not gone and not unknown:
        return draft

    # Step 8: A reply that fails the check is not sent. The customer gets this summary, which code writes
    # from the facts. It is less friendly, but every value in it is exact.
    log("[8] not sent; the customer gets the summary from the facts:")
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
