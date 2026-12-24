"""
Elena Marsh's long case, and a scripted Claude that reads only the ends of a long request closely.

It stands in for an effect that real models show to a different degree. It measures nothing. closely_read() is the
whole trick: every reply below is made from what that function returns, so what Claude "knows" depends on where the
code has put it.
"""

from __future__ import annotations

import itertools
import json
import re

from agent.loop import as_text
from claude_env import reply, text, tool_use

CLOSE = 1500  # characters at the start and at the end

MESSAGES = [
    "Hello, this is Elena Marsh. How does my account A-3310 look today?",
    "I don't know payment T-7301. I never booked a trip. Please dispute it.",
    "What was payment T-7312?",
    "T-7318 wasn't me either. Please dispute it.",
    "And which shop is T-7325?",
    "Please dispute T-7342 too. I left that gym in February.",
    "There is also T-7290 from January, which I don't know. Please dispute it.",
    "What is T-7351?",
    "Is T-7356 a parking garage?",
    "And T-7360?",
    "Did my salary arrive on A-3310 this month?",
]
LAST = "Thank you. Now list all my disputes: how much is it in total, and by when do you need my papers?"
NEXT_MORNING = "Good morning. Did I get the money for the gym back?"


def closely_read(whole: str) -> str:
    return whole if len(whole) <= 2 * CLOSE else f"{whole[:CLOSE]}\n[...]\n{whole[-CLOSE:]}"


# ---------------------------------------------------------------------------
# The support desk
# ---------------------------------------------------------------------------
DISPUTE = re.compile(r"^(D-\d+): (.+?), (\$[\d,.]+), payment T-\d+, papers due (\S+), (.+)$", re.MULTILINE)


def about_disputes(seen: str) -> str:
    """The answer to a question about all disputes, from the newest facts block that was read closely."""
    block = seen.rpartition("<case_facts>")[2].partition("</case_facts>")[0] if "</case_facts>" in seen else ""
    disputes = DISPUTE.findall(block)
    if not disputes:
        return "Your disputes are with our team, which usually needs a few weeks. You find the amounts on your statement."
    lines = [f"{shop}, {amount}: {'papers by ' + due if status == 'open' else status}." for _, shop, amount, due, status in disputes]
    if total := re.search(r"^open: \d+, (\S+) in total, first papers due (\S+) for (D-\d+)$", block, re.MULTILINE):
        lines.append(f"Still open: {total[1]} in total. The first papers are due on {total[2]}.")
    lines += [f"{payment} could not be disputed: {why}." for payment, why in re.findall(r"^NOT OPENED (\S+): (.+)$", block, re.MULTILINE)]
    return "\n".join(lines)


def about_the_gym(seen: str) -> str:
    gym = next((d for d in DISPUTE.findall(seen) if "Gym" in d[1]), None)
    left = re.findall(r"^open: (\d+), (\S+) in total", seen, re.MULTILINE)
    if not gym:
        return "Which payment do you mean?"
    return f"{gym[1]}, {gym[2]}: {gym[4]}." + (f" Still open: {left[-1][0]} disputes, {left[-1][1]} in total." if left else "")


def support(messages: list[dict]) -> object:
    """Looks up what the newest message names, opens a dispute when it is asked for, then answers."""
    start = max(i for i, m in enumerate(messages) if m["role"] == "user" and "tool_result" not in str(m["content"]))
    newest = messages[start]["content"]
    asked = newest if isinstance(newest, str) else newest[-1]["text"]
    if "disputes" in asked:
        return reply("end_turn", text(about_disputes(closely_read(as_text(messages)))))
    if "the gym" in asked and "T-" not in asked:
        return reply("end_turn", text(about_the_gym(closely_read(as_text(messages)))))

    done = [block.name for m in messages[start:] if m["role"] == "assistant" for block in m["content"] if block.type == "tool_use"]
    call_id = f"t{len(messages)}"
    if account := re.search(r"A-\d+", asked):
        if not done:
            return reply("tool_use", tool_use(call_id, "read_account", {"account_id": account[0]}))
        record = json.loads(messages[-1]["content"][0]["content"][0]["text"])
        return reply("end_turn", text(f"The balance is ${record['balance']:,.2f}. The last salary came on {record['last_salary_on']}."))

    payment = re.search(r"T-\d+", asked)[0]
    if not done:
        return reply("tool_use", tool_use(call_id, "read_payment", {"payment_id": payment}))
    result = messages[-1]["content"][0]
    said = result["content"][0]["text"]
    if "dispute it" in asked.lower() or "please dispute" in asked.lower():
        if "open_dispute" not in done:
            return reply("tool_use", tool_use(call_id, "open_dispute", {"payment_id": payment, "reason": "not made by the customer"}))
        return reply("end_turn", text(f"I could not open a dispute: {said}." if result["is_error"] else
                                      f"Your dispute for {payment} is open. Its number is {json.loads(said)['dispute_id']}."))
    record = json.loads(said)
    return reply("end_turn", text(f"{payment} is {record['merchant']} in {record['merchant_city']}, ${record['amount']:,.2f}."))


# ---------------------------------------------------------------------------
# The complaint: five investigators and a planner
# ---------------------------------------------------------------------------
FOUND = {
    "overdraft fee": {
        "cause": "The rent left the account a day before the salary was booked, because of a bank holiday.",
        "evidence": "Fee of $35.00 at 06:05 on 2026-04-01; the salary came one day late.",
        "action": "Pay the $35.00 fee back.", "source": "E-113", "severity": "medium"},
    "new card": {
        "cause": "The card centre still has the old address, so the new card went to Denver.",
        "evidence": "Card sent to 7 Mill Lane, Denver, on 2026-03-19; the new address was saved on 2026-03-02.",
        "action": "Block the card, correct the address at the card centre, send a new card.", "source": "E-209", "severity": "high"},
    "app access": {
        "cause": "Login codes still go to a phone that the customer has sold.",
        "evidence": "Login refused on 2026-03-23; the phone was reported as sold on 2026-03-11.",
        "action": "Remove the sold phone and register the new one.", "source": "E-310", "severity": "medium"},
    "rent paid twice": {
        "cause": "Two standing orders pay the same rent.",
        "evidence": "SO-15 was created on 2026-03-27, and SO-14 still runs.",
        "action": "Stop SO-15 before May 1 and get the second $1,450.00 back.", "source": "E-412", "severity": "critical"},
    "loan rate": {
        "cause": "The discount was taken away for March, but that salary came on 2026-04-02.",
        "evidence": "Rate of LN-88 raised from 6.9% to 7.9% on 2026-04-09.",
        "action": "Let the loans team check March again and put the rate back to 6.9%.", "source": "E-514", "severity": "high"},
}


def entries(log: str) -> list[list[str]]:
    return [line.split(" | ") for line in log.splitlines() if re.match(r"E-\d+ \| ", line)]


def report(message: str) -> str:
    """What an investigator writes when it is asked for a full report: a paragraph about every entry."""
    issue = re.match(r"Issue: (.+)", message)
    return "\n".join(f"Entry {entry} of {day} comes from the system \"{system}\". It says: {what} We looked at this entry with "
                     "care and compared it with the entries before and after it." for entry, day, system, what in entries(message)
                     ) + (f"\nIssue: {issue[1]}" if issue else "")


def investigator(message: str) -> dict:
    """One slip on purpose: the first answer about the app rests on an entry that doesn't exist."""
    issue = re.match(r"Issue: (.+)", message)[1]
    finding = dict(FOUND[issue])
    if issue == "app access" and "was not accepted" not in message:
        finding["source"] = "E-399"
    return {"findings": [finding]}


def planner(seen: str) -> str:
    """An exact action for each issue whose entry was read closely, and general advice for the others."""
    lines = []
    for issue in sorted(FOUND, key=lambda i: seen.find(FOUND[i]["source"]) if FOUND[i]["source"] in seen else len(seen)):
        known = FOUND[issue]["source"] in seen
        lines.append(f"{issue}: {FOUND[issue]['action']} ({FOUND[issue]['source']})" if known else f"{issue}: look into it further.")
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# The loan contract
# ---------------------------------------------------------------------------
COSTS = {
    4: ("set-up fee of $180.00", "The bank keeps 1% of the amount"),
    13: ("a skipped month costs interest", "The interest of a skipped month is added"),
    16: ("late fee of $30.00", "the bank charges $30.00 and sends a reminder"),
    18: ("rate goes up 1.0 point without a salary", "the rate goes back up by 1.0 point"),
    23: ("early repayment costs 1%", "charges 1% of the amount still owed"),
    26: ("paper letters cost $4.00 a month", "the bank charges $4.00 a month"),
}


def page_reader(seen: str) -> dict:
    page = seen.partition("PAGE ")[2]
    return {"clauses": [{"summary": summary, "quote": quote, "clause": clause} for clause, (summary, quote) in COSTS.items() if quote in page]}


def contract_answer(seen: str) -> str:
    """Names every clause. The page comes from the last page heading before it that was read closely."""
    named, page = [], None
    for clause, (summary, quote) in COSTS.items():
        if quote in seen:
            page = re.findall(r"PAGE (\d+) OF", seen[:seen.index(quote)])[-1]
        named.append(f"clause {clause} (page {page}): {summary}")
    return "\n".join(named)


def from_notes(seen: str) -> str:
    return "\n".join(f"clause {clause} (page {page}): {summary}" for page, clause, summary in
                     re.findall(r"^page (\d+), clause (\d+): (.+?) \(\"", seen, re.MULTILINE))


# ---------------------------------------------------------------------------
def close_reader(**request) -> object:
    """Plays every role. The system prompt says which one."""
    from context import findings, old_case, page_notes  # here, because they are the programs that use this file

    system, messages = request["system"], request["messages"]
    if "support desk" in system:
        return support(messages)
    whole = as_text(messages)
    seen = closely_read(whole)
    if system == old_case.REPORT:
        return reply("end_turn", text(report(whole)))
    if system == findings.INVESTIGATE:
        return reply("end_turn", text(json.dumps(investigator(whole))))
    if system == findings.PLAN:
        return reply("end_turn", text(planner(seen)))
    if system == old_case.KEEP_READING:
        return reply("end_turn", text(contract_answer(seen) if whole.endswith(page_notes.QUESTION) else "I have read this page."))
    if system == page_notes.READ_PAGE:
        return reply("end_turn", text(json.dumps(page_reader(seen))))
    return reply("end_turn", text(from_notes(seen)))


SCRIPT = itertools.repeat(close_reader)
