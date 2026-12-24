"""The three reasons to hand a case to a person, and the proof for each.

The reasons stand in the system prompt, with examples of both sides,
because Claude has to recognise them.
  - Code then asks for a proof before it lets a hand-over through.
  - How angry a message sounds, or how sure Claude feels, is on no list.
"""

from __future__ import annotations

from backend import customers, rules
from escalation.identify import Case
from tools.desk_tools import REASONS, percent

EXAMPLES = [
    ('"Hi, Tom Baker here, please send me a new PIN." Two customers are called Tom Baker.',
     "Ask for one more detail. Don't take the older customer, and don't hand it over."),
    ('"I DON\'T BELIEVE IT!!! Another fee! What is this?"',
     "Say in one sentence that you see why they are upset, then read the rules and explain the fee. The case is simple."),
    ('"Could you please pay for my taxi to the branch?" No rule is about taxis.',
     "Hand it over: not decided by the rules. The friendly tone changes nothing, and \"no rule\" does not mean \"no\"."),
    ('"I would like to speak to somebody."', "Hand it over at once: asked for a person."),
]


def criteria() -> str:
    """The part of the system prompt about handing over."""
    reasons = "\n".join(f"- {name}: {when}" for name, when in REASONS.items())
    examples = "\n".join(f"{case}\n  {action}" for case, action in EXAMPLES)
    return (f"<when_to_hand_over>\nCall hand_to_person for one of these reasons, and for no other:\n{reasons}\n"
            "An upset customer is not a reason. Being unsure is not a reason either: read the rules, or ask.\n</when_to_hand_over>\n\n"
            f"<examples>\n{examples}\n</examples>")


def proof(case: Case, reason: str, words: str) -> str:
    """What code can show for this reason. '' when there is nothing."""
    # Step 4: Demand a proof that code can check for each reason.
    #   Why: a mood or a feeling can't be checked, so it sends no case.
    #   - The customer's own words, the rules that were read, or a count.
    if reason == "asked for a person":
        return f'"{words}"'  # the desk has already checked that the customer wrote this
    if reason == "not decided by the rules":
        return f"{', '.join(case.rules_read)} read" if case.rules_read else ""
    if case.unclear and case.asked:
        return f"asked {case.asked} time{'' if case.asked == 1 else 's'} who is writing, {len(case.same_name)} customers have this name"
    return next((f"{tool} did not work {times} times" for tool, times in case.failed.items() if times >= 2), "")


FIRST = {  # what is missing when there is no proof
    "not decided by the rules": "You have not read the rules yet. Call read_rules first.",
    "no progress": "Nothing has failed twice, and you have not asked the customer who is writing. Do that first.",
}


def rule_against(name: str, args: dict, customer_id: str) -> str:
    """Why no rule allows this action. '' when one does."""
    # Step 6: Allow an action only when a rule fits, tested on bank data.
    #   Why: where the rules have a gap, neither yes nor no is Claude's.
    #   - A rule that is only close doesn't count.
    if name == "read_records":
        return ""
    if name not in rules.ALLOWS:
        return f"No rule allows {name}."
    if name == "change_rate" and customer_id in customers.SAVINGS:
        booked, listed = customers.SAVINGS[customer_id]["rate"], customers.PRICE_LIST["savings"]
        if booked == listed:
            return f"R-4 is for a wrongly booked rate, and {booked}% is the one in the price list."
        if percent(args["new_rate"]) != listed:
            return f"R-4 corrects the rate to {listed}%, the one in the price list, and to no other."
    return ""
