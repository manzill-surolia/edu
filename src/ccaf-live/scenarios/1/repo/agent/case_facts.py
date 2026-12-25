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

    # after_tool(): a PostToolUse hook that saves the case facts and gives the model each result in the form the case needs.
    #   def after_tool(...)  makes a function with this name; it runs
    #                        after each tool, from Conversation.after_tool()
    #   self                 the CaseFacts object of this one case
    #   event: dict          input: the hook's dict: the tool's name,
    #                        "mcp__support__lookup_order", and its response
    #   -> dict              returns the model's new output, or {}: the
    #                        result goes to the model unchanged
    def after_tool(self, event: dict) -> dict:
        # short_name() strips the mcp__support__ prefix off the tool's name: "lookup_order".
        name = short_name(event["tool_name"])

        # read_result() opens the JSON inside the tool's response, as a dict.
        data = read_result(event["tool_response"])

        # We add the length of the full result as JSON text to self.raw_size (+= adds to it), to compare with the facts at the end.
        #   json.dumps(data)  the result as JSON text
        #   len(...)          how many characters that text has
        self.raw_size += len(json.dumps(data))

        # If the tool was lookup_order, we cut the order down before the model reads it.
        if name == "lookup_order":
            #   Good practice: trim tool results to the fields the task needs before the model reads them, because every tool result stays in the history and is sent again with each later request.

            #   Bad practice: passing the full record from the shop's system: a dozen warehouse and payment fields fill the context and bury the few that matter.

            # Step 1:

            # We keep only the fields named in KEEP (order_id, item, total, status, delivered) and drop the warehouse and payment ones (the braces are a short for loop that builds a dict).
            #   {k: data[k] ...}  a new dict: each kept field with its value
            #   for k in KEEP     goes through each name: "order_id", ...
            short = {k: data[k] for k in KEEP}

            # self.orders keeps the short order under its order_id, for the case facts.
            self.orders[short["order_id"]] = short

            # We count the characters of the full order written as JSON text (len of json.dumps), before the cut.
            #   json.dumps(data)  the whole order as JSON text
            #   len(...)          how many characters it has: 887
            full_size = len(json.dumps(data))

            # We count the characters of the short order written as JSON text, after the cut.
            #   json.dumps(short)  the short order as JSON text
            #   len(...)           how many characters it has: 108
            short_size = len(json.dumps(short))

            # We log the [1] line: the order's id and its size before and after the cut: "A-1001: 887 -> 108 characters".
            self.log(f"[1] lookup_order {short['order_id']}: {full_size} -> {short_size} characters")

            # new_output(short) is the Agent SDK's updatedToolOutput: the model reads the short order, not the tool's own result.
            return new_output(short)

        #   Good practice: turn codes and timestamps into words and dates before the model reads them, so it never has to guess what a status number or a Unix time means.

        #   Bad practice: handing the model raw values like "status": 2: it may guess the wrong meaning and tell the customer a refund was declined.

        # Step 2:

        # If the tool was process_refund, we put its status number and its Unix time into a word and a date.
        if name == "process_refund":
            # REFUND_STATUS.get(status) turns the number into a word: 2 is "approved", and a number it doesn't know is "unknown".
            word = REFUND_STATUS.get(data["status"], "unknown")

            # datetime.fromtimestamp() reads the Unix time in data["created"] as a moment in UTC (timezone.utc).
            created_at = datetime.fromtimestamp(data["created"], timezone.utc)

            # .date() keeps only the day of that moment.
            created_day = created_at.date()

            # .isoformat() writes the day as an ISO 8601 date such as 2026-12-15, the orders' format.
            day = created_day.isoformat()

            # We log the [2] line: the refund's raw status and created values, and the word and date they became.
            self.log(f"[2] {data['refund_id']}: status {data['status']}, created {data['created']} -> {word}, {day}")

            # The refund keeps its exact refund_id and amount; only the status and the date change form (`a | b` merges two dicts, and b wins).
            #   data                 the refund from the tool: status 2
            #   |                    merges the two dicts into a new one
            #   {"status": word...}  the new values, which win: "approved"
            refund = data | {"status": word, "created": day}

            # self.refunds keeps the refund for the case facts.
            self.refunds.append(refund)

            # new_output(refund) gives the model the same normalized form.
            return new_output(refund)

        # If get_customer found one match by email, that is the verified customer, and we save it as the case's customer.
        #   data.get("matched_by")  how it was found: "email" or "name"
        #   len(data["matches"])    how many customers it found
        #   data["matches"][0]      the first and only one of them
        if name == "get_customer" and data.get("matched_by") == "email" and len(data["matches"]) == 1:
            self.customer = data["matches"][0]

        # If the tool was escalate_to_human, we save the hand-over with its ticket_id, reason and root cause, so the facts can answer "what is still open?".
        #   self.handovers.append({...})   adds one dict at the end
        #   data["summary"]["root_cause"]  the root cause, from the
        #                                  ticket's summary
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


# next_request(): writes the text of the next request: the case facts, the earlier talk as a recap, then the new message.
#   def next_request(...)  makes a function with this name;
#                          Conversation.send() runs it for each message
#   facts: CaseFacts       input: the exact values of this case
#   recap: list[str]       input: the earlier talk, a short line per
#                          message: "customer: The lamp A-1001 ..."
#   message: str           input: the customer's new message, "The
#                          chair A-1002 wobbles too, refund it. ..."
#   -> str                 returns the whole text of the request
def next_request(facts: CaseFacts, recap: list[str], message: str) -> str:
    # If there is no recap yet, this is the case's first message, so it goes out as it is.
    if not recap:
        return message

    #   Good practice: let a recap shorten the earlier talk, but keep every exact amount, date and id in a separate facts block that no summary rewrites.

    #   Bad practice: making a summary the only place a value lives: shortened lines drop words, and an amount or a date is gone for good.

    # Step 3:

    # We put the recap's lines one under another ("\n".join) between <earlier_messages> tags.
    #   "<earlier_messages>\n"  the opening tag, then a line break
    #   "\n".join(recap)        the recap's lines, each on a line of its own
    #   + ... +                 joins the three texts into one
    earlier = "<earlier_messages>\n" + "\n".join(recap) + "\n</earlier_messages>"

    #   Good practice: put the key facts at the top of a long prompt and the new question at the end, because models can miss details buried in the middle of a long input.

    #   Bad practice: appending everything in the order it came: the exact values end up mid-history, and the model can overlook them ("lost in the middle").

    # Step 4:

    # facts.block() writes the case facts as one text between <case_facts> tags.
    facts_text = facts.block()

    # We log the [4] line: how many characters (len) the facts block, the recap and the new message each take.
    facts.log(f"[4] sent: facts {len(facts_text)} + recap {len(earlier)} + message {len(message)} characters")

    # The facts come first and the new message last, the two places a long input is read best.
    #   facts.block()  the case facts, written again for the request
    #   \n\n           an empty line between the parts
    return f"{facts.block()}\n\n{earlier}\n\n{message}"


#   Good practice: check every amount and id in the model's answer against the values your tools returned, and flag any you can't find before the answer goes out.

#   Bad practice: sending the model's answer as it is: a misremembered amount or a ticket number that doesn't exist reaches the customer as fact.

# not_in_facts(): lists each amount and id in the answer that the case facts don't hold.
#   def not_in_facts(...)  makes a function with this name;
#                          Conversation.send() runs it on each answer
#   answer: str            input: the model's answer, "I've refunded
#                          $47.50, reference R-001."
#   facts: CaseFacts       input: the exact values of this case
#   -> list[str]           returns what the facts don't hold, such as
#                          ["$74.50", "R-009"]; [] when all is known
def not_in_facts(answer: str, facts: CaseFacts) -> list[str]:
    # Step 5:

    # We start an empty list, numbers, for every amount the case facts know.
    numbers = []

    # We add the total of each order in the facts (facts.orders.values() gives the short orders).
    for order in facts.orders.values():
        numbers.append(order["total"])

    # We add the amount of each refund in the facts.
    for refund in facts.refunds:
        numbers.append(refund["amount"])

    # We add REFUND_LIMIT, the $500 limit, which an answer may name too.
    numbers.append(REFUND_LIMIT)

    # We start an empty set, known, for those amounts written as text (a set holds each text once).
    known = set()

    # We write each number with two decimals, f"{number:.2f}", so 47.5 becomes "47.50", and add it to known.
    for number in numbers:
        known.add(f"{number:.2f}")

    # re.findall() pulls each $ amount out of the answer, without its "$": ["47.50"].
    #   r"..."         the pattern, as a raw text: a backslash stays
    #   \$             a dollar sign
    #   (\d[\d,]*...)  the digits after it, commas and cents included
    found = re.findall(r"\$(\d[\d,]*(?:\.\d\d)?)", answer)

    # We remove the commas from each amount, so "1,250.00" becomes "1250.00" (the brackets are a short for loop).
    #   a.replace(",", "")  the amount without its commas
    #   for a in found      goes through each amount that was found
    amounts = [a.replace(",", "") for a in found]

    # The pattern of an id: A-, R- or H- and its number, a whole word (\b), such as "R-001".
    id_pattern = r"\b[ARH]-\d+"

    # re.findall() finds the ids in the answer: ["R-001"].
    ids = re.findall(id_pattern, answer)

    # facts.block() writes the case facts as one text, to look for ids in.
    facts_text = facts.block()

    # re.findall() finds the ids in the facts, the ones that are known.
    known_ids = re.findall(id_pattern, facts_text)

    # We start an empty list, unknown, for each amount and id that the facts don't hold.
    unknown = []

    # We go through the amounts of the answer one at a time, in their order.
    for amount in amounts:
        # We write the amount as a number with two decimals, so "47.5" becomes "47.50", as in known.
        #   float(amount)  the text "47.5" as the number 47.5
        #   :.2f           written with two decimals: "47.50"
        as_money = f"{float(amount):.2f}"

        # If the facts don't hold that amount, we add it to unknown with its "$": "$74.50".
        if as_money not in known:
            unknown.append(f"${amount}")

    # We go through the ids of the answer one at a time, in their order.
    for found_id in ids:
        # If the facts don't hold that id, we add it to unknown: "R-009".
        if found_id not in known_ids:
            unknown.append(found_id)

    # We return the amounts first, then the ids; Conversation.send(message) keeps the list in self.unknown.
    return unknown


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
