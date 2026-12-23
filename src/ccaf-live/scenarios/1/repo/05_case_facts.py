"""
S1.5 · Keep the case facts, drop the rest
Scenario 1 · Customer Support Resolution Agent

WHAT THE EXAM TESTS
  - Tool results pile up in the context. Keep the few fields the case needs, not everything the system returns.
  - Summaries turn "$47.50 on 2 December" into "a recent refund". Keep amounts, dates, ids and statuses in
    a separate block of case facts, and send that block with every request.
  - Put the facts at the start of the input, where they are not lost in the middle of a long history.

EXAM TRAP
  Summarising the whole conversation to save tokens. Summarise the talk if you like, but the exact values
  must live outside the summary.

RUN
  python 05_case_facts.py          scripted replies, no key needed
  python 05_case_facts.py --live   real Claude handles the three messages
"""

from __future__ import annotations

import json
import re
from importlib import import_module

from claude_env import get_client, reply, text, tool_use
from support_agent import read_result, run_agent, short_name

mcp_server = import_module("02_mcp_server")
KEEP = ("order_id", "item", "total", "status", "delivered")


def call_tool(name: str, args: dict) -> dict:
    """The tools of S1.2, but lookup_order answers like a real order system: with everything it has."""
    result = mcp_server.call_tool(name, args)
    if name != "lookup_order" or result["isError"]:
        return result
    extra = {"warehouse": "WH-07", "pick_batch": "PB-88121", "carrier": "QuickShip", "carrier_service": "2-day",
             "tracking_events": [{"code": c, "hub": "Hub 14", "scanner": "S-220"} for c in ("PU", "AR", "DP", "OD", "DL")],
             "box": {"length_cm": 40, "width_cm": 30, "height_cm": 22, "weight_g": 1840}, "tax_code": "TX-2",
             "payment": {"method": "card", "network": "visa", "auth_code": "8841", "settled": True},
             "marketing": {"campaign": "WINTER", "segment": "S3", "coupon": None}, "gift_wrap": False,
             "invoice_url": "https://shop.example.com/invoices/8841", "last_sync": "2026-12-14T03:10:00Z"}
    return mcp_server.ok(read_result(result["content"]) | extra)


class CaseFacts:
    """Exact values for one case, copied by code from tool results. Claude never rewrites them."""

    def __init__(self, log=print):
        self.log = log
        self.customer: dict = {}
        self.orders: dict[str, dict] = {}
        self.refunds: list[dict] = []
        self.handovers: list[dict] = []
        self.raw_size = 0  # characters of tool output before trimming, to show the difference

    def after_tool(self, event: dict) -> dict:
        """A PostToolUse hook: save the facts, then hand Claude the short version of a long result."""
        name, data = short_name(event["tool_name"]), read_result(event["tool_response"])
        self.raw_size += len(json.dumps(data))

        # Step 2: Save exact values as they arrive, sorted by kind. The refund carries its own id, so
        # "which refund was that?" still has an answer ten messages later.
        if name == "get_customer" and data.get("matched_by") == "email" and len(data["matches"]) == 1:
            self.customer = data["matches"][0]
        elif name == "process_refund":
            self.refunds.append(data)
        elif name == "escalate_to_human":
            self.handovers.append({"ticket_id": data["ticket_id"], "reason": data["reason"]})
        if name != "lookup_order":
            return {}

        # Step 1: Trim the order BEFORE it enters the conversation. Cutting it out later would mean editing
        # history that was already sent, which breaks prompt caching and can be refused by the API.
        short = {k: data[k] for k in KEEP}
        self.orders[short["order_id"]] = short
        self.log(f"[1] lookup_order {short['order_id']}: {len(json.dumps(data))} -> {len(json.dumps(short))} characters")
        return {"hookSpecificOutput": {"hookEventName": "PostToolUse", "updatedToolOutput": mcp_server.ok(short)["content"]}}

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
    print(f"[4] sent: facts {len(facts.block())} + recap {len(earlier)} + message {len(message)} characters")
    return f"{facts.block()}\n\n{earlier}\n\n{message}"


def not_in_facts(answer: str, facts: CaseFacts) -> list[str]:
    """Order numbers, references and dollar amounts in the answer that the facts don't contain."""
    # Only real amounts count, not digits from dates or ids. 500 is the limit, which an answer may mention.
    known = {f"{n:.2f}" for n in [500.0, *(o["total"] for o in facts.orders.values()), *(r["amount"] for r in facts.refunds)]}
    amounts = [a.replace(",", "") for a in re.findall(r"\$(\d[\d,]*(?:\.\d\d)?)", answer)]
    ids = re.findall(r"\b[ARH]-\d+", answer)
    return [f"${a}" for a in amounts if f"{float(a):.2f}" not in known] + [i for i in ids if i not in facts.block()]


SYSTEM = """You are a support agent. Today is 2026-12-15. Verify the customer by email, look up an order before you
refund it, and be brief.
Refunds over $500 need a person: call escalate_to_human.
<case_facts> holds exact values from our systems. Use them for amounts, dates and references, and
don't look them up again."""

TURNS = [
    ("asha@example.com. The lamp A-1001 arrived broken. I'd like my money back please.", [
        reply("tool_use", tool_use("t1", "get_customer", {"email": "asha@example.com", "name": None})),
        reply("tool_use", tool_use("t2", "lookup_order", {"order_id": "A-1001"})),
        reply("tool_use", tool_use("t3", "process_refund", {"customer_id": "C-501", "order_id": "A-1001", "amount": 47.5})),
        reply("end_turn", text("Sorry about the lamp. I've refunded $47.50, reference R-001."))]),
    ("The chair A-1002 wobbles too, refund it. And did my hub A-1004 come?", [
        reply("tool_use", tool_use("t4", "lookup_order", {"order_id": "A-1002"}), tool_use("t5", "lookup_order", {"order_id": "A-1004"})),
        reply("tool_use", tool_use("t6", "escalate_to_human", {"customer_id": "C-501", "reason": "Refund over $500",
              "summary": "Asha Verma wants a full refund for chair A-1002 ($780.00, delivered 2026-12-05): it wobbles."})),
        reply("end_turn", text("The hub was delivered on 2026-12-08. The chair refund needs a colleague: ticket H-001."))]),
    ("Remind me: what have I got back so far, what is open, and when did the chair arrive?", [
        reply("end_turn", text("Refunded: $47.50 for the lamp (R-001). Open: $780.00 for the chair, ticket H-001. The chair arrived on 2026-12-05."))]),
]


def main() -> None:
    mcp_server.backend.reset()
    facts, recap, answer = CaseFacts(), [], ""
    for n, (message, script) in enumerate(TURNS, 1):
        print(f"--- message {n}: {message}")
        run = run_agent(get_client(script), next_request(facts, recap, message), system=SYSTEM, tools=mcp_server.TOOLS,
                        call_tool=call_tool, after_tool=facts.after_tool)
        answer = run.answer
        print(f"    tools: {', '.join(run.calls) or 'none needed'}\n    answer: {answer}")
        recap += [f"customer: {shorten(message)}", f"agent: {shorten(answer)}"]
    print("[2] the facts at the end of the case:")
    print("\n".join("      " + line for line in facts.block().splitlines()[1:-1]))
    print("[3] the recap, with values cut off:")
    print("\n".join("      " + line for line in recap[:4]))

    # Step 5: Compare every id and amount in the last answer with the facts. A value that isn't there was
    # worked out, misremembered or made up: code can catch it before the customer reads it.
    wrong = not_in_facts(answer, facts)
    print(f"[5] ids and amounts not in the facts: {wrong or 'none'}")
    print(f"    all tool output: {facts.raw_size} characters; the facts: {len(facts.block())}")


if __name__ == "__main__":
    main()
