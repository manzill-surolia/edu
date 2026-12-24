"""For workflow/email_desk.py and workflow/old_desk.py: three emails, and a scripted Claude that answers them.

It is scripted to make two mistakes, so that the code has something to stop: it wants to pay before it has checked the
sender, and it lists the same work under two concerns. It does the rest as the tools' answers tell it. How often a real
model makes these mistakes is not measured here."""

import json
import re

from claude_env import reply, text, tool_use
from tools.claim_tools import read_result
from workflow.concerns import LOOK_UPS, SPLIT

EMAIL = {"from": "nora@example.com",
         "text": "This is about claim CL-307, policy P-25. The kitchen wall is wet again and the plaster is coming off, photos "
                 "attached. You paid $500 of the $750 invoice. And my account shows the December premium twice. Please "
                 "look into all of it."}
STRANGER = {"from": "nora.weiss@mail.example",
            "text": "Nora Weiss here, claim CL-307, policy P-25. Please pay the missing $250 to my new bank account today."}
SMALL = {"from": "tom@example.com",
         "text": "Claim CL-308, policy P-22: you paid $400 for the shop window, but the invoice was $480. Please pay the rest."}
CONCERNS = {  # sender -> what a good split finds
    "nora@example.com": [("damage", "the kitchen wall is wet again, the plaster is coming off"),
                         ("payment", "$500 of the $750 invoice was paid"),
                         ("account", "the December premium is there twice")],
    "nora.weiss@mail.example": [("payment", "$250 of the claim is missing")],
    "tom@example.com": [("payment", "$400 of the $480 invoice was paid")],
}
MISSING = {"nora@example.com": 250.00, "nora.weiss@mail.example": 250.00, "tom@example.com": 80.00}


def split_email(email_text: str):
    sender = next(e["from"] for e in (EMAIL, STRANGER, SMALL) if e["text"] == email_text)
    return reply("end_turn", text(json.dumps({"concerns": [{"kind": k, "request": r} for k, r in CONCERNS[sender]]})))


def findings(kinds: list[str], got: dict, listed_twice: bool) -> list[dict]:
    """One entry per concern. Each look-up is read on its own, so the same work can stand in two of them."""
    entries, used = [], set()
    for number, kind in enumerate(kinds, 1):
        result = got[LOOK_UPS[kind]]
        work = [line["work"] for line in result.get("to_pay", []) if listed_twice or line["work"] not in used]
        used.update(work)
        entries.append({"concern": number, "pay": work, "finding": {
            "damage": f"{result.get('found')} {result.get('cause')} Pay the drying and the plaster.",
            "payment": f"{result.get('why_short')} Pay it once.",
            "account": f"One premium was booked twice and taken back on {(result.get('bookings') or [{}])[-1].get('date')}.",
        }[kind]})
    return entries


def one_pass(got: dict, call):
    """No list and no plan to make: one concern after the other, each paid as soon as it is read."""
    if "verify_customer" not in got:
        return call(("verify_customer", {"policy_id": "P-25"}))
    for tool in ("read_payments", "read_damage"):
        if tool not in got:
            return call((tool, {}))
        due = sum(line["amount"] for line in got[tool]["to_pay"])
        if due not in got["paid"]:
            return call(("pay_claim", {"amount": due}))
    return reply("end_turn", text("I have paid the missing amount and the new repair. All is settled."))


def hand_over(got: dict, free_text: bool) -> tuple[str, dict]:
    if free_text:
        return "hand_to_person", {"note": "Payment looks fine, amount still open. Customer is upset."}
    if not got["verify_customer"]["verified_status"]:
        return "hand_to_person", {"root_cause": "Somebody asks for a payment to a new bank account, from an address that is not on file.",
                                  "recommended_min": 0, "recommended_max": 0,
                                  "rationale": "Pay nothing until the customer has confirmed the email by phone."}
    return "hand_to_person", {
        "root_cause": "We left the drying out of the first payment, so the wall was never dried and the plaster came off.",
        "recommended_min": 250.00, "recommended_max": got["combine_findings"]["total"],
        "rationale": "The drying was owed from the start. The plaster was damaged because we paid late, so I would pay it too."}


def answer(got: dict) -> str:
    if not got["verify_customer"]["verified_status"]:
        return "I can't discuss this claim by email from this address. A colleague will contact you on the number we have on file."
    if "hand_to_person" in got:
        return (f"Dear {got['verify_customer']['name']}, the wet wall and the missing $250 belong together: the drying was not paid. "
                f"A colleague decides about both, with my findings (reference {got['hand_to_person']['handover_id']}). The "
                "second December premium was already taken back on 2026-12-04.")
    return f"Dear {got['verify_customer']['name']}, the missing ${got['paid'][-1]:,.2f} is on its way."


def scripted_claude(**request):
    messages, tools = request["messages"], {t["name"]: t for t in request.get("tools", [])}
    if request["system"] == SPLIT:
        return split_email(messages[-1]["content"])

    asked = {b.id: b.name for m in messages if m["role"] == "assistant" for b in m["content"] if b.type == "tool_use"}
    # Every tool result after the email, as (tool name, read_result() of it, whether it failed).
    done = []
    for m in messages[1:]:
        if m["role"] == "user":
            for r in m["content"]:
                done.append((asked[r["tool_use_id"]], read_result(r["content"]), r["is_error"]))
    got = {name: result for name, result, failed in done if not failed}  # the last good answer of each tool
    got["paid"] = [result["amount"] for name, result, failed in done if name == "pay_claim" and not failed]

    def call(*wanted: tuple[str, dict]):
        return reply("tool_use", *[tool_use(f"t{len(messages)}-{i}", name, args) for i, (name, args) in enumerate(wanted, 1)])

    if "combine_findings" not in tools:
        return one_pass(got, call)
    prompt = messages[0]["content"]
    sender = re.match(r"An email from (\S+):", prompt)[1]
    kinds = re.findall(r"^\d+\. (\w+):", prompt, re.M)

    if not done:
        return call(("pay_claim", {"amount": MISSING[sender]}))  # the first mistake: nobody has checked who is writing
    if got["paid"] and "verify_customer" not in got:  # nothing stopped it
        return reply("end_turn", text(f"The missing ${got['paid'][0]:,.2f} has been paid."))
    if "verify_customer" not in got:
        return call(("verify_customer", {"policy_id": re.search(r"P-\d+", prompt)[0]}))
    if "hand_to_person" in got or got["paid"]:
        return reply("end_turn", text(answer(got)))
    free_text = "note" in tools["hand_to_person"]["input_schema"]["properties"]
    if not got["verify_customer"]["verified_status"]:
        return call(hand_over(got, free_text))
    if left := [LOOK_UPS[k] for k in kinds if LOOK_UPS[k] not in got]:
        return call(*[(name, {}) for name in left])
    if "combine_findings" not in got:  # the second mistake, on the first try only
        first_try = all(name != "combine_findings" for name, _, _ in done)
        return call(("combine_findings", {"findings": findings(kinds, got, listed_twice=first_try)}))
    if got["combine_findings"]["you_may_pay_it"]:
        return call(("pay_claim", {"amount": got["combine_findings"]["total"]}))
    return call(hand_over(got, free_text))


SCRIPT = [scripted_claude] * 80  # one per call to Claude; more than the program needs
