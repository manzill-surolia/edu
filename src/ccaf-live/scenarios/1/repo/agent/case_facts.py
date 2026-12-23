"""
S1.5 · Keep the case facts, drop the rest
Domain 5 · Context Management & Reliability (15%)

WHAT THE EXAM TESTS
  - Tool results pile up in the context. A PostToolUse hook can cut each
    one to the few fields the case needs, before Claude reads it.
  - The same hook brings different formats into one: a Unix time becomes
    an ISO date and a status number becomes a word.
  - Summaries turn "$47.50 on 15 December" into "a recent refund". Keep
    amounts, dates, ids and statuses in a separate block of case facts.
    Send it with every request, at the start: the middle of a long input
    is where details get lost.
  - The API keeps nothing. Send the complete history, or replace the old
    part on purpose with facts and a recap, as here. Dropping it
    silently loses the thread.
  - Tool definitions take context too, used or not. (Today the Agent
    SDK's tool search, on by default, loads them only when needed.)

KEY IDEAS
  - Code copies the facts from tool results; Claude never rewrites them,
    so they can't drift.
  - Distractor: "summarise the whole conversation as it grows". Wrong on
    its own: amounts, dates and references are the first thing a summary
    loses. Summarise the talk, but keep the exact values outside the
    summary.
  - Distractor: "send only the last ten messages" (a sliding window).
    Wrong on its own: the order number from the first message slides out
    of view.
  - Distractor: "a bigger context window solves it". Wrong: the noise
    still buries what matters, and is paid for again in every round.
  - Distractor: "look everything up again for each message". Wrong:
    slow, and it fills the context a second time.

RUN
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
            # Step 1: Trim the order BEFORE it enters the conversation. Cutting it out later would mean editing
            # history that was already sent, which breaks prompt caching and can be refused by the API.
            short = {k: data[k] for k in KEEP}
            self.orders[short["order_id"]] = short
            self.log(f"[1] lookup_order {short['order_id']}: {len(json.dumps(data))} -> {len(json.dumps(short))} characters")
            return new_output(short)

        # Step 2: Save exact values as they arrive, sorted by kind. (An order was saved above, in its short form.)
        # The refund system sends a status number and a Unix time, orders use words and ISO dates. One format for
        # both means Claude never has to guess what "status 2" is.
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

    # Step 3: The earlier talk shrinks to one short line per message. Values can get lost here, and that is
    # fine, because none of them lives only here.
    earlier = "<earlier_messages>\n" + "\n".join(recap) + "\n</earlier_messages>"

    # Step 4: A new customer message starts a new request: facts first, then the recap, then the new
    # question at the end. The old tool results are not sent again. The system prompt stays the same.
    facts.log(f"[4] sent: facts {len(facts.block())} + recap {len(earlier)} + message {len(message)} characters")
    return f"{facts.block()}\n\n{earlier}\n\n{message}"


def not_in_facts(answer: str, facts: CaseFacts) -> list[str]:
    # Step 5: Compare every id and amount in an answer with the facts. A value that isn't there was worked out,
    # misremembered, made up, or only claimed by the customer: code can catch it before the customer reads it.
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
    chat = Conversation(get_client([r for _, script in TURNS for r in script]), log=say)  # the full agent of S1.6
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
