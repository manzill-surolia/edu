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


def proof(case: Case, reason: str, words: str) -> str:
    """What code can show for this reason. '' when there is nothing."""
    # Step 4: Accept only appropriate escalation triggers, each with a proof that code can check.
    #
    #   There are three good reasons to hand a case to a person: customer requests for a human, policy exceptions/gaps (a request the rules don't decide, not just complex cases), and inability to make meaningful progress. Honoring explicit customer requests for human agents immediately means handing over without first attempting investigation: when Elena Marsh writes "Could one of your colleagues call me, please?", her words are enough.
    #
    #   Good practice: hand over at once when the user asks for a person; accept other hand-overs only with a proof code can check: the rules read, or a count of failures.
    #   Bad practice: accepting any reason Claude gives, such as "the customer seems upset": a mood can't be checked, and the wrong cases go to people.
    #
    #   A mood or a feeling can't be checked, so each reason needs its proof: the customer's own words, the rules read in this conversation, or a count. proof(case, reason, words) returns it, or '' so the hand-over is refused.
    # Asked for a person: the proof is the customer's own words, which call_tool() has already found in their messages.
    if reason == "asked for a person":
        return f'"{words}"'
    # Not decided by the rules: the proof is the rules read in this conversation, so a gap is claimed only after a look.
    if reason == "not decided by the rules":
        return f"{', '.join(case.rules_read)} read" if case.rules_read else ""
    # No progress: Claude has asked who is writing and it is still not certain, or the same tool has failed twice.
    if case.unclear and case.asked:
        return f"asked {case.asked} time{'' if case.asked == 1 else 's'} who is writing, {len(case.same_name)} customers have this name"
    return next((f"{tool} did not work {times} times" for tool, times in case.failed.items() if times >= 2), "")


FIRST = {  # what is missing when there is no proof
    "not decided by the rules": "You have not read the rules yet. Call read_rules first.",
    "no progress": "Nothing has failed twice, and you have not asked the customer who is writing. Do that first.",
}


def rule_against(name: str, args: dict, customer_id: str) -> str:
    """Why no rule allows this action. '' when one does."""
    # Step 6: Hand over when policy is ambiguous or silent: allow an action only when a rule fits the bank's data.
    #
    #   Samuel Ortiz asks the bank to match the 3.4% of Hillcrest Bank. Rule R-4 only corrects a rate that the bank booked wrongly, so the rules are silent on competitor price matching. A gap in the rules is neither a yes nor a no, and neither is Claude's to give.
    #
    #   Good practice: when no rule covers a request, have the agent hand over instead of deciding, and check each action against its rule in code before it runs.
    #   Bad practice: letting Claude decide where the policy is silent: it may say yes or no to matching a competitor's rate, and neither is its call to make.
    #
    #   So code tests each action against its rule on the bank's own data, and the desk then tells Claude to hand over as "not decided by the rules": rule_against(name, args, customer_id) returns why no rule allows it, or ''.
    # read_records only reads, so it needs no rule.
    if name == "read_records":
        return ""
    # An action that rules.ALLOWS doesn't list has no rule at all.
    if name not in rules.ALLOWS:
        return f"No rule allows {name}."
    # R-4 fits change_rate only when the booked rate differs from the price list, and only for the listed rate; a rule that is close doesn't count.
    if name == "change_rate" and customer_id in customers.SAVINGS:
        booked, listed = customers.SAVINGS[customer_id]["rate"], customers.PRICE_LIST["savings"]
        if booked == listed:
            return f"R-4 is for a wrongly booked rate, and {booked}% is the one in the price list."
        if percent(args["new_rate"]) != listed:
            return f"R-4 corrects the rate to {listed}%, the one in the price list, and to no other."
    return ""
