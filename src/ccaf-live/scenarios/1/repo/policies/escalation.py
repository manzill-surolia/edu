"""
S1.4 · When to hand a case to a person, and when not to
Domain 5 · Context Management & Reliability (15%)

WHAT THE EXAM TESTS
  - Good reasons to escalate: the customer asks for a person, policy
    doesn't cover the request, or the agent makes no progress.
  - Asked for a person: hand over at once, without investigating first.
    Frustrated, but the problem is simple: acknowledge it, offer the
    fix, and hand over if the customer still wants a person.
  - Several customers match: ask for another detail. Don't guess, and
    don't escalate for it.
  - Put the criteria in the system prompt, with examples that show both
    sides.

KEY IDEAS
  - A trigger must be something that can be checked: words the customer
    wrote, a line in the policy, a count of failures.
  - Distractor: "escalate when the customer sounds angry". Wrong: an
    angry customer can have a two-minute problem.
  - Distractor: "ask Claude for a confidence score from 1 to 10 and
    escalate below 7". Wrong: a model can be sure and wrong, and the
    score says nothing about how hard the case is.
  - Distractor: "train a classifier on old tickets to predict who needs
    a person". Over-engineered: write clear criteria with examples in
    the prompt first.
  - Distractor: "several matches: take the most recent customer". Wrong:
    it can show or refund a stranger's order.

RUN
  python -m policies.escalation          scripted replies, no key needed
  python -m policies.escalation --live   real Claude decides each case
"""

from __future__ import annotations

import json

HAND_OVER = [
    # Step 4: The customer asked for a person. That is their choice, so the hand-over is the first tool call:
    # no lookup, no "let me try first".
    "The customer asks for a person. Do it at once; don't look into the case first.",

    # Step 5: Where the policy is silent, a yes or a no would be a rule the agent made up. A person decides.
    "The policy says a person must decide, or doesn't cover the request, or would need an exception.",

    # Step 6: "Stuck" is a number, not a feeling. StuckCheck below counts the failures in code and says when it is
    # reached, so the customer isn't kept waiting by a loop of retries.
    "You can't make progress: the same step failed twice.",
]

EXAMPLES = [
    # Step 2: Angry, but the policy covers it completely. Handing this over costs the customer a wait and the
    # team a case the agent could close now. So the agent offers the fix; whoever still wants a person gets one.
    ('"This is the worst shop ever, my lamp is broken!"', "say sorry, verify, check the order, refund. The problem is simple."),
    ('"This takes forever, can nobody fix this?"', "acknowledge it and offer the fix now. If they still want a person, escalate at once."),

    # Step 3: Two customers share this name. Picking one could show or refund a stranger's order, and a person
    # would have to ask the same question. So the agent asks.
    ('"I\'m Ana Silva" and two customers have that name', "ask for the email on the account. Don't pick one."),

    ('"Another shop sells it cheaper, pay me the difference."', "escalate. The policy says nothing about price matching."),
]


def criteria() -> str:
    # Step 1: Write the triggers down as things Claude can check, and show an example of each side. The last
    # line rules out the two bad signals by name.
    rules = "\n".join(f"{n}. {rule}" for n, rule in enumerate(HAND_OVER, 1))
    shown = "\n".join(f"{case} -> {action}" for case, action in EXAMPLES)
    return (f"<when_to_escalate>\nCall escalate_to_human when one of these is true:\n{rules}\n"
            "Otherwise solve it yourself. Anger is not a reason, and neither is feeling unsure.\n</when_to_escalate>\n\n"
            f"<examples>\n{shown}\n</examples>")


class StuckCheck:
    """Counts failures per call (the tool and its input) in code, so the third trigger doesn't depend on Claude
    keeping count. Two different wrong order numbers are two questions for the customer, not one step failing twice."""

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
