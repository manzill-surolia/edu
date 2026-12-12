"""5A.02 · Context Window Economics — Cost, Speed, and Quality

Problem: Staff ask how long a customer has to return an e-bike, and the answer is
one rule buried in the middle of a long staff handbook. Sending the whole
handbook with every question means every input token is paid for on every
request, and long inputs take longer to process, so at 10,000 questions a day
the cost and the wait add up.

Solution: Ask the same question three ways against a generated handbook and
measure each: the full handbook uncached, the full handbook with a cache
breakpoint (the second call reads the cache), and only the relevant section,
picked by a simple retrieval filter. Each call is priced from its usage fields,
timed, and checked for the right answer, and the daily cost of each approach is
projected, with and without the Batch API discount.

Flow:
  Setup:    generate the handbook -> retrieve the relevant section
  Each run: wrap the context -> cache breakpoint? -> call and time it -> price from usage -> check the answer ↺
  Project:  cost of 10,000 questions a day -> half price via the Batch API

Run: pip install anthropic, then set ANTHROPIC_API_KEY (or run `ant auth login`).
"""

# Standard library: time measures how long each call takes.
import time

# The Anthropic SDK: the client that sends messages to Claude.
import anthropic

# The model to call, and a client that reads ANTHROPIC_API_KEY from the environment.
MODEL = "claude-opus-5-5"
client = anthropic.Anthropic()

# USD per million tokens for claude-opus-5-5. Check the pricing page before you rely
# on these numbers.
PRICE = {"input": 4.00, "output": 20.00,  # plain input and output rates
         "cache_write": 5.00,  # 5-minute cache write: 1.25x input
         "cache_read": 0.20}  # cache read: 0.05x input on this model
BATCH_DISCOUNT = 0.5  # the Batch API halves both rates for work that can wait

# Ten handbook topics; each gets eight near-identical filler rules.
TOPICS = ["opening hours", "uniforms", "till procedures", "stock counts", "repairs",
          "test rides", "deliveries", "warranties", "staff discounts", "safety"]
# The one rule that answers the question: 14 days for an e-bike.
RETURNS = ("Returns: customers may return accessories within 45 days with a "
           "receipt. E-bikes may be returned within 14 days if ridden under 50 km; "
           "after that, offer a repair or store credit instead.")


# Step 1: generate the handbook, with the returns rule buried in the middle.
def handbook() -> list[str]:
    """About 4,000 tokens of policy text, with the answer buried in the middle."""
    # One filler rule per topic and rule number, all alike on purpose.
    sections = [f"{topic.title()}, rule {n}: staff must follow the {topic} checklist "
                f"step {n}, record it in the shift log, and tell the duty manager if "
                f"anything on the checklist cannot be completed before closing time."
                for topic in TOPICS for n in range(1, 9)]  # 10 topics x 8 rules
    sections.insert(len(sections) // 2, RETURNS)  # the answer sits halfway down
    return sections


# Step 6: price one call from its usage fields.
def cost(usage) -> float:
    """PRICING FROM USAGE: each kind of input token has its own rate."""
    return (usage.input_tokens * PRICE["input"]  # uncached input
            + (usage.cache_creation_input_tokens or 0) * PRICE["cache_write"]  # written
            + (usage.cache_read_input_tokens or 0) * PRICE["cache_read"]  # read from cache
            + usage.output_tokens * PRICE["output"]) / 1_000_000  # rates are per million


# Asks the question once against the given context; returns usage, seconds and answer.
def ask(context: str, question: str, cache: bool) -> tuple[object, float, str]:
    # Step 3: the handbook goes into the system prompt as its own text block.
    block = {"type": "text", "text": f"Staff handbook:\n{context}"}
    # Step 4: with a breakpoint, the prompt up to this block is cached for reuse.
    if cache:
        block["cache_control"] = {"type": "ephemeral"}  # CACHE BREAKPOINT
    # Step 5: call Claude and time the round trip.
    start = time.perf_counter()  # start the clock
    response = client.messages.create(
        model=MODEL, max_tokens=2000, output_config={"effort": "low"},
        system=[{"type": "text", "text": "Answer from the handbook in one sentence."},
                block],  # the instructions first, then the handbook block
        messages=[{"role": "user", "content": question}],
    )
    seconds = time.perf_counter() - start  # wall-clock time for this call
    # A reply cut short can't be checked fairly, so stop instead.
    if response.stop_reason != "end_turn":
        raise RuntimeError(f"stopped early: {response.stop_reason}")
    # The usage (for pricing), the time, and the answer text.
    answer = "".join(b.text for b in response.content if b.type == "text")
    return response.usage, seconds, answer


# Ask the same question four ways, print a comparison table, then project the cost.
if __name__ == "__main__":
    question = "How many days does a customer have to return an e-bike?"  # answer: 14
    sections = handbook()  # Step 1: the generated handbook, one string per rule
    full = "\n".join(sections)
    # Step 2: a crude retrieval step keeps only the sections that mention returns.
    relevant = "\n".join(s for s in sections if "return" in s.lower())  # RETRIEVAL

    # The runs: a label, the context to send, and whether to set a cache breakpoint.
    runs = [("full, uncached", full, False),
            ("full, cache write", full, True),  # the first cached call writes the cache
            ("full, cache read", full, True),  # same prefix again: read, not write
            ("relevant section only", relevant, False)]
    # The table header: tokens by kind, cost, seconds, and whether the answer is right.
    print(f"{'':<23}{'input':>7}{'c.write':>8}{'c.read':>8}{'output':>7}"
          f"{'cost $':>10}{'sec':>6}  correct")
    costs = {}  # label -> cost of one call, for the daily projection
    # ↺ One table row per run (steps 3-7).
    for label, context, cache in runs:
        u, seconds, answer = ask(context, question, cache)  # Steps 3-5
        costs[label] = cost(u)  # Step 6: price the call
        print(f"{label:<23}{u.input_tokens:>7,}{u.cache_creation_input_tokens or 0:>8,}"
              f"{u.cache_read_input_tokens or 0:>8,}{u.output_tokens:>7,}"
              f"{costs[label]:>10.5f}{seconds:>6.1f}  "
              f"{'yes' if '14' in answer else 'NO'}")  # Step 7: is the answer right?

    # Step 8: what each approach would cost at 10,000 questions a day.
    print("\nAt 10,000 questions a day:")
    for label in ("full, uncached", "full, cache read", "relevant section only"):
        daily = costs[label] * 10_000
        # Step 9: the same work through the Batch API costs half.
        print(f"  {label:<23} ${daily:>8,.2f}   via the Batch API: "
              f"${daily * BATCH_DISCOUNT:>8,.2f}")
    # The lesson in one line.
    print("Less context is cheaper and faster, and leaves less to distract the model.")
