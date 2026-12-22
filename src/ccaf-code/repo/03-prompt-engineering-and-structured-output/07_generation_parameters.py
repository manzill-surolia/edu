"""
Topic 3.7 · Temperature, top_p, top_k — generation parameter control
Domain 3 · Prompt Engineering & Structured Output (20%)

WHAT THE EXAM TESTS
  - What each sampling parameter does to the next-token distribution.
  - Which setting suits which task (extraction vs. brainstorming).
  - Why you normally change temperature OR top_p, not both.
  - That temperature 0 is close to deterministic, not guaranteed identical.

KEY IDEAS
  - temperature (0-1) reshapes the distribution: low sharpens it toward the
    most likely token, high flattens it so unlikely tokens get picked more.
  - top_p (nucleus) keeps the smallest set of tokens whose probabilities
    add up to p, then samples from that set.
  - top_k keeps only the k most likely tokens. A blunt cut-off; rarely
    needed.
  - IMPORTANT, CURRENT API: on current models (Opus 5.6 / 5.5 / 5, Fable,
    and others) sending temperature, top_p or top_k returns HTTP 400. On
    API version 2026-10-21 that applies to every model. Today you control
    variety and precision with the prompt (ask for N distinct options, or
    for one exact answer), with structured outputs for fixed formats, and
    with effort for depth. Learn the parameters for the exam; do not send
    them in new code.
  - Distractors: "temperature 0 guarantees the same output every time";
    "high temperature makes answers more accurate"; "set temperature and
    top_p together for finer control".

RUN
  python 07_generation_parameters.py   # offline: simulates sampling on a toy distribution
"""
import math
import random
import sys

# ---------------------------------------------------------------------------
# A toy next-token distribution (logits) after "The capital of France is".
# We implement the three samplers in plain Python to SEE what they do.
# ---------------------------------------------------------------------------
LOGITS = {"Paris": 9.0, "paris": 6.5, "located": 5.0, "a": 4.0, "Lyon": 2.0, "beautiful": 1.5}


def softmax(logits: dict, temperature: float) -> dict:
    # Temperature divides the logits before softmax. T < 1 sharpens (the top
    # token gets more mass); T > 1 flattens. T -> 0 approaches greedy argmax.
    t = max(temperature, 1e-6)
    exps = {k: math.exp(v / t) for k, v in logits.items()}
    z = sum(exps.values())
    return {k: v / z for k, v in exps.items()}


def top_k_filter(probs: dict, k: int) -> dict:
    # Keep only the k most likely tokens and renormalise.
    kept = dict(sorted(probs.items(), key=lambda kv: -kv[1])[:k])
    z = sum(kept.values())
    return {t: p / z for t, p in kept.items()}


def top_p_filter(probs: dict, p: float) -> dict:
    # Nucleus: walk down the sorted list until the running total reaches p.
    # The cut-off adapts: a confident distribution keeps 1-2 tokens, a flat
    # one keeps many. That is why top_p is gentler than a fixed top_k.
    kept, total = {}, 0.0
    for tok, pr in sorted(probs.items(), key=lambda kv: -kv[1]):
        kept[tok] = pr
        total += pr
        if total >= p:
            break
    z = sum(kept.values())
    return {t: q / z for t, q in kept.items()}


def sample(probs: dict, n: int, rng: random.Random) -> dict:
    toks, weights = zip(*probs.items())
    counts = {t: 0 for t in toks}
    for _ in range(n):
        counts[rng.choices(toks, weights)[0]] += 1
    return counts


def show(label: str, probs: dict) -> None:
    rng = random.Random(7)
    print(f"{label:28}", {k: round(v, 3) for k, v in probs.items()}, "->", sample(probs, 200, rng))


# ---------------------------------------------------------------------------
# What a request looked like on older models, and what to do today.
# ---------------------------------------------------------------------------
LEGACY_REQUEST = {"model": "an-older-model", "temperature": 0.2, "messages": ["..."]}  # 400 on current models
TODAY = {
    "deterministic extraction": "structured outputs (topic 3.9) + a precise instruction",
    "creative variety": "ask for 'five clearly different options' in the prompt",
    "more or less reasoning": "output_config={'effort': 'low' | 'high' | ...}",
}


def main() -> None:
    show("T=1.0 (raw)", softmax(LOGITS, 1.0))
    show("T=0.3 (sharp, factual)", softmax(LOGITS, 0.3))
    show("T=1.8 (flat, varied)", softmax(LOGITS, 1.8))
    show("T=1.0 + top_k=2", top_k_filter(softmax(LOGITS, 1.0), 2))
    show("T=1.0 + top_p=0.9", top_p_filter(softmax(LOGITS, 1.0), 0.9))
    print("\nLegacy request shape (rejected by current models):", LEGACY_REQUEST)
    print("Today's levers:")
    for need, lever in TODAY.items():
        print(f"  {need:26} -> {lever}")
    if "--offline" not in sys.argv:
        print("\n(this file is offline by design: current models reject sampling parameters)")


if __name__ == "__main__":
    main()
