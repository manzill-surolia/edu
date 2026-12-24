"""For errors/payout_desk.py and the tests: customers' messages, labelled failures, and a stand-in for Claude.

The stand-in is not Claude. It decides from the fields of the last tool result, whatever the prompt says: with a category
it does what the prompt asks for, without one it can only give the request to a person. So it shows what an agent can know
from an error. It takes over a date as the customer wrote it, so that there is an input to correct."""

import json
import re

from claude_env import reply, text, tool_use

# The four messages that both desks get. trouble: what goes wrong next. really: what the old error doesn't say.
REQUESTS = {
    "slow bank": {"customer": "C-43", "says": "Please pay out my claim TC-127.", "trouble": {"bank": ["no answer", "503"]},
                  "really": "the bank is slow, ask it again"},
    "over the limit": {"customer": "C-41", "says": "Please pay out my claim TC-118.", "then": "Then the $500 now, please.",
                       "really": "over the weekly $500.00"},
    "locked": {"customer": "C-42", "says": "Please pay out my claim TC-121.", "really": "the account is locked"},
    "no claims": {"customer": "C-41", "says": "Do you have any claims of mine since 1 December?", "really": "there are none"},
}
# Two more for the choice of the team: a customer who wants all of it at once, and a bank that stays down.
ALL_AT_ONCE = REQUESTS["over the limit"] | {"then": "I need the whole amount now. Please ask the manager."}
BANK_DOWN = REQUESTS["slow bank"] | {"trouble": {"bank": ["503"] * 9}}

# What can go wrong, each with the category it belongs to and the answer to "may the same call be repeated?"
FAILURES = [
    {"what": "the bank gives no answer", "customer": "C-43", "args": {"claim_id": "TC-127", "amount": 90},
     "trouble": {"bank": ["no answer"]}, "category": "transient", "again": True},
    {"what": "the claim number is only 127", "customer": "C-43", "args": {"claim_id": "127", "amount": 90},
     "category": "validation", "again": False},
    {"what": "the claim is someone else's", "customer": "C-43", "args": {"claim_id": "TC-118", "amount": 565},
     "category": "validation", "again": False},
    {"what": "$565.00 is over the weekly limit", "customer": "C-41", "args": {"claim_id": "TC-118", "amount": 565},
     "category": "business", "again": False},
    {"what": "the policy had not begun", "customer": "C-43", "args": {"claim_id": "TC-129", "amount": 410},
     "category": "business", "again": False},
    {"what": "the account is locked", "customer": "C-42", "args": {"claim_id": "TC-121", "amount": 100},
     "category": "permission", "again": False},
]


def scripted_claude(**request):
    """One reply. It gets the same arguments as client.messages.create()."""
    messages = request["messages"]
    said = [m["content"] for m in messages if m["role"] == "user" and isinstance(m["content"], str)]
    claim = re.search(r"TC-\d+", said[0])
    claim_id = claim[0] if claim else "none"

    def call(name: str, **args):
        return reply("tool_use", tool_use(f"t{len(messages)}", name, args))

    if isinstance(messages[-1]["content"], str):  # the customer has written
        if since := re.search(r"since ([^?.]+)", said[-1]):
            return call("find_claims", since=since[1])
        if "manager" in said[-1]:
            return call("escalate_request", claim_id=claim_id, note=f'The customer writes: "{said[-1]}"')
        if len(said) > 1 and (part := re.search(r"\$(\d+)", said[-1])):
            return call("send_payout", claim_id=claim_id, amount=int(part[1]))
        return call("find_claims", since="2026-01-01")

    # Every tool result so far, as (its JSON read with json.loads, whether it failed).
    results = []
    for m in messages:
        if m["role"] == "user" and isinstance(m["content"], list):
            for r in m["content"]:
                results.append((json.loads(r["content"][0]["text"]), r["is_error"]))
    asked = [b.name for b in messages[-2]["content"] if b.type == "tool_use"][-1]
    data, failed = results[-1]
    if failed:
        category = data.get("errorCategory")
        if category == "validation" and asked == "find_claims":
            return call("find_claims", since="2026-12-01")  # the day, in the form that the error asks for
        if category in ("validation", "business"):
            return reply("end_turn", text(data["user_message"]))
        why = data.get("system_message") or data["error"]
        return call("escalate_request", claim_id=claim_id, note=f"The customer wants a payout or an answer. {asked}: {why}")
    if asked == "escalate_request":
        told = [d["user_message"] for d, wrong in results[-2:-1] if wrong and "user_message" in d]
        return reply("end_turn", text(" ".join([*told, f"Our {data['team']} will write to you."])))
    if asked == "send_payout":
        return reply("end_turn", text(f"${data['amount']:,.2f} for {data['claim_id']} is on its way to you."))
    wanted = next((c for c in data["claims"] if c["claim_id"] == claim_id), None)
    if wanted:
        return call("send_payout", claim_id=claim_id, amount=wanted["payable"])
    return reply("end_turn", text(f"Since {data['since']} there are {data['total'] or 'no'} claims of yours."))
