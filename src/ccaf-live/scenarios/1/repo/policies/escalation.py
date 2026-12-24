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
    # Step 4: Honor explicit customer requests for human agents immediately, without first attempting investigation.
    #
    #   When a customer writes "I want to talk to a real person about order A-1002", that is their choice to make: looking up the order first, or "let me try one more thing", only keeps them waiting.
    #
    #   Good practice: tell Claude in the prompt to hand over at once when a customer asks for a person, and test that the hand-over is its first action.
    #   Bad practice: no such rule in the prompt: trying to help, Claude may look into the case first, and the customer who asked for a person is kept waiting.
    #
    #   The fix is the first trigger of HAND_OVER, which says to do it at once: criteria() puts it in the system prompt, and main() checks that escalate_to_human is the first call.
    # The trigger tells Claude to hand over before any look-up; main() counts a later hand-over as "handed over, but not at once".
    "The customer asks for a person. Do it at once; don't look into the case first.",

    # Step 5: Escalate when policy is ambiguous or silent on the customer's specific request, or would need an exception.
    #
    #   Our refund policy says nothing about price matching, so when Asha writes that her hub A-1004 is $5 cheaper elsewhere, a yes or a no from the agent would be a rule it made up; a person decides.
    #
    #   Good practice: tell Claude to escalate when the policy is silent or would need an exception, so it doesn't fill the gap with a rule of its own.
    #   Bad practice: no instruction for gaps in the policy: Claude may fill one with a plausible answer, and the customer takes it as a promise from the business.
    #
    #   The fix is the second trigger of HAND_OVER, with the price-matching case among EXAMPLES: criteria() puts both in the system prompt.
    # The trigger covers three cases: the policy says a person decides, it doesn't cover the request, or it would need an exception.
    "The policy says a person must decide, or doesn't cover the request, or would need an exception.",

    # Step 6: Escalate on inability to make meaningful progress: the same step failed twice.
    #
    #   "Stuck" is a number, not a feeling: when the look-up of Asha's chair A-1002 times out twice, a third try only keeps her waiting, and code can count that better than Claude can.
    #
    #   Good practice: count repeated failures in code and tell Claude in the tool result when to stop and escalate, rather than leaving it to judge when it is stuck.
    #   Bad practice: leaving "stuck" to Claude's judgement: it may retry a timed-out look-up again and again while the customer waits.
    #
    #   The fix is the third trigger of HAND_OVER, with StuckCheck(call_tool) counting the failed calls in code and telling Claude when the count is reached.
    # StuckCheck.__call__(name, args) adds a note to the second failed result with the same input: stop retrying and call escalate_to_human.
    "You can't make progress: the same step failed twice.",
]

EXAMPLES = [
    # Step 2: Acknowledge frustration while offering resolution when the issue is within the agent's capability.
    #
    #   "This is RIDICULOUS. My lamp A-1001 came broken" is angry, but a broken lamp delivered two weeks ago is a simple refund; a hand-over would cost the customer a wait and the team a case, so the agent offers the fix.
    #
    #   Good practice: give few-shot examples showing that an angry customer with a simple problem gets the fix, so Claude doesn't take tone alone as a reason to hand over.
    #   Bad practice: treating anger as a reason to hand over: a customer with an easy fix waits for a person, and the team's queue fills with cases the agent could close.
    #
    #   The fix is two few-shot examples in EXAMPLES, an angry customer and an impatient one, each with the action to take: criteria() writes them into the system prompt.
    # Anger with a simple problem: say sorry, verify, check the order and refund.
    ('"This is the worst shop ever, my lamp is broken!"', "say sorry, verify, check the order, refund. The problem is simple."),
    # Impatience: offer the fix now, and escalate at once only if the customer still wants a person.
    ('"This takes forever, can nobody fix this?"', "acknowledge it and offer the fix now. If they still want a person, escalate at once."),

    # Step 3: Ask for additional identifiers when tool results return multiple matches, rather than selecting based on heuristics.
    #
    #   "Hi, I'm Rohan Mehta" fits two customers in our shop; picking one, say the first match, could show or refund a stranger's order, and a person would have to ask the same question anyway.
    #
    #   Good practice: when a tool returns several matches, tell Claude to ask the user for another identifier, such as an email, instead of choosing one.
    #   Bad practice: letting the code or Claude pick the first or likeliest match: a confident guess can open the wrong person's account.
    #
    #   The fix is a few-shot example in EXAMPLES that says to ask for the email and not to pick one: criteria() puts it in the system prompt.
    # The example names the right move, asking for the email on the account, and rules out the heuristic, picking one.
    ('"I\'m Ana Silva" and two customers have that name', "ask for the email on the account. Don't pick one."),

    ('"Another shop sells it cheaper, pay me the difference."', "escalate. The policy says nothing about price matching."),
]


def criteria() -> str:
    # Step 1: Write the rules for knowing when to escalate: explicit escalation criteria with few-shot examples.
    #
    #   The agent handles high-ambiguity requests, and "escalate when it's complex" is only a feeling; a trigger Claude can check (the customer asked, the policy is silent, a step failed twice) is not, and few-shot examples, a few sample messages each with the right action, show both sides of the line.
    #
    #   Good practice: write escalation rules as checks Claude can apply, add a few examples on both sides of the line, and say plainly what is not a reason, such as anger.
    #   Bad practice: a vague rule such as "escalate when it's complex": Claude has to guess, so it hands over upset customers and keeps cases a person should decide.
    #
    #   The fix is a numbered list of the triggers and a list of examples for the system prompt, with anger and feeling unsure ruled out by name: criteria() writes it.
    # rules numbers the three triggers of HAND_OVER, one per line.
    rules = "\n".join(f"{n}. {rule}" for n, rule in enumerate(HAND_OVER, 1))
    # shown writes each of EXAMPLES as message -> action, so Claude sees both sides of the line.
    shown = "\n".join(f"{case} -> {action}" for case, action in EXAMPLES)
    # The text ends with "Anger is not a reason, and neither is feeling unsure", which rules out the two bad signals by name.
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
