"""
Topic 5.2 · The lost-in-the-middle effect — evidence and mitigation
Domain 5 · Context Management & Reliability (15%)

WHAT THE EXAM TESTS
  - The evidence: in long contexts, models use information at the start and end more reliably than information
    in the middle. Accuracy plotted against position makes a U-shaped curve (Liu et al., "Lost in the Middle", 2023).
  - Mitigations: put long documents at the top and the question at the bottom; send fewer, more relevant chunks;
    put the most relevant chunk at an edge; ask Claude to quote the relevant passages first; repeat key
    constraints near the end.
  - How to measure it on your own data: a "needle in a haystack" test that moves one fact through every position.

KEY IDEAS
  - Newer models are much better at long-context recall than the 2023 models in the paper, but position effects
    and dilution still show up, especially with many similar-looking documents. Design as if they matter.
  - Anthropic's long-context guidance: put long documents (20K+ tokens) at the top, above the instructions and the
    query. Putting the query at the end can improve answer quality noticeably.
  - Distractor: "a bigger context window fixes it". No. A bigger window lets you put in more middle to get lost in.
  - Distractor: "sort retrieved chunks by relevance, best first, all the way down". A slightly better order: best
    chunks at both edges, weakest in the middle.

RUN
  python 02_lost_in_the_middle.py          offline: shows the orderings and builds the probe prompts
  python 02_lost_in_the_middle.py --live   runs a small needle test against the API
"""

from __future__ import annotations

import os
import sys

MODEL = os.environ.get("CLAUDE_MODEL", "claude-opus-5-6")


# ---------------------------------------------------------------------------
# Mitigation 1 · "Edges first" ordering.
#
# Given chunks sorted best-first, place them alternately at the front and the
# back. The two strongest chunks end up at the edges, where recall is best, and
# the weakest sit in the middle, where a miss hurts least.
#   input  : [1, 2, 3, 4, 5, 6]   (1 = most relevant)
#   output : [1, 3, 5, 6, 4, 2]
# ---------------------------------------------------------------------------
def edges_first(ranked: list[str]) -> list[str]:
    front, back = [], []
    for i, item in enumerate(ranked):
        (front if i % 2 == 0 else back).append(item)
    return front + back[::-1]


# ---------------------------------------------------------------------------
# Mitigation 2 · Long-context prompt layout.
#
#   <documents> ... long material, each in its own tagged block ... </documents>
#   instructions + "first quote the relevant passages in <quotes>"
#   the question, LAST
#
# Asking for quotes first makes Claude find the evidence before it answers, which
# cuts through the noise of a long context. Repeating the critical constraint at
# the end ("answer only from the documents") puts it at an edge as well.
# ---------------------------------------------------------------------------
def long_context_prompt(docs: list[str], question: str) -> str:
    blocks = "\n".join(f"<document index=\"{i}\">\n{d}\n</document>" for i, d in enumerate(docs, 1))
    return (
        f"<documents>\n{blocks}\n</documents>\n\n"
        "First, copy the passages that answer the question into <quotes> tags. "
        "Then answer inside <answer> tags, using only those quotes.\n\n"
        f"Question: {question}"
    )


# ---------------------------------------------------------------------------
# Measuring it · the needle-in-a-haystack probe.
#
# Build a haystack of filler documents, hide one "needle" fact at a chosen depth,
# and ask about it. Run the probe at several depths (0%, 25%, 50%, 75%, 100%).
# If accuracy dips in the middle, your application needs the mitigations above.
# Use filler that looks like your real data. Plain repetition is too easy.
# ---------------------------------------------------------------------------
NEEDLE = "The access code for the Lisbon warehouse is 7214."
QUESTION = "What is the access code for the Lisbon warehouse? Reply with the number only."


def haystack(depth: float, n_docs: int = 40) -> list[str]:
    filler = [
        f"Warehouse report {i}: inventory counts were reconciled, shipping lanes were reviewed, "
        f"and the access code for the warehouse in site {i} was rotated per policy."
        for i in range(n_docs)
    ]
    filler.insert(round(depth * n_docs), NEEDLE)
    return filler


def run_probe(depths=(0.0, 0.25, 0.5, 0.75, 1.0)) -> None:
    import anthropic

    client = anthropic.Anthropic()
    for depth in depths:
        response = client.messages.create(
            model=MODEL,
            max_tokens=1000,
            output_config={"effort": "low"},  # a retrieval probe, not a reasoning task
            messages=[{"role": "user", "content": long_context_prompt(haystack(depth, n_docs=400), QUESTION)}],
        )
        text = "".join(b.text for b in response.content if b.type == "text")
        print(f"  depth {depth:>4.0%}: {'found' if '7214' in text else 'MISSED'}")


if __name__ == "__main__":
    ranked = [f"chunk-{i}" for i in range(1, 7)]
    print("Retrieved, best first :", ranked)
    print("Edges-first ordering  :", edges_first(ranked))

    docs = haystack(depth=0.5, n_docs=6)
    print(f"\nNeedle placed at position {docs.index(NEEDLE) + 1} of {len(docs)}.")
    prompt = long_context_prompt(docs, QUESTION)
    print(f"Probe prompt: {len(prompt):,} characters, question at the end.\n")
    print(prompt[:400] + "\n...\n" + prompt[-260:])

    if "--live" in sys.argv:
        print("\nNeedle test (400 documents):")
        run_probe()
