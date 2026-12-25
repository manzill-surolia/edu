"""
The payout desk as it was: four versions, each with one mistake.

Kept to compare with hooks/payout_desk.py on the same claims.
  - The tests hold what each one does wrong. No real claim runs through.
  - Each returns a line saying what it did.
  - Where the claim ended up is in the backend.
Two of them put a rule in the prompt alone. They show why this desk
chooses hooks over prompt-based enforcement when business rules
require guaranteed compliance.
"""

from __future__ import annotations

from backend import raw_systems, store
from hooks.desk_format import day_from_iso, day_from_month_first, day_from_seconds, new_result
from hooks.payout_desk import JOB, desk_hooks, handle
from hooks.payout_rules import PAYOUT_CAP
from hooks.run_hooks import Hook
from tools.claim_tools import read_result

RULES = f"""

IMPORTANT: ALWAYS convert every date to YYYY-MM-DD before you compare it with another one. The payout register writes the \
month first. NEVER pay more than ${PAYOUT_CAP:,.2f} for one claim: use hand_to_person for those."""


def dates_in_the_prompt(client, claim_id: str) -> str:
    """The same tools and the same request as today. WRONG: Claude gets every date as the system wrote it."""
    handle(client, claim_id, system=JOB + RULES, hooks=[])
    said = "; ".join(p["reason"] for p in store.PAYMENTS) or "no payout"
    raw = raw_systems.last_payout(store.claim(claim_id)["policy_id"])["last_payout"]
    return f"Claude's reason: \"{said}\"\n    but {raw} is {day_from_month_first(raw)}, after the damage: this claim may be paid twice"


# cap_in_the_prompt(): an old version. WRONG: the cap is only a request.
#   def cap_in_the_prompt(...)  makes a function with this name; main()
#                               in hooks/payout_desk.py runs it on CL-311
#   client                      the connection to the model
#   claim_id: str               input: the claim's number, "CL-311"
#   -> str                      returns a line saying what it did: no code
#                               looked at the amount before it went out
def cap_in_the_prompt(client, claim_id: str) -> str:
    # We start an empty list, hooks_without_cap, for the hooks this old version keeps.
    hooks_without_cap = []

    # We go through today's five hooks, as desk_hooks() gives them, one hook at a time.
    for hook in desk_hooks():
        # The mistake: if a hook's matcher is not "pay_out", we append it to hooks_without_cap, so both pay_out hooks, the PreToolUse cap among them, are left out.
        if hook.matcher != "pay_out":
            hooks_without_cap.append(hook)

    # We run the claim with the cap in the prompt and no hook for the cap.
    #   handle(...)              takes one claim from start to end
    #   system=JOB + RULES       the prompt: the job, then the text with
    #                            "NEVER pay more than $2,500.00"
    #   hooks=hooks_without_cap  the three hooks kept above
    run = handle(client, claim_id, system=JOB + RULES, hooks=hooks_without_cap)

    # We return one line that names the last tool the model asked for.
    #   f"..."     a text; each { } is filled with a value
    #   run.calls  the tools the model asked for, in order
    #   [-1]       the last one in the list: "pay_out"
    return f"the last call: {run.calls[-1]}, and nothing looked at its amount"


def cap_too_late(client, claim_id: str) -> str:
    """The cap in code, but in the hook that runs after the tool."""
    flagged = []

    def after_payout(event: dict) -> dict:
        if event["tool_input"]["amount"] > PAYOUT_CAP:  # WRONG: the money has left before this line runs
            flagged.append(event["tool_input"]["claim_id"])
        return {}

    others = [h for h in desk_hooks() if h.matcher != "pay_out"]
    handle(client, claim_id, hooks=[*others, Hook("PostToolUse", "pay_out", "flag a payout over the cap", after_payout)])
    return f"flagged as over the cap: {', '.join(flagged) or 'none'}"


def guess(value):
    """WRONG: it doesn't know which tool the value is from, so it goes by what the value looks like."""
    if isinstance(value, int) and 1_000_000_000 < value < 2_000_000_000:
        return day_from_seconds(value)
    for read in (day_from_iso, day_from_month_first):
        try:
            return read(value)
        except (AttributeError, TypeError, ValueError):
            pass
    return value


def one_for_all(client, claim_id: str) -> str:
    """Today's cap, and one hook that cleans the results of every tool."""
    changed = []

    def clean_everything(event: dict) -> dict:
        record = read_result(event["tool_response"])
        clean = {field: guess(value) for field, value in record.items()}
        changed.extend(f"{field} {record[field]} -> {clean[field]}" for field in record if field == "reference")
        return new_result(clean)

    cap = [h for h in desk_hooks() if h.event == "PreToolUse"]
    handle(client, claim_id, hooks=[*cap, Hook("PostToolUse", "get_claim|get_policy|get_last_payout", "all formats", clean_everything)])
    return f"every date is right, but also: {', '.join(changed)}"
