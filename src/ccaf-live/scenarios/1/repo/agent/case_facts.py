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

    def after_tool(self, event: dict) -> dict:
        """A PostToolUse hook: save the facts, and give Claude the result in the form the case needs."""
        name, data = short_name(event["tool_name"]), read_result(event["tool_response"])
        self.raw_size += len(json.dumps(data))
        if name == "lookup_order":
            # Step 1: Trim lookup_order's verbose tool outputs to only relevant fields before they accumulate in context.
            #
            #   Every order from the shop's system comes with a dozen extra fields of warehouse, tracking, box and payment data; a refund case needs five fields, and the rest would ride along in every later request.
            #
            #   Good practice: trim tool results to the fields the task needs before Claude reads them, because every tool result stays in the history and is sent again with each later request.
            #   Bad practice: passing the full record from the shop's system: a dozen warehouse and payment fields fill the context and bury the few that matter.
            #
            #   The fix is a PostToolUse hook, code that runs after each tool and before Claude reads the result, that keeps only the KEEP fields: CaseFacts.after_tool(event).
            # Only the five KEEP fields stay; cutting here, before Claude reads it, means no history already sent has to be edited later.
            short = {k: data[k] for k in KEEP}
            # self.orders keeps the short order under its order_id, for the case facts.
            self.orders[short["order_id"]] = short
            self.log(f"[1] lookup_order {short['order_id']}: {len(json.dumps(data))} -> {len(json.dumps(short))} characters")
            # new_output(short) is the Agent SDK's updatedToolOutput: Claude reads the short order, not the tool's own result.
            return new_output(short)

        # Step 2: Normalize heterogeneous data formats (Unix timestamps, ISO 8601, numeric status codes) and save exact values.
        #
        #   The refund system answers "status": 2 and "created": 1797292800, while orders use words and dates like "2026-12-02"; Claude shouldn't have to guess that 2 means approved, and the facts should hold one format.
        #
        #   Good practice: turn codes and timestamps into words and dates before Claude reads them, so it never has to guess what a status number or a Unix time means.
        #   Bad practice: handing Claude raw values like "status": 2: it may guess the wrong meaning and tell the customer a refund was declined.
        #
        #   The fix is to turn the refund's numbers into the orders' words and dates and save it, with a verified customer and each hand-over: CaseFacts.after_tool(event) does it.
        # A refund comes in the refund system's own format, so it is normalized before Claude reads it.
        if name == "process_refund":
            # REFUND_STATUS.get(status) turns the number into a word: 2 is "approved", and a number it doesn't know is "unknown".
            word = REFUND_STATUS.get(data["status"], "unknown")
            # datetime.fromtimestamp(created, timezone.utc) turns the Unix time into an ISO 8601 date, the orders' format.
            day = datetime.fromtimestamp(data["created"], timezone.utc).date().isoformat()
            self.log(f"[2] {data['refund_id']}: status {data['status']}, created {data['created']} -> {word}, {day}")
            # The refund keeps its exact refund_id and amount; only the status and the date change form.
            refund = data | {"status": word, "created": day}
            # self.refunds keeps it for the case facts, and new_output(refund) gives Claude the same normalized form.
            self.refunds.append(refund)
            return new_output(refund)
        # One match by email is the verified customer, saved as the case's customer.
        if name == "get_customer" and data.get("matched_by") == "email" and len(data["matches"]) == 1:
            self.customer = data["matches"][0]
        # A hand-over is saved with its ticket_id, reason and root cause, so the facts can answer "what is still open?".
        elif name == "escalate_to_human":
            self.handovers.append({"ticket_id": data["ticket_id"], "reason": data["reason"], "about": data["summary"]["root_cause"]})
        # {} for any other result: Claude reads it unchanged.
        return {}

    def block(self) -> str:
        lines = [f"customer: {json.dumps(self.customer)}" if self.customer else "customer: not verified yet"]
        lines += [f"order: {json.dumps(o)}" for o in self.orders.values()]
        lines += [f"refund: {json.dumps(r)}" for r in self.refunds]
        lines += [f"handed over: {json.dumps(h)}" for h in self.handovers]
        return "<case_facts>\n" + "\n".join(lines) + "\n</case_facts>"


def shorten(words: str, limit: int = 70) -> str:
    return words if len(words) <= limit else words[:limit].rsplit(" ", 1)[0] + "..."


def next_request(facts: CaseFacts, recap: list[str], message: str) -> str:
    if not recap:
        return message

    # Step 3: Keep the summarized history short: one line per earlier message, never the only home of a value.
    #
    #   A recap line like "agent: The hub was delivered on 2026-12-08. The chair refund needs a..." has lost words, and a summary can lose amounts or dates too; that is safe only because the case facts hold every exact value.
    #
    #   Good practice: let a recap shorten the earlier talk, but keep every exact amount, date and id in a separate facts block that no summary rewrites.
    #   Bad practice: making a summary the only place a value lives: shortened lines drop words, and an amount or a date is gone for good.
    #
    #   The fix is one short line per earlier message, wrapped in <earlier_messages>: next_request(facts, recap, message) adds it to the request.
    # Each line of recap was cut by shorten(words, limit) in Conversation.send(message); here they are joined into one block.
    earlier = "<earlier_messages>\n" + "\n".join(recap) + "\n</earlier_messages>"

    # Step 4: Send the persistent "case facts" block first in each prompt, then the recap, then the new message.
    #
    #   Models read the start and the end of a long input best and can miss the middle, the "lost in the middle" effect; so Asha's exact refunds and orders go first, and her new question goes last.
    #
    #   Good practice: put the key facts at the top of a long prompt and the new question at the end, because models can miss details buried in the middle of a long input.
    #   Bad practice: appending everything in the order it came: the exact values end up mid-history, and Claude can overlook them ("lost in the middle").
    #
    #   The fix is a request of three parts in that order, without the old tool results, while the system prompt stays the same: next_request(facts, recap, message) builds it.
    # facts.block() writes the customer, the orders, the refunds and the hand-overs as one <case_facts> block.
    facts.log(f"[4] sent: facts {len(facts.block())} + recap {len(earlier)} + message {len(message)} characters")
    # The facts come first and the new message last, the two places a long input is read best.
    return f"{facts.block()}\n\n{earlier}\n\n{message}"


def not_in_facts(answer: str, facts: CaseFacts) -> list[str]:
    # Step 5: Compare the order IDs, amounts and other ids in the answer with the case facts.
    #
    #   If an answer says "$78.00 for the chair" or names a ticket H-002 that doesn't exist, the value was worked out, misremembered, made up or only claimed by the customer, and code can spot it because the facts hold every real value.
    #
    #   Good practice: check every amount and id in Claude's answer against the values your tools returned, and flag any you can't find before the answer goes out.
    #   Bad practice: sending Claude's answer as it is: a misremembered amount or a ticket number that doesn't exist reaches the customer as fact.
    #
    #   The fix is to pull every dollar amount and every A-, R- or H- id out of the answer and look for it in the facts: not_in_facts(answer, facts) returns those it can't find.
    # known holds every order total, refund amount and REFUND_LIMIT from the facts, written with two decimals.
    known = {f"{n:.2f}" for n in [*(o["total"] for o in facts.orders.values()), *(r["amount"] for r in facts.refunds), REFUND_LIMIT]}
    # re.findall pulls each $ amount out of the answer, with its commas removed.
    amounts = [a.replace(",", "") for a in re.findall(r"\$(\d[\d,]*(?:\.\d\d)?)", answer)]
    # ids are the A-, R- and H- numbers in the answer, and known_ids those in facts.block().
    ids, known_ids = (re.findall(r"\b[ARH]-\d+", words) for words in (answer, facts.block()))
    # What the answer holds and the facts don't comes back as a list; Conversation.send(message) keeps it in self.unknown.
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
