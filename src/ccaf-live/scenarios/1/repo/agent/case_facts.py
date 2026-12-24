"""
Keep the case facts, drop the rest.

A PostToolUse hook trims each result and saves its exact values.
  - Later requests send the facts first, the talk as a short recap.
  - Ids and amounts in an answer are checked against the facts.

Run:
  python -m agent.case_facts          scripted replies, no key needed
  python -m agent.case_facts --live   real Claude, the same messages
"""

from __future__ import annotations

import json
import re
from datetime import datetime, timezone

from agent.loop import short_name
from hooks.refund_guard import REFUND_LIMIT
from mcp_server.errors import ok, read_result

KEEP = ("order_id", "item", "total", "status", "delivered")
REFUND_STATUS = {1: "pending", 2: "approved"}  # the refund system's numbers


def new_output(data: dict) -> dict:
    """The Agent SDK's answer format for "give Claude this instead of the tool's own result"."""
    return {"hookSpecificOutput": {"hookEventName": "PostToolUse", "updatedToolOutput": ok(data)["content"]}}


class CaseFacts:
    """Exact values for one case, copied by code from tool results. Claude never rewrites them."""

    def __init__(self, log=lambda line: None):
        self.log = log
        self.customer: dict = {}
        self.orders: dict[str, dict] = {}
        self.refunds: list[dict] = []
        self.handovers: list[dict] = []
        self.raw_size = 0  # characters of tool output before trimming, to show the difference

    # We define after_tool(): a PostToolUse hook that saves the case facts and gives the model each result in the form the case needs (-> dict).
    def after_tool(self, event: dict) -> dict:
        # short_name() strips the mcp__support__ prefix off the tool's name, and read_result() opens the JSON inside the tool's response.
        name, data = short_name(event["tool_name"]), read_result(event["tool_response"])

        # We add the length of the full result as JSON text, len(json.dumps(data)), to self.raw_size (+= adds to it), to compare with the facts at the end.
        self.raw_size += len(json.dumps(data))

        # If the tool was lookup_order, we cut the order down before the model reads it.
        if name == "lookup_order":
            #   Good practice: trim tool results to the fields the task needs before the model reads them, because every tool result stays in the history and is sent again with each later request.

            #   Bad practice: passing the full record from the shop's system: a dozen warehouse and payment fields fill the context and bury the few that matter.

            # Step 1:

            # We keep only the fields named in KEEP (order_id, item, total, status, delivered) and drop the warehouse and payment ones (the braces are a short for loop that builds a dict).
            short = {k: data[k] for k in KEEP}

            # self.orders keeps the short order under its order_id, for the case facts.
            self.orders[short["order_id"]] = short

            # We log the [1] line: the order's size in characters as JSON (len of json.dumps), before and after the cut.
            self.log(f"[1] lookup_order {short['order_id']}: {len(json.dumps(data))} -> {len(json.dumps(short))} characters")

            # new_output(short) is the Agent SDK's updatedToolOutput: the model reads the short order, not the tool's own result.
            return new_output(short)

        #   Good practice: turn codes and timestamps into words and dates before the model reads them, so it never has to guess what a status number or a Unix time means.

        #   Bad practice: handing the model raw values like "status": 2: it may guess the wrong meaning and tell the customer a refund was declined.

        # Step 2:

        # If the tool was process_refund, we put its status number and its Unix time into a word and a date.
        if name == "process_refund":
            # REFUND_STATUS.get(status) turns the number into a word: 2 is "approved", and a number it doesn't know is "unknown".
            word = REFUND_STATUS.get(data["status"], "unknown")

            # datetime.fromtimestamp(created, timezone.utc) reads the Unix time, and .date().isoformat() writes it as an ISO 8601 date such as 2026-12-15, the orders' format.
            day = datetime.fromtimestamp(data["created"], timezone.utc).date().isoformat()

            # We log the [2] line: the refund's raw status and created values, and the word and date they became.
            self.log(f"[2] {data['refund_id']}: status {data['status']}, created {data['created']} -> {word}, {day}")

            # The refund keeps its exact refund_id and amount; only the status and the date change form (`a | b` merges two dicts, and b wins).
            refund = data | {"status": word, "created": day}

            # self.refunds keeps the refund for the case facts.
            self.refunds.append(refund)

            # new_output(refund) gives the model the same normalized form.
            return new_output(refund)

        # If get_customer found one match by email, that is the verified customer, and we save it as the case's customer.
        if name == "get_customer" and data.get("matched_by") == "email" and len(data["matches"]) == 1:
            self.customer = data["matches"][0]

        # If the tool was escalate_to_human, we save the hand-over with its ticket_id, reason and root cause, so the facts can answer "what is still open?".
        elif name == "escalate_to_human":
            self.handovers.append({"ticket_id": data["ticket_id"], "reason": data["reason"], "about": data["summary"]["root_cause"]})

        # For any other result we return {}, so the model reads it unchanged.
        return {}

    def block(self) -> str:
        lines = [f"customer: {json.dumps(self.customer)}" if self.customer else "customer: not verified yet"]
        lines += [f"order: {json.dumps(o)}" for o in self.orders.values()]
        lines += [f"refund: {json.dumps(r)}" for r in self.refunds]
        lines += [f"handed over: {json.dumps(h)}" for h in self.handovers]
        return "<case_facts>\n" + "\n".join(lines) + "\n</case_facts>"


def shorten(words: str, limit: int = 70) -> str:
    return words if len(words) <= limit else words[:limit].rsplit(" ", 1)[0] + "..."


# We define next_request(): it writes the text of the next request (-> str): the case facts, the earlier talk as a recap, then the new message.
def next_request(facts: CaseFacts, recap: list[str], message: str) -> str:
    # If there is no recap yet, this is the case's first message, so it goes out as it is.
    if not recap:
        return message

    #   Good practice: let a recap shorten the earlier talk, but keep every exact amount, date and id in a separate facts block that no summary rewrites.

    #   Bad practice: making a summary the only place a value lives: shortened lines drop words, and an amount or a date is gone for good.

    # Step 3:

    # We put the recap's lines one under another ("\n".join) between <earlier_messages> tags.
    earlier = "<earlier_messages>\n" + "\n".join(recap) + "\n</earlier_messages>"

    #   Good practice: put the key facts at the top of a long prompt and the new question at the end, because models can miss details buried in the middle of a long input.

    #   Bad practice: appending everything in the order it came: the exact values end up mid-history, and the model can overlook them ("lost in the middle").

    # Step 4:

    # We log the [4] line: how many characters the facts block (facts.block()), the recap and the new message each take.
    facts.log(f"[4] sent: facts {len(facts.block())} + recap {len(earlier)} + message {len(message)} characters")

    # The facts come first and the new message last, the two places a long input is read best.
    return f"{facts.block()}\n\n{earlier}\n\n{message}"


#   Good practice: check every amount and id in the model's answer against the values your tools returned, and flag any you can't find before the answer goes out.

#   Bad practice: sending the model's answer as it is: a misremembered amount or a ticket number that doesn't exist reaches the customer as fact.

# We define not_in_facts(): it lists each amount and id in the answer that the case facts don't hold (-> list[str]).
def not_in_facts(answer: str, facts: CaseFacts) -> list[str]:
    # Step 5:

    # known holds every order total, refund amount and REFUND_LIMIT written with two decimals, f"{n:.2f}" (`*` lays each group out item by item; the braces make a set).
    known = {f"{n:.2f}" for n in [*(o["total"] for o in facts.orders.values()), *(r["amount"] for r in facts.refunds), REFUND_LIMIT]}

    # re.findall pulls each $ amount out of the answer, and replace(",", "") removes its commas.
    amounts = [a.replace(",", "") for a in re.findall(r"\$(\d[\d,]*(?:\.\d\d)?)", answer)]

    # re.findall finds the A-, R- and H- numbers in two texts: ids in the answer, known_ids in facts.block() (the round brackets are a short for loop; its two results go to the two names).
    ids, known_ids = (re.findall(r"\b[ARH]-\d+", words) for words in (answer, facts.block()))

    # We return each $ amount and id the answer holds and the facts don't, as one list (`+` joins two lists); Conversation.send(message) keeps it in self.unknown.
    return [f"${a}" for a in amounts if f"{float(a):.2f}" not in known] + [i for i in ids if i not in known_ids]


def main() -> None:
    from agent.support_agent import Conversation
    from backend import store
    from claude_env import get_client
    from demo.long_case import TURNS
    from explain import explained
    from mcp_server.server import TOOLS

    say = explained({
        1: "A hook cuts each order to the few fields the case needs before Claude reads it, so the context stays small.",
        2: "Exact values are saved as they arrive, in one format: status 2 becomes approved, a Unix time becomes a date.",
        3: "The talk itself shrinks to one short line per message. Values may get cut here: the facts have them.",
        4: "The next request starts with the facts, then the recap, then the new question. Old tool results are not sent again.",
        5: "Each id and amount in the last answer is compared with the facts, so a made-up value would show here.",
    })
    store.reset()
    chat = Conversation(get_client([r for _, script in TURNS for r in script]), log=say)  # the full agent
    for n, (message, _) in enumerate(TURNS, 1):
        print(f"--- message {n}: {message}")
        run = chat.send(message)
        print(f"    tools: {', '.join(run.calls) or 'none needed'}\n    answer: {run.answer}")
    facts = chat.facts
    say("[2] the facts at the end of the case:")
    print("\n".join("      " + line for line in facts.block().splitlines()[1:-1]))
    say("[3] the recap, with values cut off:")
    print("\n".join("      " + line for line in chat.recap[:4]))
    say(f"[5] ids and amounts not in the facts: {', '.join(chat.unknown) or 'none'}")
    print(f"all tool output: {facts.raw_size} characters; the facts: {len(facts.block())}")
    print(f"the {len(TOOLS)} tool definitions: {len(json.dumps(TOOLS))} characters, sent with every request")


if __name__ == "__main__":
    main()
