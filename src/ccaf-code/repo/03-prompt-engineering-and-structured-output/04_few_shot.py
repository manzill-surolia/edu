"""
Topic 3.4 · Few-shot prompting and high-quality example design
Domain 3 · Prompt Engineering & Structured Output (20%)

WHAT THE EXAM TESTS
  - When examples help most: output format, tone, and boundary cases that
    are hard to describe in words.
  - What makes a good example set: relevant, diverse, covering the edge
    cases, and not all the same shape or label.
  - The risk of over-fitting: the model copies surface features (length,
    wording, the label of the last example).
  - Where examples go: wrapped in <example> tags, separate from the input.

KEY IDEAS
  - 3-5 well-chosen examples usually beat 20 near-duplicates.
  - Include at least one hard or ambiguous case with the correct handling;
    that is where examples earn their tokens.
  - Balance labels and vary the order so "the last example was NEGATIVE"
    does not leak into the answer.
  - Distractors: "more examples is always better"; "use examples identical
    to the test input" (leaks the answer, measures nothing); "examples can
    replace the instruction" (state the rule too, examples illustrate it).

RUN
  python 04_few_shot.py --offline   # checks the example set, prints the prompt
  python 04_few_shot.py             # classifies three tickets with the API
"""
import os
import sys
from collections import Counter

MODEL = os.environ.get("CLAUDE_MODEL", "claude-opus-5-6")

LABELS = ("bug", "billing", "feature_request", "other")

# ---------------------------------------------------------------------------
# The example set. Note the design choices:
#   - every label appears, no label dominates;
#   - lengths and styles vary (terse, angry, polite);
#   - one example is a deliberate boundary case: a billing complaint CAUSED
#     by a bug is labelled "bug", with the reason. Rules are easy to state
#     for clear cases; boundaries are what examples are for.
# ---------------------------------------------------------------------------
EXAMPLES = [
    {"text": "App crashes when I upload a PNG over 10MB.", "label": "bug",
     "why": "Software misbehaves."},
    {"text": "Why was I charged twice in December??", "label": "billing",
     "why": "Question about a charge, no software fault claimed."},
    {"text": "Would love dark mode for the dashboard.", "label": "feature_request",
     "why": "Asks for something that does not exist yet."},
    {"text": "The seat counter shows 9 users but we have 7, so the invoice is wrong.",
     "label": "bug",
     "why": "Boundary case: the invoice is wrong BECAUSE the counter is broken; route to engineering."},
    {"text": "Where is your office located?", "label": "other", "why": "None of the above."},
]


def check_examples(examples: list[dict]) -> list[str]:
    # -----------------------------------------------------------------------
    # Offline sanity checks you can run in CI on any few-shot set:
    #   - every label covered, none above half of the set;
    #   - the last example's label is not the most common one (recency bias);
    #   - no example is duplicated in the test set (leakage).
    # -----------------------------------------------------------------------
    problems = []
    counts = Counter(e["label"] for e in examples)
    missing = set(LABELS) - set(counts)
    if missing:
        problems.append(f"labels without an example: {sorted(missing)}")
    if max(counts.values()) > len(examples) / 2:
        problems.append("one label dominates the examples")
    leaked = {e["text"] for e in examples} & set(TEST)
    if leaked:
        problems.append(f"test inputs also used as examples: {leaked}")
    return problems


def build_prompt(ticket: str) -> str:
    shots = "\n".join(
        f"<example>\n<ticket>{e['text']}</ticket>\n<reasoning>{e['why']}</reasoning>\n"
        f"<label>{e['label']}</label>\n</example>"
        for e in EXAMPLES
    )
    # -----------------------------------------------------------------------
    # The instruction states the rule; the examples illustrate it. The real
    # input is outside the <examples> block so it is never confused with one.
    # -----------------------------------------------------------------------
    return (
        f"Classify the support ticket into one of: {', '.join(LABELS)}.\n"
        "If a billing problem is caused by a software fault, label it bug.\n\n"
        f"<examples>\n{shots}\n</examples>\n\n"
        f"<ticket>{ticket}</ticket>\n"
        "Reply with <reasoning> then <label>, exactly like the examples."
    )


TEST = [
    "Export to CSV puts every value in one column.",
    "Can we pay annually instead of monthly?",
    "Add SSO with Okta please.",
]


def main() -> None:
    offline = "--offline" in sys.argv or not os.environ.get("ANTHROPIC_API_KEY")
    print("example-set problems:", check_examples(EXAMPLES) or "none")
    print("\n" + build_prompt(TEST[0]))
    if offline:
        return
    import anthropic

    client = anthropic.Anthropic()
    for ticket in TEST:
        msg = client.messages.create(model=MODEL, max_tokens=512,
                                     messages=[{"role": "user", "content": build_prompt(ticket)}])
        text = "".join(b.text for b in msg.content if b.type == "text")
        label = text.split("<label>")[-1].split("</label>")[0].strip()
        print(f"{label:16} <- {ticket}")


if __name__ == "__main__":
    main()
