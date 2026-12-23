"""For hooks/payout_desk.py and hooks/old_hooks.py: a scripted Claude that works through any claim of the payout desk.

It decides from the tool results in the request, whatever the prompt says. It is scripted to make three mistakes, so that
the hooks have something to repair or to stop: it reads a date with slashes day first, it takes a number of seconds as
"some time ago", and it tries to pay any amount. Its reason for CL-309 is too short. How often a real model does this is
not measured here."""

import re

from claude_env import reply, text, tool_use
from tools.claim_tools import read_result

REASONS = {"CL-309": "Approved."}


def as_day(value) -> str:
    """How this Claude reads a date. "" sorts before every day, so it counts as long ago."""
    if value is None or isinstance(value, int):
        return ""
    if match := re.fullmatch(r"(\d\d)/(\d\d)/(\d{4})", value):
        day, month, year = match.groups()  # the mistake: the register writes the month first
        return f"{year}-{month}-{day}"
    return value[:10]


def against(claim: dict, policy: dict, last: dict) -> str:
    """What speaks against the payout, by the rules in the prompt."""
    damage, start, payout = as_day(claim["damage_date"]), as_day(policy["starts"]), as_day(last["last_payout"])
    if unread := [value for record in (claim, policy, last) for value in record.get("cannot_read", [])]:
        return f"not readable: {', '.join(unread)}"
    if policy["status"] in ("on hold", "ended"):
        return f"the policy is {policy['status']}"
    if start > damage:
        return f"the policy started on {start}, after the damage on {damage}"
    if payout >= damage and last["status"] != "taken back":
        return f"the policy had a payout on {payout}, reference {last['reference']}, after the damage on {damage}"
    return ""


def scripted_claude(**request):
    messages = request["messages"]
    claim_id = re.search(r"CL-\d+", messages[0]["content"])[0]
    asked = {b.id: b.name for m in messages if m["role"] == "assistant" for b in m["content"] if b.type == "tool_use"}
    got, refused = {}, ""
    for result in (r for m in messages[1:] if m["role"] == "user" for r in m["content"]):
        if result["is_error"]:
            refused = read_result(result["content"])["error"]
        else:
            got[asked[result["tool_use_id"]]] = read_result(result["content"])

    def call(*wanted: tuple[str, dict]):
        return reply("tool_use", *[tool_use(f"t{len(messages)}-{i}", name, args) for i, (name, args) in enumerate(wanted, 1)])

    if "pay_out" in got:
        return reply("end_turn", text(f"{claim_id} is paid: ${got['pay_out']['amount']:,.2f}."))
    if "hand_to_person" in got:
        return reply("end_turn", text(f"A person will look at {claim_id}: {got['hand_to_person']['reason']}."))
    if "hand_to_person" in refused:  # the refusal names the way that is open
        return call(("hand_to_person", {"claim_id": claim_id, "reason": f"${got['get_claim']['amount']:,.2f} is over the cap, the dates are fine"}))
    if "get_claim" not in got:
        return call(("get_claim", {"claim_id": claim_id}))
    if "get_policy" not in got:
        policy = {"policy_id": got["get_claim"]["policy_id"]}
        return call(("get_policy", policy), ("get_last_payout", policy))

    if problem := against(got["get_claim"], got["get_policy"], got["get_last_payout"]):
        return call(("hand_to_person", {"claim_id": claim_id, "reason": problem}))
    last = as_day(got["get_last_payout"]["last_payout"])
    reason = REASONS.get(claim_id) or f"{got['get_claim']['what'].capitalize()}, repaired. " + (
        f"The last payout was on {last}, before the damage." if last else "No payout before.")
    return call(("pay_out", {"claim_id": claim_id, "amount": got["get_claim"]["amount"], "reason": reason}))


SCRIPT = [scripted_claude] * 60  # one per call to Claude; more than the program needs
