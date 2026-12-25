"""
When to hand a case to a person, and when not to.

criteria() writes the triggers and examples for the system prompt.
  - StuckCheck counts failed calls in code, for the "stuck" trigger.
  - The run tries one customer message for each of steps 2 to 6.

Run:
  python -m policies.escalation          scripted replies, no key needed
  python -m policies.escalation --live   real Claude decides each case
"""

from __future__ import annotations

import json

HAND_OVER = [

    #   Good practice: tell the model in the prompt to hand over at once when a customer asks for a person, and test that the hand-over is its first action.

    #   Bad practice: no such rule in the prompt: trying to help, the model may look into the case first, and the customer who asked for a person is kept waiting.

    # Step 4:

    "The customer asks for a person. Do it at once; don't look into the case first.",

    #   Good practice: tell the model to escalate when the policy is silent or would need an exception, so it doesn't fill the gap with a rule of its own.

    #   Bad practice: no instruction for gaps in the policy: the model may fill one with a plausible answer, and the customer takes it as a promise from the business.

    # Step 5:

    "The policy says a person must decide, or doesn't cover the request, or would need an exception.",

    #   Good practice: count repeated failures in code and tell the model in the tool result when to stop and escalate, rather than leaving it to judge when it is stuck.

    #   Bad practice: leaving "stuck" to the model's judgement: it may retry a timed-out look-up again and again while the customer waits.

    # Step 6:

    "You can't make progress: the same step failed twice.",
]

# EXAMPLES holds few-shot pairs (cases shown in the prompt) of (message, action): anger gets the fix, impatience the fix now (a person if still asked), a shared name a question, a policy gap a person.
EXAMPLES = [

    #   Good practice: give few-shot examples showing that an angry customer with a simple problem gets the fix, so the model doesn't take tone alone as a reason to hand over.

    #   Bad practice: treating anger as a reason to hand over: a customer with an easy fix waits for a person, and the team's queue fills with cases the agent could close.

    # Step 2:

    ('"This is the worst shop ever, my lamp is broken!"', "say sorry, verify, check the order, refund. The problem is simple."),
    ('"This takes forever, can nobody fix this?"', "acknowledge it and offer the fix now. If they still want a person, escalate at once."),

    #   Good practice: when a tool returns several matches, tell the model to ask the user for another identifier, such as an email, instead of choosing one.

    #   Bad practice: letting the code or the model pick the first or likeliest match: a confident guess can open the wrong person's account.

    # Step 3:

    ('"I\'m Ana Silva" and two customers have that name', "ask for the email on the account. Don't pick one."),

    ('"Another shop sells it cheaper, pay me the difference."', "escalate. The policy says nothing about price matching."),
]


#   Good practice: write escalation rules as checks the model can apply, add a few examples on both sides of the line, and say plainly what is not a reason, such as anger.

#   Bad practice: a vague rule such as "escalate when it's complex": the model has to guess, so it hands over upset customers and keeps cases a person should decide.

# criteria(): writes the hand-over rules and the examples as one text for the system prompt.
#   def criteria()  makes a function with this name; agent/prompts.py
#                   puts what it returns into SYSTEM
#   -> str          returns the text: "<when_to_escalate>\nCall ..."
def criteria() -> str:
    # Step 1:

    # We number the rules of HAND_OVER from 1 and put each on its own line.
    #   enumerate(HAND_OVER, 1)  each rule with its number, from 1
    #   f"{n}. {rule}" for ...   one line per rule: "1. The customer ..."
    #   "\n".join(...)           the lines one under another
    rules = "\n".join(f"{n}. {rule}" for n, rule in enumerate(HAND_OVER, 1))

    # shown writes each of EXAMPLES as message -> action, so the model sees cases on both sides of the line.
    #   for case, action in EXAMPLES  fills two names from each pair
    #   f"{case} -> {action}"         one line: the message, then the action
    #   "\n".join(...)                the lines one under another
    shown = "\n".join(f"{case} -> {action}" for case, action in EXAMPLES)

    # We return the rules and the examples, each in its own tag; "Anger is not a reason, and neither is feeling unsure" rules out the two bad signals by name.
    #   f"...{rules}\n"   the rules inside <when_to_escalate>
    #   "Otherwise ..."   what to do when no rule holds
    #   f"...{shown}..."  the examples inside <examples>
    return (f"<when_to_escalate>\nCall escalate_to_human when one of these is true:\n{rules}\n"
            "Otherwise solve it yourself. Anger is not a reason, and neither is feeling unsure.\n</when_to_escalate>\n\n"
            f"<examples>\n{shown}\n</examples>")


class StuckCheck:
    """Counts failures per call (the tool and its input) in code.

    The third trigger then doesn't depend on Claude keeping count.
    Two different wrong order numbers are two questions for the customer,
    not one step failing twice.
    """

    def __init__(self, call_tool):
        self.call_tool, self.failures = call_tool, {}

    def __call__(self, name: str, args: dict) -> dict:
        result = self.call_tool(name, args)
        key = name + json.dumps(args, sort_keys=True)
        self.failures[key] = self.failures.get(key, 0) + 1 if result["isError"] else 0
        if self.failures[key] >= 2:
            note = (f"{name} has now failed {self.failures[key]} times with the same input. "
                    "Stop retrying and call escalate_to_human.")
            result["content"].append({"type": "text", "text": note})
        return result


def main() -> None:
    from agent.loop import run_agent
    from agent.prompts import SYSTEM
    from backend import store
    from claude_env import LIVE, get_client
    from demo.escalation_cases import CASES
    from explain import explained
    from mcp_server.server import TOOLS, call_tool

    say = explained({
        1: "The prompt says when to hand a case to a person. Each trigger can be checked; an angry tone or doubt is not one.",
        2: "Angry, but the policy covers it completely, so the agent should solve it.",
        3: "Two customers have this name. The agent should ask for the email instead of picking one.",
        4: "The customer asks for a person, so the hand-over should be the first call, with no lookup before it.",
        5: "The policy says nothing about price matching. A yes or a no would be a made-up rule, so a person decides.",
        6: "The lookup keeps failing. Code counts the failures and tells Claude when to stop trying and hand over.",
    })

    say(f"[1] {len(HAND_OVER)} triggers in the prompt, with {len(EXAMPLES)} examples")
    right = 0
    for case in CASES:
        store.reset()
        store.OUTAGES.extend(case.outages)
        run = run_agent(get_client(case.script), case.message, system=SYSTEM, tools=TOOLS, call_tool=StuckCheck(call_tool))

        # What happened is read from the backend. The answer's text shows only whether it asks for the email.
        got = ("handed over" if store.ESCALATIONS else "solved" if store.REFUNDS
               else "asked" if run.finished and "mail" in run.answer.lower() else "answered")
        if case.at_once and got == "handed over" and run.calls[0] != "escalate_to_human":
            got = "handed over, but not at once"
        right += got == case.expected
        say(f"[{case.step}] {case.message}\n      tools: {', '.join(run.calls) or 'none'}")
        print(f"      {got} (expected: {case.expected})" + (f": {store.ESCALATIONS[0]['reason']}" if store.ESCALATIONS else ""))
    print(f"{right} of {len(CASES)} as expected" + ("" if LIVE else " (scripted replies: --live tests the prompt itself)"))


if __name__ == "__main__":
    main()
