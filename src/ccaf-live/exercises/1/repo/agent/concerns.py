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


#   Good practice: Have the model first list the separate requests in a message as structured output, so code holds a checklist to test the final reply against.

#   Bad practice: Letting the agent start answering a message with four requests at once: one is easily lost, and nothing records that there were four.

# We define split(): it asks the model to list the separate requests in one message, and returns them as a list of dicts (-> list[dict]).
def split(client, message: str) -> list[dict]:
    # Step 1:

    # We send the message to the model with client.messages.create(): the system prompt asks only for the list, and output_config makes the reply JSON that follows CONCERNS_SCHEMA.
    response = client.messages.create(
        model=MODEL, max_tokens=16000, messages=[{"role": "user", "content": message}],
        system="List every separate thing the employee asks for, in order. Do not answer them.",
        output_config={"format": {"type": "json_schema", "schema": CONCERNS_SCHEMA}})

    # We start with an empty list of concerns.
    concerns = []

    # Only a finished reply (end_turn) is read: we join its text blocks, json.loads() turns the text into a dict, and we take its "concerns" list.
    if response.stop_reason == "end_turn":
        concerns = json.loads("".join(b.text for b in response.content if b.type == "text"))["concerns"]

    # We return the list; if it is empty, `or` gives instead the whole message as one concern with no claim id, so nothing is dropped.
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


# We define handle(): it runs the complete agent on one message and returns the concerns, the record of tool calls and the one reply (-> a tuple of three).
def handle(client, message: str, log=quiet) -> tuple[list[dict], list[dict], str]:
    # We call split() to get the list of separate requests in the message.
    concerns = split(client, message)

    # We number the concerns from 1 with enumerate(concerns, 1) and log each request with its claim id, or "no id".
    for i, c in enumerate(concerns, 1):
        log(f"[1] {i}. {c['request']} ({c['expense_id'] or 'no id'})")

    #   Good practice: Give one agent all the related requests as a numbered checklist, so it can call independent tools in parallel and reuse what it learns.

    #   Bad practice: Handling each request in a separate chat: each one looks up the same facts again, and the user gets four replies that may not agree.

    # Step 2:

    # We write the checklist: one numbered line per concern (enumerate counts from 1), and "\n".join puts the lines one under another.
    checklist = "\n".join(f"{i}. {c['request']}" for i, c in enumerate(concerns, 1))

    # The order is an f-string: the employee's message, then the request to handle each item and send one reply that covers all of them, then the checklist.
    order = f"{message}\n\nHandle each of these, then send one reply that covers all of them:\n{checklist}"

    # The conversation starts with the order as the user's message; agent_tools() puts the payment hook and RetryCap(call_tool) in front of the tools, as for every run.
    messages, tools = [{"role": "user", "content": order}], agent_tools()

    # run_agent(client, messages, tools) is the loop of agent/loop.py; messages keeps the history for Step 4.
    run = run_agent(client, messages, tools)

    # We log how many tool calls the run made (len(run.calls)) and the stop_reason it ended with.
    log(f"[2] {len(run.calls)} tool calls, ended with {run.stop_reason}")

    #   Good practice: Verify what an agent did from its tool calls and their results, not from its reply, because the model can say a payment was made when the call failed.

    #   Bad practice: Trusting the reply's wording, such as "paid": if the payment call failed or never ran, you report work that didn't happen.

    # Step 3:

    # We go through the record of tool calls in run.calls, one by one.
    for c in run.calls:
        # We take the call's output: the JSON object that read_result() found in its result.
        out = c["output"]

        # A failed call shows its errorCategory; a good one its payment_id or ticket_id, or "ok" for a look-up (`or` takes the first that is there).
        result = (out["errorCategory"] + " error" if c["failed"]
                  else out.get("payment_id") or out.get("ticket_id") or "ok")

        # We log the tool's name, its input values joined by spaces, and the result after "->".
        log(f"[3] {c['name']} {' '.join(str(v) for v in c['input'].values())} -> {result}")

    # We read expenses.TICKETS directly, because the hook opens a ticket without a tool call of its own, and log each ticket with its claim, reason and recommended action.
    for t in expenses.TICKETS:
        log(f"[3] ticket {t['ticket_id']} for {t['expense_id'] or 'no claim'}: {t['reason']} {t['recommended_action']}")

    #   Good practice: Check the draft against the checklist in code and, if something is missing, ask once in the same conversation: end_turn means finished, not complete.

    #   Bad practice: Sending the reply as soon as stop_reason is end_turn: this run's scripted draft leaves out one claim, and the employee never hears about it.

    # Step 4:

    # missing(concerns, run.answer) finds the concerns whose claim id the draft reply never mentions.
    gaps = missing(concerns, run.answer)

    # We log the missing claim ids, joined by commas, or "none".
    log(f"[4] claim ids missing from the draft: {', '.join(c['expense_id'] for c in gaps) or 'none'}")

    # A concern with no id, such as the November total, can't be checked this way, so we keep its request (the brackets are a short for loop).
    unchecked = [c["request"] for c in concerns if not c["expense_id"]]

    # We log those requests, so the run says what it could not check, or "none".
    log(f"[4] no id, so not checked: {'; '.join(unchecked) or 'none'}")

    # Only when the draft has gaps (and has text at all) does code ask again, once.
    if gaps and run.answer:
        # We name each missing claim with its request, joined by "; ".
        todo = "; ".join(f"{c['expense_id']}: {c['request']}" for c in gaps)

        # We append the new user message to the same messages, so the model still has every tool result.
        messages.append({"role": "user", "content": f"Your reply leaves out {todo}. "
                                                    "Send one complete reply to everything I asked."})

        # run_agent(client, messages, tools) runs again, with the longer conversation.
        again = run_agent(client, messages, tools)

        # Its tool calls join the record (`+=` adds them to the end of run.calls).
        run.calls += again.calls

        # Its reply, if it has text, replaces the draft; else we keep the draft.
        run.answer = again.answer or run.answer

    #   Good practice: Build the reply from the model's text, then add from the tool record any payment or ticket it left out, so the user always hears what really happened.

    #   Bad practice: Sending the model's text as it is: after max_tokens or a forgetful draft, a payment made or a ticket opened goes unmentioned.

    # Step 5:

    # We start from the model's reply, or, if there is none, a sentence that says the request wasn't finished.
    answer = run.answer or "I couldn't finish this request."

    # happened(run.calls) gives each payment and ticket with its id; we add those whose id the reply lacks (`*` lays them out item by item), joined by spaces.
    answer = " ".join([answer, *(words for i, words in happened(run.calls) if i not in answer)])

    # missing(concerns, answer) runs again on the final reply (`:=` keeps its result in still_open); a claim still left out is named as not answered yet.
    if still_open := missing(concerns, answer):
        answer += " Not answered yet: " + ", ".join(c["expense_id"] for c in still_open) + "."

    # We return the concerns, the record of tool calls and the final answer.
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
