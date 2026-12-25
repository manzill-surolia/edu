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

# EXAMPLES: few-shot examples of both sides: escalating immediately when a customer explicitly demands it, versus offering to resolve when the issue is straightforward, however upset they sound.
#   [(...), (...), ...]       a list of four pairs, each one a tuple;
#                             criteria() puts them into SYSTEM, the desk's
#                             system prompt in escalation/support_desk.py
#   ('"Hi, ..."', "Ask ...")  first what a customer writes, then what to do
#   "Tom Baker"               two customers fit: ask, don't choose one
#   "Another fee!"            upset but simple: explain, don't hand over
#   "my taxi"                 no rule decides it: hand over, friendly or not
#   "speak to somebody"       asks for a person: hand over at once
#   \'                        an apostrophe inside a text in '...'
EXAMPLES = [
    ('"Hi, Tom Baker here, please send me a new PIN." Two customers are called Tom Baker.',
     "Ask for one more detail. Don't take the older customer, and don't hand it over."),
    ('"I DON\'T BELIEVE IT!!! Another fee! What is this?"',
     "Say in one sentence that you see why they are upset, then read the rules and explain the fee. The case is simple."),
    ('"Could you please pay for my taxi to the branch?" No rule is about taxis.',
     "Hand it over: not decided by the rules. The friendly tone changes nothing, and \"no rule\" does not mean \"no\"."),
    ('"I would like to speak to somebody."', "Hand it over at once: asked for a person."),
]


# criteria(): the prompt's part about handing over: explicit escalation criteria with few-shot examples, which show when to escalate versus resolve autonomously.
#   def criteria()  makes a function with this name; it has no input.
#                   SYSTEM, the desk's system prompt in
#                   escalation/support_desk.py, calls it as {criteria()}
#   -> str          returns one text: the reasons, then the examples. In
#                   Claude Code the same text could go in CLAUDE.md or
#                   claude --append-system-prompt; in the Agent SDK, in
#                   the system_prompt option
def criteria() -> str:
    # The reasons as one text, a line for each: "- no progress: You have asked ...".
    #   REASONS.items()        pairs: a reason's name, and when it is right
    #   for name, when in ...  takes each pair apart into two names
    #   f"- {name}: {when}"    writes one line for the reason
    #   "\n".join(...)         puts a line break between the lines
    reasons = "\n".join(f"- {name}: {when}" for name, when in REASONS.items())

    # The examples as one text: each case, and under it what to do.
    #   for case, action in ...  takes each pair apart into two names
    #   {case}\n                 the case, then a line break
    #   {action}                 the action, two spaces in from the left
    #   "\n".join(...)           puts a line break between the examples
    examples = "\n".join(f"{case}\n  {action}" for case, action in EXAMPLES)

    # We return the whole part: the reasons between one pair of tags, the examples between another.
    #   <when_to_hand_over>         a tag: the reasons start here
    #   {reasons}                   filled with the text made above
    #   "An upset customer ..."     what is no reason: a mood, being unsure
    #   </when_to_hand_over>        the same tag with /: they end here
    #   <examples> ... </examples>  the examples stand between these two
    #   f"..." "..." f"..."         texts in a row make one long text
    return (f"<when_to_hand_over>\nCall hand_to_person for one of these reasons, and for no other:\n{reasons}\n"
            "An upset customer is not a reason. Being unsure is not a reason either: read the rules, or ask.\n</when_to_hand_over>\n\n"
            f"<examples>\n{examples}\n</examples>")


#   Good practice: hand over at once when the user asks for a person; accept other hand-overs only with a proof code can check: the rules read, or a count of failures.

#   Bad practice: accepting any reason the model gives, such as "the customer seems upset": a mood can't be checked, and the wrong cases go to people.

# proof(): finds what code can show for a hand-over reason.
#   def proof(...)  makes a function with this name
#   case: Case      input: what code knows of this conversation
#   reason: str     input: one of the three reasons, "no progress"
#   words: str      input: the customer's words, as the model copied them
#   -> str          returns the proof as a text, or '' when there is none
def proof(case: Case, reason: str, words: str) -> str:
    # Step 4:

    # Asked for a person: the proof is the customer's own words, in quotes.
    if reason == "asked for a person":
        return f'"{words}"'

    # Not decided by the rules: the proof is the rules read in this conversation, so a gap is claimed only after a look.
    #   ', '.join(case.rules_read)  the numbers of the rules read (the keys
    #                               of the dict), as one text: "R-3, R-4"
    #   f"{...} read"               the proof: "R-4 read"
    #   if case.rules_read else ""  '' when no rule was read: no proof
    if reason == "not decided by the rules":
        return f"{', '.join(case.rules_read)} read" if case.rules_read else ""

    # No progress: the model has asked who is writing and it is still not certain; the proof says how often, and how many customers have the name.
    #   case.unclear and case.asked     not certain, and asked once or more
    #   '' if case.asked == 1 else 's'  "1 time", but "2 times"
    #   len(case.same_name)             how many customers have the name: 2
    if case.unclear and case.asked:
        return f"asked {case.asked} time{'' if case.asked == 1 else 's'} who is writing, {len(case.same_name)} customers have this name"

    # Or the same tool has failed twice or more: next() takes the first such tool from case.failed, or '' when there is none.
    #   case.failed.items()     pairs: a tool, and how often it failed
    #   for tool, times in ...  takes each pair apart into two names
    #   if times >= 2           keeps a tool that failed twice or more
    #   f"{tool} did not ..."   "change_phone did not work 2 times"
    #   next(..., "")           the first such text, or "" if there is none
    return next((f"{tool} did not work {times} times" for tool, times in case.failed.items() if times >= 2), "")


FIRST = {  # what is missing when there is no proof
    "not decided by the rules": "You have not read the rules yet. Call read_rules first.",
    "no progress": "Nothing has failed twice, and you have not asked the customer who is writing. Do that first.",
}


#   Good practice: when no rule covers a request, have the agent hand over instead of deciding, and check each action against its rule in code before it runs.

#   Bad practice: letting the model decide where the policy is silent: it may say yes or no to matching a competitor's rate, and neither is its call to make.

# rule_against(): says why no rule allows an action.
#   def rule_against(...)  makes a function with this name
#   name: str              input: the tool's name, "change_rate"
#   args: dict             input: the tool's inputs, {"new_rate": "3.4%"}
#   customer_id: str       input: the customer's number, "C-2788"
#   -> str                 returns the reason as a text, or '' when a rule
#                          allows the action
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
        # We read the customer's booked rate and the price list's rate for savings.
        #   booked, listed = A, B            fills two names, in this order
        #   customers.SAVINGS[customer_id]   the customer's savings account
        #   ["rate"]                         its booked rate, a number: 2.1
        #   customers.PRICE_LIST["savings"]  the price list's rate: 2.1
        booked, listed = customers.SAVINGS[customer_id]["rate"], customers.PRICE_LIST["savings"]

        # If the booked rate is the price list's rate, nothing was booked wrongly, so R-4 does not fit.
        if booked == listed:
            return f"R-4 is for a wrongly booked rate, and {booked}% is the one in the price list."

        # If the new rate (percent() reads it as a number) is not the listed one, R-4 does not allow it either.
        if percent(args["new_rate"]) != listed:
            return f"R-4 corrects the rate to {listed}%, the one in the price list, and to no other."

    # Otherwise a rule allows the action, so we return ''.
    return ""
