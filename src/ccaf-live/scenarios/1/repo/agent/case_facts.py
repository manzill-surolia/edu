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
            # Step 1: Trim the order BEFORE it enters the conversation.
            #   Why: cutting it later means editing history that was already sent.
            #   - That breaks prompt caching and can be refused by the API.
            short = {k: data[k] for k in KEEP}
            self.orders[short["order_id"]] = short
            self.log(f"[1] lookup_order {short['order_id']}: {len(json.dumps(data))} -> {len(json.dumps(short))} characters")
            return new_output(short)

        # Step 2: Save exact values as they arrive, by kind, in one format.
        #   Why: Claude never has to guess what "status 2" is.
        #   - Refunds come with a status number and a Unix time; they are
        #     turned into the orders' words and ISO dates.
        #   - An order was saved above, in its short form.
        if name == "process_refund":
            word = REFUND_STATUS.get(data["status"], "unknown")
            day = datetime.fromtimestamp(data["created"], timezone.utc).date().isoformat()
            self.log(f"[2] {data['refund_id']}: status {data['status']}, created {data['created']} -> {word}, {day}")
            refund = data | {"status": word, "created": day}
            self.refunds.append(refund)
            return new_output(refund)
        if name == "get_customer" and data.get("matched_by") == "email" and len(data["matches"]) == 1:
            self.customer = data["matches"][0]
        elif name == "escalate_to_human":  # "about" lets the facts answer "what is still open?"
            self.handovers.append({"ticket_id": data["ticket_id"], "reason": data["reason"], "about": data["summary"]["root_cause"]})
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

    # Step 3: Shrink the earlier talk to one short line per message.
    #   Why: losing a value here is fine: none of them lives only here.
    earlier = "<earlier_messages>\n" + "\n".join(recap) + "\n</earlier_messages>"

    # Step 4: Build the next request: facts, then the recap, then the message.
    #   Why: details get lost in the middle of a long input, so facts go first.
    #   - A new customer message starts a new request; its question goes last.
    #   - Old tool results are not sent again; the system prompt stays.
    facts.log(f"[4] sent: facts {len(facts.block())} + recap {len(earlier)} + message {len(message)} characters")
    return f"{facts.block()}\n\n{earlier}\n\n{message}"


def not_in_facts(answer: str, facts: CaseFacts) -> list[str]:
    # Step 5: Compare every id and amount in the answer with the facts.
    #   Why: code can catch a wrong value before the customer reads it.
    #   - A value not in the facts was worked out, misremembered, made up,
    #     or only claimed by the customer.
    known = {f"{n:.2f}" for n in [*(o["total"] for o in facts.orders.values()), *(r["amount"] for r in facts.refunds), REFUND_LIMIT]}
    amounts = [a.replace(",", "") for a in re.findall(r"\$(\d[\d,]*(?:\.\d\d)?)", answer)]
    ids, known_ids = (re.findall(r"\b[ARH]-\d+", words) for words in (answer, facts.block()))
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
