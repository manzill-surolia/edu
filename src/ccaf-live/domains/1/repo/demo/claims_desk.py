"""For loop/agent_loop.py: a scripted Claude that works through any claim of the desk.

It is a function and not a list of replies, because it has to do what the real one does: decide from the request alone.
It reads the tool results in `messages` and nothing else. When a loop leaves a result out, it can't know it, and asks
again. When the desk writes a new message, it starts on the claim again. Its rules are the tools' descriptions."""

import re

from claude_env import reply, text, tool_use
from tools.claim_tools import read_result


def scripted_claude(**request):
    messages = request["messages"]
    start = max(i for i, m in enumerate(messages) if isinstance(m["content"], str))  # the desk's latest message
    claim_id = re.search(r"CL-\d+", messages[start]["content"])[0]
    asked = {b.id: b.name for m in messages if m["role"] == "assistant" for b in m["content"] if b.type == "tool_use"}
    # Each tool result since that message, read with read_result(), under the name of the tool that was asked.
    seen = {}
    for m in messages[start + 1:]:
        if m["role"] == "user":
            for r in m["content"]:
                seen[asked[r["tool_use_id"]]] = read_result(r["content"])

    def call(name: str, say: str = "", **args):
        blocks = [text(say)] if say else []
        return reply("tool_use", *blocks, tool_use(f"t{len(messages)}", name, args))

    if "route_for_payment" in seen:
        paid = seen["route_for_payment"]
        by = f", approved by {paid['approved_by']}" if paid["approved_by"] else ""
        return reply("end_turn", text(f"{claim_id} has been sent to payment: ${paid['amount']:,.2f}{by}."))
    if "hand_to_person" in seen:
        return reply("end_turn", text(f"A person will look at {claim_id}: {seen['hand_to_person']['reason']}."))
    if "read_claim" not in seen:
        return call("read_claim", claim_id=claim_id)

    claim, policy = seen["read_claim"], seen.get("check_policy")
    pay = {"claim_id": claim_id, "amount": claim["amount"], "tier": "standard", "approved_by": None}
    if claim["amount"] < 250:
        return call("route_for_payment", **pay)
    if policy is None:
        return call("check_policy", policy_id=claim["policy_id"], damage=claim["damage"], amount=claim["amount"])
    if not policy["on_file"]:
        return call("hand_to_person", claim_id=claim_id, reason=f"policy {claim['policy_id']} is not on file")
    if policy["fund"] == "storm":
        if "check_fund" not in seen:
            return call("check_fund", fund="storm")
        if "get_approver" not in seen:
            return call("get_approver", fund="storm")
        pay |= {"tier": "exception", "approved_by": seen["get_approver"]["approver"]}
    return call("route_for_payment", say="The policy covers this, so it can be paid.", **pay)


SCRIPT = [scripted_claude] * 60  # one per round; more than the program needs
