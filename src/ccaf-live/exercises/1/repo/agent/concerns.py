"""
E1.5 · One message, four concerns, one reply
Domain 1 · Agentic Architecture & Orchestration (27%)

WHAT THE EXAM TESTS
  - Split a message into distinct items, investigate them in parallel
    with shared context, then write one unified reply.
  - Shared context means one conversation: a fact looked up for one
    concern is there for the others.
  - Check the work in the record of tool calls, and check the reply for
    gaps before it is sent.

KEY IDEAS
  - Code keeps the list of concerns, so it can compare the reply with
    it: a claim the reply leaves out is found before the employee
    finds it. A concern without a claim id needs another check.
  - Distractor: "end_turn means that everything was answered". Wrong: it
    says that Claude has finished writing, not that nothing was left
    out.
  - Distractor: "escalate the whole message, because one claim is over
    the limit". Wrong: only that claim needs a manager. The agent can
    settle the other three.
  - Distractor: "run a separate agent per concern and send its reply
    when it is done". Wrong here: the employee gets four messages, and
    nobody checks that they fit.

RUN
  python -m agent.concerns          scripted replies, no key needed
  python -m agent.concerns --live   real Claude (key in .env)
  python -m agent.concerns --live "What did I claim in November 2026?"
"""

from __future__ import annotations

import json
import sys

from agent.loop import quiet, run_agent
from agent.wiring import agent_tools
from backend import expenses
from claude_env import MODEL

CONCERNS_SCHEMA = {
    "type": "object", "required": ["concerns"], "additionalProperties": False,
    "properties": {"concerns": {"type": "array", "items": {
        "type": "object", "required": ["request", "expense_id"], "additionalProperties": False,
        "properties": {
            "request": {"type": "string", "description": "One thing the employee wants, in a few words"},
            "expense_id": {"type": ["string", "null"],
                           "description": "The claim it is about (EX-123), or null if none is named"},
        }}}},
}


def split(client, message: str) -> list[dict]:
    # Step 1: A separate call that only lists the concerns. Structured outputs guarantee the shape, and the
    # code now has a list to check the reply against. If the call fails, the whole message is one concern.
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


def happened(calls: list[dict]) -> list[tuple[str, str]]:
    """The payments and tickets of a run, from the record: (the id a reply should mention, what to say)."""
    outputs = [c["output"] for c in calls]
    facts = [(o["expense_id"], f"{o['expense_id']} is paid.") for o in outputs if "payment_id" in o]
    claims = [c["input"]["expense_id"] for c in calls if "expense_id" in c["input"]]
    for t in expenses.TICKETS:  # not taken from the results: the hook opens a ticket without a tool call
        if t["expense_id"] in claims:
            about = t["expense_id"] or "Your request"  # a request for a person may name no claim
            facts.append((t["expense_id"] or t["ticket_id"], f"{about} is with your manager, ticket {t['ticket_id']}."))
    return facts


def handle(client, message: str, log=quiet) -> tuple[list[dict], list[dict], str]:
    """The complete agent on one message. Returns the concerns, the record of tool calls, and the one reply."""
    concerns = split(client, message)
    for i, c in enumerate(concerns, 1):
        log(f"[1] {i}. {c['request']} ({c['expense_id'] or 'no id'})")

    # Step 2: One agent works through the whole list, with the capped retries and the payment hook. It sees
    # all the concerns at once, so it can ask for all the look-ups in one reply (in parallel). One blocked
    # payment doesn't stop the rest.
    checklist = "\n".join(f"{i}. {c['request']}" for i, c in enumerate(concerns, 1))
    order = f"{message}\n\nHandle each of these, then send one reply that covers all of them:\n{checklist}"
    messages, tools = [{"role": "user", "content": order}], agent_tools()
    run = run_agent(client, messages, tools)
    log(f"[2] {len(run.calls)} tool calls, ended with {run.stop_reason}")

    # Step 3: Take what happened from the tool calls, not from Claude's wording. This is the record you would
    # log, or show to the manager.
    for c in run.calls:
        out = c["output"]
        result = (out["errorCategory"] + " error" if c["failed"]
                  else out.get("payment_id") or out.get("ticket_id") or "ok")
        log(f"[3] {c['name']} {' '.join(str(v) for v in c['input'].values())} -> {result}")
    for t in expenses.TICKETS:
        log(f"[3] ticket {t['ticket_id']} for {t['expense_id'] or 'no claim'}: {t['reason']} {t['recommended_action']}")

    # Step 4: Compare the draft with the list. If a claim is not mentioned, name it and ask once for a complete
    # reply. The history is kept, so Claude already has the facts and needn't look them up again.
    gaps = missing(concerns, run.answer)
    log(f"[4] claim ids missing from the draft: {', '.join(c['expense_id'] for c in gaps) or 'none'}")
    unchecked = [c["request"] for c in concerns if not c["expense_id"]]
    log(f"[4] no id, so not checked: {'; '.join(unchecked) or 'none'}")
    if gaps and run.answer:
        todo = "; ".join(f"{c['expense_id']}: {c['request']}" for c in gaps)
        messages.append({"role": "user", "content": f"Your reply leaves out {todo}. "
                                                    "Send one complete reply to everything I asked."})
        again = run_agent(client, messages, tools)
        run.calls += again.calls
        run.answer = again.answer or run.answer

    # Step 5: Send one reply. What it leaves out is added by the code, payments and tickets first: they also
    # happened when the run was cut off. This check is narrow: it only looks for ids, so a concern without one
    # (the November total) or a claim named but not answered gets past it.
    answer = run.answer or "I couldn't finish this request."
    answer = " ".join([answer, *(words for i, words in happened(run.calls) if i not in answer)])
    if still_open := missing(concerns, answer):
        answer += " Not answered yet: " + ", ".join(c["expense_id"] for c in still_open) + "."
    return concerns, run.calls, answer


def main() -> None:
    import textwrap

    from claude_env import LIVE, get_client
    from demo import many_concerns
    from demo.checks import check
    from explain import explained

    say = explained({
        1: "A message can hold several requests. A first call only lists them, so code can check the reply against the list.",
        2: "One agent works through the whole list. It sees everything at once, so it can look things up in parallel.",
        3: "The record comes from the tool calls, not from Claude's words, so it shows what really happened.",
        4: "Finished doesn't mean complete. Code looks for each claim id in the draft and asks again if one is missing.",
        5: "The employee gets one reply to everything. If it still leaves out a payment, a ticket or a claim, code adds it.",
    })
    if own := " ".join(a for a in sys.argv[1:] if a != "--live"):  # your own message instead of the sample
        if not LIVE:
            sys.exit("Your own message needs --live: the scripted replies only fit the sample.")
        print(handle(get_client([]), own, log=say)[2])
        return

    concerns, calls, answer = handle(get_client(many_concerns.SCRIPT), many_concerns.REQUEST, log=say)
    say(textwrap.fill(f"[5] {answer}", width=52, subsequent_indent="    "))

    ids = {"EX-204", "EX-211", "EX-215"}
    total = sum(c["amount"] for c in expenses.CLAIMS.values()
                if c["employee_id"] == expenses.ME and c["month"] == "2026-11")
    looked_up = {c["input"].get("expense_id") for c in calls}
    looked_up |= {"total" for c in calls if c["name"] == "search_expenses"}

    print()
    check("decomposed: all four concerns are on the list",
          len(concerns) >= 4 and ids <= {c["expense_id"] for c in concerns})
    check("each concern was worked on with a tool", ids | {"total"} <= looked_up)
    check("EX-204 paid once, nothing else paid", [p["expense_id"] for p in expenses.PAYMENTS] == ["EX-204"])
    check("EX-215 went to a manager", "EX-215" in [t["expense_id"] for t in expenses.TICKETS])
    check("one reply covers every claim and the total",
          all(i in answer for i in ids) and f"{total:.2f}" in answer.replace(",", ""))
    check("the gap check notices a forgotten claim",
          [c["expense_id"] for c in missing(concerns, "EX-204 EX-215")] == ["EX-211"])


if __name__ == "__main__":
    main()
