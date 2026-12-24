"""One message, four concerns, one reply.

A first call lists the concerns, then one agent handles them all.
  - Code checks the reply against the list and asks once for the rest.
  - Payments and tickets come from the record of tool calls.

Run:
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
    # Step 1: Test with multi-concern messages: first, a separate call decomposes the request into a list of concerns.
    #
    #   One message can hold several requests: pay back EX-204, pay EX-215 too, why hasn't EX-211 been paid, and what was the November 2026 total? An agent that just starts answering can easily lose one, and nobody could tell, because nothing says what the four were.
    #
    #   Good practice: Have Claude first list the separate requests in a message as structured output, so code holds a checklist to test the final reply against.
    #   Bad practice: Letting the agent start answering a message with four requests at once: one is easily lost, and nothing records that there were four.
    #
    #   So a first call only lists the concerns, each with its claim id or null, as structured output (JSON in a fixed shape), and code keeps the list to check the reply against: split(client, message) makes the call.
    # client.messages.create(..., output_config=...) asks for JSON in the shape of CONCERNS_SCHEMA; the system prompt says to list, not to answer.
    response = client.messages.create(
        model=MODEL, max_tokens=16000, messages=[{"role": "user", "content": message}],
        system="List every separate thing the employee asks for, in order. Do not answer them.",
        output_config={"format": {"type": "json_schema", "schema": CONCERNS_SCHEMA}})
    # Only a finished reply (end_turn) is read; json.loads(...) turns its text into the list of concerns.
    concerns = []
    if response.stop_reason == "end_turn":
        concerns = json.loads("".join(b.text for b in response.content if b.type == "text"))["concerns"]
    # With no list, the whole message becomes one concern, so nothing is dropped.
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

    # Step 2: Give one agent the whole list, investigating each in parallel using shared context.
    #
    #   An agent that sees all four concerns at once can look up EX-204, EX-215 and EX-211 and search November in a single reply, and what it learns about one claim is there for the others. A blocked payment for EX-215 is one error result; it doesn't stop the rest.
    #
    #   Good practice: Give one agent all the related requests as a numbered checklist, so it can call independent tools in parallel and reuse what it learns.
    #   Bad practice: Handling each request in a separate chat: each one looks up the same facts again, and the user gets four replies that may not agree.
    #
    #   So the order sends the message with a numbered checklist and asks for one reply to all of it, and the loop runs with the guarded tools: run_agent(client, messages, call_tool, log) runs it.
    # checklist numbers the concerns of Step 1, so Claude works through the same list the code will check.
    checklist = "\n".join(f"{i}. {c['request']}" for i, c in enumerate(concerns, 1))
    # The order is the employee's message, then the checklist and the request for one reply that covers all of it.
    order = f"{message}\n\nHandle each of these, then send one reply that covers all of them:\n{checklist}"
    # agent_tools() puts the payment hook and RetryCap(call_tool) in front of the tools, as for every run of the agent.
    messages, tools = [{"role": "user", "content": order}], agent_tools()
    # run_agent(client, messages, tools) is the loop of agent/loop.py; messages keeps the history for Step 4.
    run = run_agent(client, messages, tools)
    log(f"[2] {len(run.calls)} tool calls, ended with {run.stop_reason}")

    # Step 3: Verify that the agent handles each concern from the record of tool calls, not from the reply's wording.
    #
    #   Claude's reply could say "EX-204 is paid" whether or not a payment was made. The record of tool calls says what really happened: which claims were looked up, which payment went through, and which call failed and why.
    #
    #   Good practice: Verify what an agent did from its tool calls and their results, not from its reply, because Claude can say a payment was made when the call failed.
    #   Bad practice: Trusting the reply's wording, such as "paid": if the payment call failed or never ran, you report work that didn't happen.
    #
    #   So the program shows every call with its result, and every manager ticket, from the record; that is what you would log or show a manager. The loop over run.calls in handle(client, message, log) does it.
    # run.calls holds each call's name, input, output and whether it failed, as run_agent() recorded them.
    for c in run.calls:
        out = c["output"]
        # A failed call shows its errorCategory; a good one its payment_id or ticket_id, or "ok" for a look-up.
        result = (out["errorCategory"] + " error" if c["failed"]
                  else out.get("payment_id") or out.get("ticket_id") or "ok")
        log(f"[3] {c['name']} {' '.join(str(v) for v in c['input'].values())} -> {result}")
    # expenses.TICKETS is read directly, because the hook opens a ticket without a tool call of its own.
    for t in expenses.TICKETS:
        log(f"[3] ticket {t['ticket_id']} for {t['expense_id'] or 'no claim'}: {t['reason']} {t['recommended_action']}")

    # Step 4: Check the draft against the list before synthesizing a unified resolution, and ask once for what's missing.
    #
    #   end_turn means Claude has finished, not that it covered everything. The scripted draft of this run simply leaves out EX-211, the taxi with no receipt, so one of the four concerns would go unanswered.
    #
    #   Good practice: Check the draft against the checklist in code and, if something is missing, ask once in the same conversation: end_turn means finished, not complete.
    #   Bad practice: Sending the reply as soon as stop_reason is end_turn: this run's scripted draft leaves out one claim, and the employee never hears about it.
    #
    #   So code looks for each concern's claim id in the draft and, if one is missing, asks once in the same conversation, so Claude needn't look the facts up again: missing(concerns, answer) finds the gaps.
    # missing(concerns, run.answer) lists the concerns whose claim id the draft never mentions.
    gaps = missing(concerns, run.answer)
    log(f"[4] claim ids missing from the draft: {', '.join(c['expense_id'] for c in gaps) or 'none'}")
    # A concern with no id, such as the November total, can't be checked this way, and the log says so.
    unchecked = [c["request"] for c in concerns if not c["expense_id"]]
    log(f"[4] no id, so not checked: {'; '.join(unchecked) or 'none'}")
    # Only when the draft has gaps does code ask again, once, naming each missing claim with its request.
    if gaps and run.answer:
        todo = "; ".join(f"{c['expense_id']}: {c['request']}" for c in gaps)
        # The new user message goes onto the same messages, so Claude still has every tool result.
        messages.append({"role": "user", "content": f"Your reply leaves out {todo}. "
                                                    "Send one complete reply to everything I asked."})
        # run_agent(client, messages, tools) runs again; its calls join the record, and its reply, if it has text, replaces the draft.
        again = run_agent(client, messages, tools)
        run.calls += again.calls
        run.answer = again.answer or run.answer

    # Step 5: Send a unified response: one reply to everything, with code adding what it leaves out.
    #
    #   The employee should get one reply to all four things, not four. A payment or a ticket happened even if Claude's text forgets it, or the run was cut off before any text, so the reply must still say so.
    #
    #   Good practice: Build the reply from Claude's text, then add from the tool record any payment or ticket it left out, so the user always hears what really happened.
    #   Bad practice: Sending Claude's text as it is: after max_tokens or a forgetful draft, a payment made or a ticket opened goes unmentioned.
    #
    #   So code adds each payment and ticket the reply doesn't mention, then names any claim still not answered; it checks only ids, so a missing total gets past it: happened(calls) gives the facts.
    # With no text at all, for example after max_tokens, the reply still starts with a plain sentence.
    answer = run.answer or "I couldn't finish this request."
    # happened(run.calls) gives each payment and ticket with its id; those whose id the reply lacks are added.
    answer = " ".join([answer, *(words for i, words in happened(run.calls) if i not in answer)])
    # missing(concerns, answer) runs again on the final reply; a claim still left out is named as not answered yet.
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
