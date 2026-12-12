"""4B.06 · Temperature, top_p, and top_k Explained

Problem: Temperature, top_p and top_k are the usual answer to "make it more varied"
or "make it consistent", but it is hard to see what each one does to the next-word
distribution, and Opus 5.5 rejects all three: any request that carries one returns
HTTP 400.

Solution: Implement the three legacy sampling knobs on a toy next-word distribution
with the standard library: print the probabilities under each setting and draw seeded
samples. Then the API: Haiku 4.5 still takes temperature through extra_body, while
Opus 5.5 rejects all three and is steered by the prompt and the effort setting:
distinct options in one structured reply for variety, a closed set of answers and
effort "low" for consistency. The offline part runs first; the live part needs a key.

Flow:
  Offline: toy logits -> temperature, top_k, top_p -> print the table -> seeded draws
  Haiku:   temperature via extra_body -> three names per setting
  Opus:    variety from the prompt -> consistency from effort low

Run: pip install anthropic, then set ANTHROPIC_API_KEY (or run `ant auth login`).
"""

# Standard library: json parses the structured reply, math gives exp() for softmax,
# and random draws the seeded samples.
import json
import math
import os  # checks for an API key: only the live part needs one
import random

# The Anthropic SDK: the client that sends messages to Claude.
import anthropic

# Two models: Opus 5.5, which rejects the knobs, and Haiku 4.5, which still takes them.
MODEL = "claude-opus-5-5"
# Haiku 4.5 still accepts the legacy sampling parameters, so the knob is shown on it.
HAIKU = "claude-haiku-4-5"
client = anthropic.Anthropic()  # reads ANTHROPIC_API_KEY from the environment

# Step 1: toy logits for the next word after "Your order has been ..."
LOGITS = {"shipped": 3.1, "delayed": 2.4, "dispatched": 2.2, "packed": 1.5,
          "cancelled": 0.6, "teleported": -1.5}  # an unlikely word, for contrast


# Scales weights so they sum to 1, which turns them into probabilities.
def renorm(weights: dict[str, float]) -> dict[str, float]:
    total = sum(weights.values())
    return {w: v / total for w, v in weights.items()}


# Step 2: the three knobs, one function each. Softmax with temperature comes first.
def softmax(logits: dict[str, float], temperature: float = 1.0) -> dict[str, float]:
    # TEMPERATURE divides the logits before softmax: below 1 sharpens the distribution,
    # above 1 flattens it. 0 is taken to mean always pick the top word (greedy).
    if temperature == 0:
        top = max(logits, key=logits.get)
        return {w: float(w == top) for w in logits}  # all probability on the top word
    return renorm({w: math.exp(v / temperature) for w, v in logits.items()})


# Keeps only the k most likely words.
def top_k(probs: dict[str, float], k: int) -> dict[str, float]:
    # TOP-K keeps the k most likely words and renormalises over them.
    keep = sorted(probs, key=probs.get, reverse=True)[:k]
    return renorm({w: q if w in keep else 0.0 for w, q in probs.items()})


# Keeps the most likely words until their total probability reaches p.
def top_p(probs: dict[str, float], p: float) -> dict[str, float]:
    # TOP-P (nucleus) keeps the smallest set of top words whose total reaches p.
    keep, total = [], 0.0
    for word in sorted(probs, key=probs.get, reverse=True):  # most likely first
        keep.append(word)
        total += probs[word]
        if total >= p:  # enough of the probability mass is covered
            break
    return renorm({w: q if w in keep else 0.0 for w, q in probs.items()})


# The settings to compare: four temperatures, then top_k and top_p applied at T=1.
SETTINGS = {
    "T=1.0": softmax(LOGITS),  # the plain distribution
    "T=0.5": softmax(LOGITS, 0.5),  # sharper
    "T=1.5": softmax(LOGITS, 1.5),  # flatter
    "T=0 (greedy)": softmax(LOGITS, 0),
    "top_k=3": top_k(softmax(LOGITS), 3),
    "top_p=0.9": top_p(softmax(LOGITS), 0.9),  # the tail words drop out
}


# Prints each setting's probabilities, then draws a few seeded samples.
def offline_demo() -> None:
    words = list(LOGITS)
    # Step 3: print the table: one row per setting, one column per word.
    print(f"{'setting':13}" + "".join(f"{w:>11}" for w in words))
    for name, probs in SETTINGS.items():
        print(f"{name:13}" + "".join(f"{probs[w]:>11.3f}" for w in words))
    rng = random.Random(7)  # seeded, so the samples are the same on every run
    # Step 4: eight seeded draws per setting show the spread in practice.
    for name in ("T=0.5", "T=1.5", "top_p=0.9"):
        weights = [SETTINGS[name][w] for w in words]
        print(f"8 draws at {name:9}", " ".join(rng.choices(words, weights, k=8)))


# The text of a reply, or the stop reason in brackets when it did not finish.
def text(response: anthropic.types.Message) -> str:
    if response.stop_reason != "end_turn":  # refusal or max_tokens
        return f"[{response.stop_reason}]"
    return "".join(b.text for b in response.content if b.type == "text").strip()


# Step 5: one product name from Haiku at the given temperature.
def haiku_name(temperature: float) -> str:
    # LEGACY KNOB: SDK 1.x removed temperature/top_p/top_k from create(), so a model
    # that still accepts them gets them through extra_body. Send one knob only: never
    # temperature and top_p together. Haiku 4.5 has no adaptive thinking, so it gets
    # no thinking or effort, and a small max_tokens is enough.
    return text(client.messages.create(
        model=HAIKU, max_tokens=50, extra_body={"temperature": temperature},
        messages=[{"role": "user", "content": "Suggest a product name for a blue "
                   "steel water bottle. Reply with the name only."}],  # an open task
    ))


# Opus 5.5 returns HTTP 400 for any request that carries temperature, top_p or top_k,
# even at its default (Sonnet 5 and 5.5 reject non-default values), so leave them
# out. Even temperature 0 never guaranteed identical outputs. Steer instead: ask for
# variety in the prompt, and get consistency from a tight prompt plus effort "low".
LINES = {"type": "array", "items": {"type": "string"}}  # a list of strings
OPTIONS = {"type": "object", "properties": {"subject_lines": LINES},
           "required": ["subject_lines"], "additionalProperties": False}


# Step 7: variety on Opus comes from the prompt, not from a sampling knob.
def opus_variety() -> list[str]:
    # VARIETY: ask for distinct options in one structured reply.
    response = client.messages.create(
        model=MODEL, max_tokens=16000,
        output_config={"format": {"type": "json_schema", "schema": OPTIONS}},  # a list
        messages=[{"role": "user", "content": "Write 3 subject lines for an email "
                   "saying order A-1001 (SKU-7) now arrives on 2026-10-14. Make them "
                   "clearly different: plain, apologetic, practical."}],  # the variety
    )
    if response.stop_reason != "end_turn":  # no JSON to parse
        return [f"[{response.stop_reason}]"]
    return json.loads(text(response))["subject_lines"]


# Step 8: consistency on Opus comes from a tight prompt and effort "low".
def opus_consistent(ticket: str) -> str:
    # CONSISTENCY: a closed set of answers and effort "low".
    return text(client.messages.create(
        model=MODEL, max_tokens=4000, output_config={"effort": "low"},
        system="Classify the support ticket as shipping, billing, product or "
               "account. Reply with that one word in lower case.",  # the closed set
        messages=[{"role": "user", "content": ticket}],
    ))


# The offline demo always runs; the API calls only with a key.
if __name__ == "__main__":
    offline_demo()  # Steps 1-4
    if not os.environ.get("ANTHROPIC_API_KEY"):
        print("Set ANTHROPIC_API_KEY to make the live call.")
        raise SystemExit
    # Step 6: three names at each temperature: compare how much they vary.
    for temperature in (0.0, 1.0):
        names = [haiku_name(temperature) for _ in range(3)]  # Step 5, three times
        print(f"Haiku 4.5, temperature {temperature}: {names}")
    print("Opus 5.5, three options in one reply:", opus_variety())  # Step 7
    # Step 8: the same ticket twice should get the same one-word answer.
    runs = [opus_consistent("I was charged twice for order A-1007.") for _ in range(2)]
    print("Opus 5.5, tight prompt + effort low:", runs,
          "(same)" if runs[0] == runs[1] else "(different)")
