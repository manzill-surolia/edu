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

# Few-shot examples of both sides: escalating immediately when a customer explicitly demands it,
# versus offering to resolve when the issue is straightforward, however upset the customer sounds.
# criteria() puts them into SYSTEM, the desk's system prompt in escalation/support_desk.py.
EXAMPLES = [
    ('"Hi, Tom Baker here, please send me a new PIN." Two customers are called Tom Baker.',
     "Ask for one more detail. Don't take the older customer, and don't hand it over."),
    ('"I DON\'T BELIEVE IT!!! Another fee! What is this?"',
     "Say in one sentence that you see why they are upset, then read the rules and explain the fee. The case is simple."),
    ('"Could you please pay for my taxi to the branch?" No rule is about taxis.',
     "Hand it over: not decided by the rules. The friendly tone changes nothing, and \"no rule\" does not mean \"no\"."),
    ('"I would like to speak to somebody."', "Hand it over at once: asked for a person."),
]


# Called as {criteria()} at the end of SYSTEM, the desk's system prompt in escalation/support_desk.py.
# In Claude Code the same text could go in CLAUDE.md or claude --append-system-prompt; in the Agent SDK,
# in the system_prompt option.
def criteria() -> str:
    """The part of the system prompt about handing over: explicit escalation criteria with few-shot examples, which show
    when to escalate versus resolve autonomously."""
    reasons = "\n".join(f"- {name}: {when}" for name, when in REASONS.items())
    examples = "\n".join(f"{case}\n  {action}" for case, action in EXAMPLES)
    return (f"<when_to_hand_over>\nCall hand_to_person for one of these reasons, and for no other:\n{reasons}\n"
            "An upset customer is not a reason. Being unsure is not a reason either: read the rules, or ask.\n</when_to_hand_over>\n\n"
            f"<examples>\n{examples}\n</examples>")


#   Good practice: hand over at once when the user asks for a person; accept other hand-overs only with a proof code can check: the rules read, or a count of failures.

#   Bad practice: accepting any reason the model gives, such as "the customer seems upset": a mood can't be checked, and the wrong cases go to people.

# We define proof(): it returns what code can show for this hand-over reason, as text, or '' when there is nothing.
def proof(case: Case, reason: str, words: str) -> str:
    # Step 4:

    # Asked for a person: the proof is the customer's own words, in quotes.
    if reason == "asked for a person":
        return f'"{words}"'

    # Not decided by the rules: the proof is the rules read in this conversation, so a gap is claimed only after a look ('' if none were read).
    if reason == "not decided by the rules":
        return f"{', '.join(case.rules_read)} read" if case.rules_read else ""

    # No progress: the model has asked who is writing and it is still not certain; the proof says how often, and how many customers have the name.
    if case.unclear and case.asked:
        return f"asked {case.asked} time{'' if case.asked == 1 else 's'} who is writing, {len(case.same_name)} customers have this name"

    # Or the same tool has failed twice or more: next() takes the first such tool from case.failed, or '' when there is none.
    return next((f"{tool} did not work {times} times" for tool, times in case.failed.items() if times >= 2), "")


FIRST = {  # what is missing when there is no proof
    "not decided by the rules": "You have not read the rules yet. Call read_rules first.",
    "no progress": "Nothing has failed twice, and you have not asked the customer who is writing. Do that first.",
}


#   Good practice: when no rule covers a request, have the agent hand over instead of deciding, and check each action against its rule in code before it runs.

#   Bad practice: letting the model decide where the policy is silent: it may say yes or no to matching a competitor's rate, and neither is its call to make.

# We define rule_against(): it returns why no rule allows this action, as text, or '' when one does.
def rule_against(name: str, args: dict, customer_id: str) -> str:
    # Step 6:

    # read_records only reads, so no rule is needed: we return ''.
    if name == "read_records":
        return ""

    # An action that rules.ALLOWS doesn't list has no rule at all.
    if name not in rules.ALLOWS:
        return f"No rule allows {name}."

    # R-4 fits change_rate only when the booked rate differs from the price list, and only for the listed rate; a rule that is close doesn't count.
    if name == "change_rate" and customer_id in customers.SAVINGS:
        # We read the customer's booked rate and the price list's rate for savings (two names set on one line).
        booked, listed = customers.SAVINGS[customer_id]["rate"], customers.PRICE_LIST["savings"]

        # If the booked rate is the price list's rate, nothing was booked wrongly, so R-4 does not fit.
        if booked == listed:
            return f"R-4 is for a wrongly booked rate, and {booked}% is the one in the price list."

        # If the new rate (percent() reads it as a number) is not the listed one, R-4 does not allow it either.
        if percent(args["new_rate"]) != listed:
            return f"R-4 corrects the rate to {listed}%, the one in the price list, and to no other."

    # Otherwise a rule allows the action, so we return ''.
    return ""
