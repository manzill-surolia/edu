"""4A.02 · Instruction Decomposition and Constraint Design

Problem: A customer asks for a refund on an unused lamp and, in the same message, for
a discount that support can't give. Written as one paragraph, the goal, the order of
work, the scope and the rules for format, length, tone and perspective are easy for
the model to miss, and code has nothing it can check one requirement at a time.

Solution: Write the task as a Spec: the goal, ordered steps (only where order
matters), what is in and out of scope, and four constraints (format, length, tone,
perspective), each with its reason. render() turns the Spec into a prompt, with the
policy, order and request in tags; check() verifies the constraints that code can
check and marks the rest for a human or a judge.

Flow:
  Spec: goal + ordered steps -> scope in and out -> 4 constraints with reasons
  Run:  render() builds the prompt -> Claude drafts the reply -> check() each constraint

Run: pip install anthropic, then set ANTHROPIC_API_KEY (or run `ant auth login`).
"""

# Standard library: re for the format and perspective checks, Callable and dataclass
# to describe a constraint and a spec as plain typed records.
import re
from collections.abc import Callable
from dataclasses import dataclass, field

# The Anthropic SDK: the client that sends messages to Claude.
import anthropic

# The model to call, and a client that reads ANTHROPIC_API_KEY from the environment.
MODEL = "claude-opus-5-5"
client = anthropic.Anthropic()


# One constraint: the rule, the reason the model sees with it, and an optional code test.
@dataclass
class Constraint:
    rule: str
    reason: str  # the "because": it lets the model handle cases the rule misses
    test: Callable[[str], bool] | None = None  # None: code cannot check this one


# INSTRUCTION DECOMPOSITION: one request split into parts that the model can follow
# and that code can check one at a time.
@dataclass
class Spec:
    goal: str
    steps: list[str]  # ORDERED STEPS: only where each step needs the one before
    in_scope: list[str]  # SCOPE: what the reply covers, and what it leaves alone
    out_of_scope: list[str]
    constraints: dict[str, Constraint]  # format, length, tone, perspective
    data: dict[str, str] = field(default_factory=dict)  # rendered as tagged blocks

    # Step 4: turn the parts into one prompt: goal, numbered steps, scope, each rule
    # with its reason, then the data in tags.
    def render(self) -> str:
        steps = "\n".join(f"{n}. {step}" for n, step in enumerate(self.steps, 1))
        # Each rule reads "- Name: rule, because reason."
        rules = "\n".join(f"- {name.capitalize()}: {c.rule}, because {c.reason}."
                          for name, c in self.constraints.items())
        data = "\n\n".join(f"<{tag}>\n{text}\n</{tag}>"  # one tagged block per item
                           for tag, text in self.data.items())
        return (f"{self.goal}\n\n"  # what to produce
                f"Work in this order, because each step uses the one before:\n"
                f"{steps}\n\n"
                f"In scope: {'; '.join(self.in_scope)}.\n"  # scope, both ways
                f"Out of scope: {'; '.join(self.out_of_scope)}.\n\n"
                f"{rules}\n\n{data}")  # the constraints, then the data last

    # Step 6: one line per constraint: pass or FAIL when code can test it, else review.
    def check(self, reply: str) -> list[str]:
        results = []  # one printable line per constraint
        for name, c in self.constraints.items():
            if c.test is None:
                status = "review"  # a human or a judge model checks this one
            else:
                status = "pass" if c.test(reply) else "FAIL"  # code checks this one
            results.append(f"{status:7}{name}: {c.rule}")
        return results


# The data the prompt carries, each later wrapped in its own tag. The policy has the
# return window and says that support can't give discounts.
POLICY = """\
- Unused items can be returned within 30 days of delivery for a full refund.
- Items damaged in delivery are refunded in full, shipping included.
- Refunds go to the original payment method within 5 business days.
- Support agents cannot give discounts or credit; the billing team decides those."""

# The order record: delivered 19 days before the request, unused and boxed.
ORDER = """\
Order A-1002: desk lamp SKU-7, 49.00 EUR, delivered 2026-09-12.
Request received 2026-10-01. The customer says the lamp is unused and boxed."""

# The customer's message: a refund (in scope) plus a discount (out of scope).
REQUEST = """Hi, I bought a desk lamp (order A-1002) but I don't need it any more,
it's still in the box. Can I get a refund? And since I'm a loyal customer, could
you add a discount to my next order? Thanks, Sam"""

# The task as a Spec. Each part is a separate field, so it can be rendered and checked.
REFUND_REPLY = Spec(
    # Step 1: the goal, then the ordered steps (each one needs the one before).
    goal="Draft the reply to the customer's refund request below. Respond with the "
    "reply text only, because it is pasted into the ticket as it is.",
    steps=["Find the delivery date and the item's condition in the order record",  # facts
           "Decide from the policy whether the refund is allowed",  # then the decision
           "Write the reply around that decision: the decision first, then what "
           "happens next and when"],  # then the wording
    # Step 2: what the reply covers, and what it leaves to others.
    in_scope=["the refund for order A-1002, under the policy below"],
    out_of_scope=["discounts and credit (say that the billing team decides those)",
                  "other orders", "anything the policy does not cover"],
    # Step 3: four constraints, each a rule, its reason and (where possible) a test.
    constraints={
        # FORMAT: no Markdown markers (headings, bullets, numbered lines, bold).
        "format": Constraint(
            "plain text, no Markdown",  # the rule
            "our ticket system shows raw text, so Markdown symbols appear as typed",
            lambda r: not re.search(r"^\s*([#*-]|\d+\.)\s|\*\*", r, re.M)),
        # LENGTH: a word count is easy for code to check.
        "length": Constraint(
            "120 words or fewer", "customers read these replies on a phone",
            lambda r: len(r.split()) <= 120),
        # TONE has no test: code can't judge warmth, so it is marked for review.
        "tone": Constraint(
            "warm and plain, with no apology unless the shop got something wrong",
            "an apology for a correct decision reads as an admission of a mistake"),
        # PERSPECTIVE: both "we" and "you" must appear somewhere in the reply.
        "perspective": Constraint(
            "write as the support team ('we') to the customer ('you')",
            "the reply goes out under the team's name, not a person's",  # the reason
            lambda r: bool(re.search(r"\b(we|us|our)\b", r, re.I)
                           and re.search(r"\b(you|your)\b", r, re.I))),
    },
    data={"policy": POLICY, "order": ORDER, "request": REQUEST},  # each in its own tag
)

# Render the prompt, get one reply, then check it constraint by constraint.
if __name__ == "__main__":
    prompt = REFUND_REPLY.render()  # Step 4: render() builds the prompt
    print(f"--- rendered prompt ---\n{prompt}\n")
    # Step 5: Claude drafts the reply from the rendered prompt.
    response = client.messages.create(
        model=MODEL, max_tokens=16000,
        messages=[{"role": "user", "content": prompt}],  # the rendered Spec
    )
    # A refusal or cut-off reply would make the checks meaningless, so stop here.
    if response.stop_reason != "end_turn":
        raise RuntimeError(f"stopped early: {response.stop_reason}")
    reply = "".join(b.text for b in response.content if b.type == "text")  # the draft
    print(f"--- reply ---\n{reply}\n\n--- checks ---")
    # Step 6: check() reports pass, FAIL or review for each constraint.
    for line in REFUND_REPLY.check(reply):
        print(line)
