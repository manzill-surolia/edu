"""
Topic 5.1 · Context window architecture — tokens, limits, and cost tradeoffs
Domain 5 · Context Management & Reliability (15%)

WHAT THE EXAM TESTS
  - Everything in a request counts toward the input window: tools, the system prompt, the whole message history,
    documents, images and tool results. Thinking and the reply count toward output (max_tokens).
  - Input and output are billed separately, and output tokens cost several times more than input tokens.
  - Measure, don't guess: count tokens with the token-counting endpoint before an expensive call.
  - What to do when content won't fit or costs too much: retrieve (RAG), summarise or compact, trim tool results,
    cache the stable prefix, or batch.

KEY IDEAS
  - Current models have a 1M-token context window, but "fits" is not the same as "is a good idea". Cost and latency
    grow with input size, and recall of facts buried mid-context drops (5.2).
  - A rough rule for English is about 4 characters per token. Use it for quick estimates, but bill from the API's
    count, because tokenizers differ between model generations.
  - max_tokens caps only the output. Set it too low and the answer is cut off (stop_reason == "max_tokens").
  - Distractor: "silently truncate a long document to make it fit". Wrong. You lose content without knowing what.
    Chunk and retrieve, or summarise, and say what was left out.

RUN
  python 01_context_window_budget.py          offline: estimate + budget plan
  python 01_context_window_budget.py --live   exact count via messages.count_tokens
"""

from __future__ import annotations

import os
import sys

MODEL = os.environ.get("CLAUDE_MODEL", "claude-opus-5-6")

# ---------------------------------------------------------------------------
# Prices and limits used for the cost arithmetic. They are illustrative list
# prices in USD per million tokens for the default model. Check the pricing page
# before quoting real numbers; the *shape* of the calculation is what matters
# for the exam: input and output are priced separately, and output costs more.
# ---------------------------------------------------------------------------
CONTEXT_WINDOW = 1_000_000
PRICE_IN_PER_M = 4.00
PRICE_OUT_PER_M = 20.00


def estimate_tokens(text: str) -> int:
    """Rough offline estimate: about 4 characters per token for English prose."""
    return max(1, len(text) // 4)


# ---------------------------------------------------------------------------
# A request is a stack of parts. Listing them separately shows where the tokens
# go. In agent loops, the largest part is usually the accumulated tool results,
# not the user's question. That makes trimming tool output (context editing,
# 5.8) one of the cheapest wins.
# ---------------------------------------------------------------------------
REQUEST_PARTS = {
    "tools (8 definitions)": "x" * 6_000,
    "system prompt": "x" * 4_000,
    "conversation history (12 turns)": "x" * 30_000,
    "tool results (3 file reads)": "x" * 180_000,
    "retrieved documents": "x" * 40_000,
    "current user question": "x" * 400,
}


def plan_budget(parts: dict[str, str], max_tokens: int) -> dict:
    sizes = {name: estimate_tokens(text) for name, text in parts.items()}
    total_in = sum(sizes.values())
    # The window must hold input AND the reserved output. Reserve max_tokens up
    # front, so a long answer cannot overflow a nearly full window.
    headroom = CONTEXT_WINDOW - total_in - max_tokens
    cost = total_in / 1e6 * PRICE_IN_PER_M + max_tokens / 1e6 * PRICE_OUT_PER_M
    return {"sizes": sizes, "input": total_in, "headroom": headroom, "worst_case_cost": round(cost, 4)}


# ---------------------------------------------------------------------------
# Trade-off table. The same question costs very different amounts depending on
# how the context is assembled. This is the decision the exam asks about: send
# everything, or send only what's relevant?
# ---------------------------------------------------------------------------
def compare_strategies(corpus_tokens: int, retrieved_tokens: int, calls_per_day: int) -> None:
    for label, tokens in (("stuff whole corpus", corpus_tokens), ("RAG top-k chunks", retrieved_tokens)):
        daily = tokens / 1e6 * PRICE_IN_PER_M * calls_per_day
        print(f"  {label:<20} {tokens:>9,} input tokens/call  -> ${daily:,.2f}/day for {calls_per_day:,} calls")


# ---------------------------------------------------------------------------
# The exact count. client.messages.count_tokens takes the same model, system,
# tools and messages as messages.create, and returns input_tokens. It is free to
# call (it has its own rate limits) and uses the model's real tokenizer, so it is
# the number to gate on. A common pattern: if the count exceeds your budget,
# retrieve or summarise before you send.
# ---------------------------------------------------------------------------
def count_live(system: str, user_text: str) -> int:
    import anthropic

    client = anthropic.Anthropic()
    result = client.messages.count_tokens(
        model=MODEL,
        system=system,
        messages=[{"role": "user", "content": user_text}],
    )
    return result.input_tokens


if __name__ == "__main__":
    plan = plan_budget(REQUEST_PARTS, max_tokens=16_000)
    print("Where the input tokens go (estimated):")
    for name, n in sorted(plan["sizes"].items(), key=lambda kv: -kv[1]):
        print(f"  {name:<34} {n:>8,}  ({n / plan['input']:.0%})")
    print(f"  {'total input':<34} {plan['input']:>8,}")
    print(f"Headroom after reserving max_tokens: {plan['headroom']:,} of {CONTEXT_WINDOW:,}")
    print(f"Worst-case cost of this call: ${plan['worst_case_cost']}")

    print("\nSame question, two context strategies:")
    compare_strategies(corpus_tokens=600_000, retrieved_tokens=6_000, calls_per_day=2_000)

    if "--live" in sys.argv:
        text = "Summarise our refund policy. " * 200
        print(f"\nEstimate: {estimate_tokens(text):,} tokens; API count: {count_live('You are concise.', text):,} tokens")
