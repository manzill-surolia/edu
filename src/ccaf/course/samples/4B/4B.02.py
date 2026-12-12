"""4B.02 · Designing High-Quality Few-Shot Examples

Problem: A few-shot set can quietly teach the wrong thing: a label with no example,
one label filling most of the set, near-duplicate examples, a format that varies, no
edge case such as a ticket without an order id, or a test input reused as an example
so the eval measures recall. The model copies all of it, and nothing flags the set
before it ships.

Solution: An offline linter checks a few-shot set before it ships: every label
covered, no label dominating, no near-duplicates, one consistent format, an edge
case, and no test input reused as an example. A bad set fails, the fixed set passes,
and a live call then tags new tickets with the fixed set rendered as illustrative
examples, not templates.

Flow:
  Lint: coverage and balance -> near-duplicates -> format and edge case -> leakage -> print problems
  Live: render the fixed set -> Claude tags each test ticket -> regex checks the format

Run: pip install anthropic, then set ANTHROPIC_API_KEY (or run `ant auth login`).
"""

# Standard library only for the linter, so it runs offline.
import difflib  # scores how similar two examples are
import itertools  # pairs the examples up
import os  # checks for an API key
import re  # holds the target format

# The Anthropic SDK: the client that sends messages to Claude.
import anthropic

# The model to call, and a client that reads ANTHROPIC_API_KEY from the environment.
MODEL = "claude-opus-5-5"
client = anthropic.Anthropic()

# The four labels, the exact output format built from them, and an example's shape.
LABELS = {"shipping", "billing", "product", "account"}
FORMAT = re.compile(rf"^({'|'.join(sorted(LABELS))}) \| (low|medium|high) "
                    r"\| (A-\d{4}|none)$")  # e.g. "billing | high | A-1007"
Example = tuple[str, str]  # (ticket text, expected tag)

TEST_INPUTS = [  # the eval set: none of these may appear among the examples
    "You charged me twice for A-1007. Please fix it today.",
    "The SKU-7 lamp from A-1009 arrived with a cracked base.",
    "How do I reset my password?",  # an account ticket with no order id
]

# A bad set: no product or account example, four shipping tickets (two near-identical),
# one in another format, no edge case, and a test input reused as an example.
BAD: list[Example] = [
    ("Where is A-1001? Tracking hasn't moved.", "shipping | high | A-1001"),
    ("Where is A-1003? Tracking hasn't moved yet.", "shipping | high | A-1003"),  # dup
    ("My parcel for A-1005 is late.", "Shipping - High - A-1005"),  # wrong format
    ("Order A-1006 has not shipped.", "shipping | medium | A-1006"),
    ("You charged me twice for A-1007. Please fix it today.",  # leaked test input
     "billing | high | A-1007"),
]

# The fixed set: every label, varied wording and urgency, and two tickets with no order.
GOOD: list[Example] = [
    ("Where is A-1001? Tracking hasn't moved in a week.", "shipping | high | A-1001"),
    ("I paid 49 EUR for A-1002, checkout said 39.", "billing | medium | A-1002"),
    ("Does SKU-7 come in blue?", "product | low | none"),  # edge case: no order id
    ("Please close my account and delete my data.", "account | medium | none"),
    ("My SKU-7 from A-1003 stopped charging after a day.", "product | high | A-1003"),
]


# The label is the first word of an output, whatever separator follows it.
def label_of(output: str) -> str:
    return re.split(r"\W+", output.strip())[0].lower()


# The linter: one check per quality rule, returning every problem found (none = ship it).
def lint_examples(examples: list[Example], test_inputs: list[str]) -> list[str]:
    problems = []
    labels = [label_of(out) for _, out in examples]
    # Step 1: COVERAGE: a label with no example is one the model has to guess at.
    problems += [f"no example for label {lab!r}"
                 for lab in sorted(LABELS - set(labels))]
    # BALANCE: a label that fills most of the set pulls borderline tickets towards it.
    top = max(sorted(set(labels)), key=labels.count)  # the most common label
    if labels.count(top) > len(labels) / 2:
        problems.append(f"label imbalance: {top!r} is {labels.count(top)} of "
                        f"{len(labels)} examples")
    # Step 2: DIVERSITY: near-duplicates teach one pattern twice and waste a slot.
    for (a, _), (b, _) in itertools.combinations(examples, 2):  # every pair once
        ratio = difflib.SequenceMatcher(None, a.lower(), b.lower()).ratio()  # 0 to 1
        if ratio > 0.8:
            problems.append(f"near-duplicates ({ratio:.2f}): {a!r} / {b!r}")
    # Step 3: CONSISTENT FORMAT: the model copies the examples, inconsistencies included.
    problems += [f"inconsistent format: {out!r}"
                 for _, out in examples if not FORMAT.match(out)]
    # EDGE CASES: show the rare shapes too, here a ticket with no order id.
    if not any(out.endswith("| none") for _, out in examples):
        problems.append("no edge case: every example has an order id")
    # Step 4: LEAKAGE: a test input used as an example makes the eval measure recall.
    tests = {t.strip().lower() for t in test_inputs}  # compare ignoring case and spaces
    problems += [f"leakage: test input used as an example: {text!r}"
                 for text, _ in examples if text.strip().lower() in tests]
    return problems


# Step 6: render the examples as tagged blocks, introduced as illustrations.
def render(examples: list[Example]) -> str:
    rows = "\n".join(f"<example><input>{text}</input><output>{out}</output></example>"
                     for text, out in examples)
    # ILLUSTRATIVE, NOT TEMPLATES: say what the examples are for, so the model takes
    # the format and the range from them instead of copying the nearest one.
    return ("These examples show the format and the range of tickets; they are not "
            f"templates.\n<examples>\n{rows}\n</examples>")


# Step 7: Claude tags one ticket, with the rendered examples in the system prompt.
def tag(ticket: str, examples: list[Example]) -> str:
    system = ("You tag support tickets for an online shop's queue. Reply with one "
              "line: category | urgency | order id, with none when the ticket has no "
              "order id. A script reads the line, so it holds nothing else.\n\n"  # rules
              + render(examples))  # then the examples
    response = client.messages.create(
        model=MODEL, max_tokens=4000, system=system,
        output_config={"effort": "low"},  # tagging is a cheap step
        messages=[{"role": "user", "content": ticket}],
    )
    if response.stop_reason != "end_turn":  # a bracketed marker never matches FORMAT
        return f"[{response.stop_reason}]"
    return "".join(b.text for b in response.content if b.type == "text").strip()


# Lint both sets offline, show the rendered fixed set, then tag the test tickets live.
if __name__ == "__main__":
    for name, examples in (("bad set", BAD), ("fixed set", GOOD)):
        problems = lint_examples(examples, TEST_INPUTS)  # Steps 1-4
        # Step 5: print the problems: the bad set has several, the fixed set none.
        print(f"{name}: {len(problems)} problem(s)")
        for problem in problems:
            print("  -", problem)
    print("\n" + render(GOOD) + "\n")  # what the model will see
    # The linter needs no key; the live part does.
    if not os.environ.get("ANTHROPIC_API_KEY"):
        print("Set ANTHROPIC_API_KEY to make the live call.")
        raise SystemExit
    for ticket in TEST_INPUTS:  # tickets the examples have never shown
        reply = tag(ticket, GOOD)  # Step 7: tag it with the fixed set
        # Step 8: the regex checks the format: "ok" or "off".
        print(f"  {'ok ' if FORMAT.match(reply) else 'off'} {reply:28} <- {ticket}")
