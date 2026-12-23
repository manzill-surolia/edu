"""
E1.5 · One message, four concerns, one reply
Exercise 1 · Build a Multi-Tool Agent with Escalation Logic

WHAT THE EXAM TESTS
  - Split a message into its separate concerns first, then handle each one, then answer them together.
  - Check the work in the record of tool calls, and check the reply for gaps before it is sent.

EXAM TRAP
  Assuming that a confident reply covers everything. When a message holds several requests, one is easily
  dropped, and end_turn only says that Claude has finished, not that every concern was answered.

RUN
  python step5_multi_concern.py          scripted replies, no key needed
  python step5_multi_concern.py --live   real Claude, with the key in your .env file
"""

from __future__ import annotations

import json
import textwrap

import expenses
from claude_env import MODEL, get_client, reply, text, tool_use
from step1_tools import check
from step2_loop import SYSTEM, run_agent
from step3_errors import RULES, structured
from step4_hook import guard, limit_hook

CONCERNS_SCHEMA = {
    "type": "object", "required": ["concerns"], "additionalProperties": False,
    "properties": {"concerns": {"type": "array", "items": {
        "type": "object", "required": ["request", "expense_id"], "additionalProperties": False,
        "properties": {
            "request": {"type": "string", "description": "One thing the employee wants, in a few words"},
            "expense_id": {"type": ["string", "null"], "description": "The claim it is about (EX-123), or null if none is named"},
        }}}},
}


def split(client, message: str) -> list[dict]:
    # Step 1: A separate call that only lists the concerns. Structured outputs guarantee the shape, and the code
    # now has a list to check the reply against. If the call fails, the whole message is one concern.
    response = client.messages.create(
        model=MODEL, max_tokens=16000, messages=[{"role": "user", "content": message}],
        system="List every separate thing the employee asks for, in order. Do not answer them.",
        output_config={"format": {"type": "json_schema", "schema": CONCERNS_SCHEMA}})
    concerns = []
    if response.stop_reason == "end_turn":
        concerns = json.loads("".join(b.text for b in response.content if b.type == "text"))["concerns"]
    return concerns or [{"request": message, "expense_id": None}]


def missing(concerns: list[dict], answer: str) -> list[dict]:
    """Concerns whose claim id the reply never mentions. One without an id can't be checked this way."""
    return [c for c in concerns if c["expense_id"] and c["expense_id"] not in answer]


def handle(client, message: str) -> tuple[list[dict], list[dict], str]:
    """Returns the concerns, the record of tool calls, and the one reply to send."""
    concerns = split(client, message)
    for i, c in enumerate(concerns, 1):
        print(f"[1] {i}. {c['request']} ({c['expense_id'] or 'no id'})")

    # Step 2: One agent works through the whole list, with step 3's errors and step 4's hook. It sees all the
    # concerns at once, so it can look things up together. One blocked payment doesn't stop the rest.
    checklist = "\n".join(f"{i}. {c['request']}" for i, c in enumerate(concerns, 1))
    messages = [{"role": "user", "content": f"{message}\n\nHandle each of these, then send one reply that covers all of them:\n{checklist}"}]
    execute = guard(structured(), limit_hook)
    run = run_agent(client, messages, execute, SYSTEM + RULES)
    print(f"[2] {len(run.calls)} tool calls, ended with {run.stop_reason}")

    # Step 3: Take what happened from the tool calls, not from Claude's wording. This is the record you would
    # log, or show to the manager.
    for c in run.calls:
        out = c["output"]
        result = out["errorCategory"] + " error" if c["failed"] else out.get("payment_id") or out.get("ticket_id") or "ok"
        print(f"[3] {c['name']} {' '.join(str(v) for v in c['input'].values())} -> {result}")
    for t in expenses.TICKETS:
        print(f"[3] ticket {t['ticket_id']} for {t['expense_id']}: {t['reason']}")

    # Step 4: Compare the draft with the list. If a claim is not mentioned, name it and ask once for a complete
    # reply. The history is kept, so Claude already has the facts and needn't look them up again.
    gaps = missing(concerns, run.answer)
    print(f"[4] claim ids missing from the draft: {', '.join(c['expense_id'] for c in gaps) or 'none'}")
    print(f"[4] no id, so not checked: {'; '.join(c['request'] for c in concerns if not c['expense_id']) or 'none'}")
    if gaps and run.answer:
        todo = "; ".join(f"{c['expense_id']}: {c['request']}" for c in gaps)
        messages.append({"role": "user", "content": f"Your reply leaves out {todo}. Send one complete reply to everything I asked."})
        again = run_agent(client, messages, execute, SYSTEM + RULES)
        run.calls += again.calls
        run.answer = again.answer or run.answer

    # Step 5: Send one reply. A claim id that is still missing is added by the code. This check is narrow: it only looks
    # for ids, so a concern without one (the November total) or a claim named but not answered gets past it.
    answer = run.answer or "I couldn't finish this request."
    if still_open := missing(concerns, answer):
        answer += " Not answered yet: " + ", ".join(c["expense_id"] for c in still_open) + "."
    print(textwrap.fill(f"[5] {answer}", width=52, subsequent_indent="    "))
    return concerns, run.calls, answer


REQUEST = ("Hi, a few things. Please pay back EX-204. I also need EX-215 paid, that's the conference pass. "
           "Why hasn't EX-211 been paid? And how much did I claim in total in November 2026?")
SCRIPT = [
    reply("end_turn", text(json.dumps({"concerns": [
        {"request": "Pay back EX-204", "expense_id": "EX-204"},
        {"request": "Pay back the conference pass", "expense_id": "EX-215"},
        {"request": "Explain why EX-211 is unpaid", "expense_id": "EX-211"},
        {"request": "Total claimed in November 2026", "expense_id": None}]}))),
    reply("tool_use", tool_use("t1", "get_expense", {"expense_id": "EX-204"}), tool_use("t2", "get_expense", {"expense_id": "EX-215"}),
          tool_use("t3", "get_expense", {"expense_id": "EX-211"}),
          tool_use("t4", "search_expenses", {"employee_id": "EMP-12", "month": "2026-11"})),
    reply("tool_use", tool_use("t5", "approve_reimbursement", {"expense_id": "EX-204", "amount": 84.5}),
          tool_use("t6", "approve_reimbursement", {"expense_id": "EX-215", "amount": 1240.0})),
    # The first draft forgets EX-211 on purpose, so the check in step 4 has something to catch.
    reply("end_turn", text("EX-204 is paid ($84.50). EX-215 is with your manager, ticket M-001. You claimed $1,388.50 in November.")),
    reply("end_turn", text("EX-204 is paid: $84.50. EX-215 ($1,240.00) needs a manager because it is over $500, so I opened "
                           "ticket M-001. EX-211 is unpaid because it has no receipt: add one and I can pay it. "
                           "In November 2026 you claimed $1,388.50 in total.")),
]


def main() -> None:
    concerns, calls, answer = handle(get_client(SCRIPT), REQUEST)
    ids = {"EX-204", "EX-211", "EX-215"}
    total = sum(c["amount"] for c in expenses.CLAIMS.values() if c["employee_id"] == expenses.ME and c["month"] == "2026-11")
    looked_up = {c["input"].get("expense_id") for c in calls} | {"total" for c in calls if c["name"] == "search_expenses"}

    print()
    check("decomposed: all four concerns are on the list", len(concerns) >= 4 and ids <= {c["expense_id"] for c in concerns})
    check("each concern was worked on with a tool", ids | {"total"} <= looked_up)
    check("EX-204 paid once, nothing else paid", [p["expense_id"] for p in expenses.PAYMENTS] == ["EX-204"])
    check("EX-215 went to a manager", "EX-215" in [t["expense_id"] for t in expenses.TICKETS])
    check("one reply covers every claim and the total", all(i in answer for i in ids) and f"{total:.2f}" in answer.replace(",", ""))
    check("the gap check notices a forgotten claim", [c["expense_id"] for c in missing(concerns, "EX-204 EX-215")] == ["EX-211"])


if __name__ == "__main__":
    main()
