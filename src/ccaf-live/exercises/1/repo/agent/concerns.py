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

# One request of the employee's message: {"request": "Pay back EX-204", "expense_id": "EX-204"}.
Concern = dict

# The requests that split() finds in one message, in order.
Concerns = list[Concern]

# One tool call of a run: its name, input, output and whether it failed.
ToolCall = dict

# The record of a run's tool calls, in order (run.calls).
ToolCalls = list[ToolCall]

# What handle() returns: the concerns, the record of tool calls and the reply.
Handled = tuple[Concerns, ToolCalls, str]


#   Good practice: Have the model first list the separate requests in a message as structured output, so code holds a checklist to test the final reply against.

#   Bad practice: Letting the agent start answering a message with four requests at once: one is easily lost, and nothing records that there were four.

# split(): asks the model to list the separate requests in one message.
#   def split(...)  makes a function with this name; handle() calls it
#   client          the connection to the model, or scripted replies
#   message: str    input: the employee's message, "Hi, a few things.
#                   Please pay back EX-204. ..."
#   -> Concerns     returns the requests, in order: [{"request": "Pay
#                   back EX-204", "expense_id": "EX-204"}, ...]
def split(client, message: str) -> Concerns:
    # Step 1:

    # We send the message to the model with client.messages.create(): the system prompt asks only for the list, and output_config makes the reply JSON that follows CONCERNS_SCHEMA.
    #   messages=[{...}]     one user message: the employee's message
    #   system="..."         asks for the list, not for the answers
    #   output_config={...}  the reply must be JSON that fits the schema
    response = client.messages.create(
        model=MODEL, max_tokens=16000, messages=[{"role": "user", "content": message}],
        system="List every separate thing the employee asks for, in order. Do not answer them.",
        output_config={"format": {"type": "json_schema", "schema": CONCERNS_SCHEMA}})

    # We start with an empty list of concerns.
    concerns = []

    # Only a finished reply (stop_reason "end_turn") is read; any other reply leaves concerns empty.
    if response.stop_reason == "end_turn":
        # We start an empty list for the text of the reply's text blocks.
        text_parts = []

        # We go through the blocks of the reply (response.content) one at a time, in their order.
        for block in response.content:
            # If the block is text (its type is "text"), we add its text to text_parts.
            if block.type == "text":
                text_parts.append(block.text)

        # We join the texts into one: the JSON the model wrote.
        reply_text = "".join(text_parts)

        # json.loads() turns the JSON text into a dict: {"concerns": [...]}.
        reply = json.loads(reply_text)

        # We take its "concerns" list.
        concerns = reply["concerns"]

    # If the list has concerns, we return it.
    if concerns:
        return concerns

    # If not, we return the whole message as one concern with no claim id, so nothing is dropped.
    return [{"request": message, "expense_id": None}]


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


# handle(): runs the complete agent on one message and builds the one reply.
#   def handle(...)  makes a function with this name; main() calls it
#   client           the connection to the model, or scripted replies
#   message: str     input: the employee's message, "Hi, a few things.
#                    Please pay back EX-204. ..."
#   log=quiet        where the log goes; quiet writes it nowhere
#   -> Handled       returns three: the concerns, the record of tool
#                    calls and the final reply, as a tuple
def handle(client, message: str, log=quiet) -> Handled:
    # We call split() to get the list of separate requests in the message.
    concerns = split(client, message)

    # We number the concerns from 1 with enumerate(concerns, 1) and log each request with its claim id, or "no id".
    #   enumerate(concerns, 1)  each concern with its number: 1, 2, 3, ...
    #   for i, c in ...         fills two names: the number and the concern
    for i, c in enumerate(concerns, 1):
        # We log one line: "[1] 1. Pay back EX-204 (EX-204)".
        #   c['expense_id'] or 'no id'  the claim id, or "no id" when None
        log(f"[1] {i}. {c['request']} ({c['expense_id'] or 'no id'})")

    #   Good practice: Give one agent all the related requests as a numbered checklist, so it can call independent tools in parallel and reuse what it learns.

    #   Bad practice: Handling each request in a separate chat: each one looks up the same facts again, and the user gets four replies that may not agree.

    # Step 2:

    # We write the checklist: one numbered line per concern (enumerate counts from 1), and "\n".join puts the lines one under another.
    #   f"{i}. {c['request']}"      one line: "1. Pay back EX-204"
    #   for i, c in enumerate(...)  each concern with its number from 1
    #   "\n".join(...)              one text, a line for each concern
    checklist = "\n".join(f"{i}. {c['request']}" for i, c in enumerate(concerns, 1))

    # The order is an f-string: the employee's message, then the request to handle each item and send one reply that covers all of them, then the checklist.
    order = f"{message}\n\nHandle each of these, then send one reply that covers all of them:\n{checklist}"

    # The conversation starts with the order as the user's message.
    messages = [{"role": "user", "content": order}]

    # agent_tools() puts the payment hook and RetryCap(call_tool) in front of the tools, as for every run.
    tools = agent_tools()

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

        # If the call failed, we take its errorCategory as the result: "business error".
        if c["failed"]:
            result = out["errorCategory"] + " error"
        else:
            # If not, we take its payment_id or ticket_id, or "ok" for a look-up (`or` takes the first that is there).
            #   out.get("payment_id")  the payment's id, "P-001", or None
            #   or ...                 the next one when that is None
            result = out.get("payment_id") or out.get("ticket_id") or "ok"

        # We put the call's input values into one text, joined by spaces, for the log.
        #   c['input'].values()  the input's values, without names
        #   str(v) for v in ...  turns each value into text: "84.5"
        #   " ".join(...)        one text of them: "EX-204 84.5"
        given = " ".join(str(v) for v in c["input"].values())

        # We log the tool's name, its input values and the result after "->": "[3] get_expense EX-204 -> ok".
        log(f"[3] {c['name']} {given} -> {result}")

    # We read expenses.TICKETS directly, because the hook opens a ticket without a tool call of its own, and log each ticket with its claim, reason and recommended action.
    for t in expenses.TICKETS:
        # We log one line per ticket: "[3] ticket M-001 for EX-215: ...".
        #   t['expense_id'] or 'no claim'  the claim, or "no claim" if None
        log(f"[3] ticket {t['ticket_id']} for {t['expense_id'] or 'no claim'}: {t['reason']} {t['recommended_action']}")

    #   Good practice: Check the draft against the checklist in code and, if something is missing, ask once in the same conversation: end_turn means finished, not complete.

    #   Bad practice: Sending the reply as soon as stop_reason is end_turn: this run's scripted draft leaves out one claim, and the employee never hears about it.

    # Step 4:

    # missing(concerns, run.answer) finds the concerns whose claim id the draft reply never mentions.
    gaps = missing(concerns, run.answer)

    # We log the missing claim ids, joined by commas, or "none".
    #   c['expense_id'] for c in gaps  the claim id of each gap: "EX-211"
    #   ', '.join(...)                 one text of them: "EX-211"
    #   ... or 'none'                  "none" when the text is empty
    log(f"[4] claim ids missing from the draft: {', '.join(c['expense_id'] for c in gaps) or 'none'}")

    # We start an empty list for the requests that have no claim id.
    unchecked = []

    # We go through the concerns, one by one.
    for c in concerns:
        # A concern with no id, such as the November total, can't be checked this way, so we keep its request.
        if not c["expense_id"]:
            unchecked.append(c["request"])

    # We log those requests, so the run says what it could not check, or "none".
    #   '; '.join(unchecked)  one text: "Total claimed in November 2026"
    #   ... or 'none'         "none" when the list was empty
    log(f"[4] no id, so not checked: {'; '.join(unchecked) or 'none'}")

    # Only when the draft has gaps (and has text at all) does code ask again, once.
    if gaps and run.answer:
        # We name each missing claim with its request, joined by "; ".
        #   f"{c['expense_id']}: ..."  one text: "EX-211: Explain why ..."
        #   for c in gaps              for each concern the draft left out
        #   "; ".join(...)             one text of them, "; " between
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

    # We start the parts of the final reply with the model's reply.
    parts = [answer]

    # happened(run.calls) gives each payment and ticket as a pair: the id a reply should mention, and a sentence about it.
    for record_id, sentence in happened(run.calls):
        # If the reply never mentions that id, we add the sentence to the parts.
        if record_id not in answer:
            parts.append(sentence)

    # We join the parts with spaces into the final reply.
    answer = " ".join(parts)

    # missing(concerns, answer) runs again on the final reply: the concerns whose claim id it still leaves out.
    still_open = missing(concerns, answer)

    # If a claim is still left out, we name it as not answered yet.
    if still_open:
        # We add one sentence at the end of answer (`+=`): " Not answered yet: EX-211."
        #   c["expense_id"] for c in ...  the claim id of each open concern
        #   ", ".join(...)                one text of them, ", " between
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
