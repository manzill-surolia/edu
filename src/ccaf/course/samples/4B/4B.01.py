"""4B.01 · Why Examples Work — Pattern Matching and Format Anchoring

Problem: A script reads support-ticket tags in a terse one-line format,
`category | urgency | order`. The instruction names the fields, but details it leaves
out (lower case, the word "none" for a ticket without an order) are left to the
model, so replies can drift from the exact format and the script can't read them.

Solution: Tag five support tickets zero-shot, one-shot and few-shot. Example pairs go
in as earlier user and assistant turns: the model continues the pattern (pattern
matching) and copies the shape of the outputs it has seen (format anchoring). A regex
counts the replies that match the format exactly, so the effect of each example count
shows up as a number in a table.

Flow:
  Prompt:      add 0, 1 or 3 example pairs -> append the new ticket
  Each ticket: Claude tags it at low effort -> regex checks the format ↺
  Report:      count the matches -> print the first miss

Run: pip install anthropic, then set ANTHROPIC_API_KEY (or run `ant auth login`).
"""

# Standard library: re holds the exact target format.
import re

# The Anthropic SDK: the client that sends messages to Claude.
import anthropic

# The model to call, and a client that reads ANTHROPIC_API_KEY from the environment.
MODEL = "claude-opus-5-5"
client = anthropic.Anthropic()

# The target format: lower case, " | " between fields, "none" when there is no order.
FORMAT = re.compile(
    r"^(shipping|billing|product|account) \| (low|medium|high) \| (A-\d{4}|none)$")

# The instruction names the fields. What it leaves out (lower case, the word "none"
# for a ticket without an order) is what the examples have to carry.
SYSTEM = (
    "You tag support tickets for an online shop's queue. Reply with one line: "
    "category | urgency | order id. Categories: shipping, billing, product, account. "  # fields
    "Urgency: low, medium, high. A script reads the line, so it holds nothing else."
)

# Five new tickets to tag, a mix of categories, with and without an order id.
TICKETS = [
    "My order A-1004 was due on Monday. Still nothing, and it's a birthday gift.",
    "You charged me twice for A-1007. Please fix it today.",
    "Does SKU-7 work with the older charging cable?",  # no order id: should be "none"
    "I can't log in since I changed my email address.",  # no order id either
    "The base of the SKU-7 lamp from order A-1011 cracked on the first day.",
]

# Three examples that differ in category, urgency and whether an order id is present.
EXAMPLES = [
    ("Where is A-1001? Tracking hasn't moved in a week.", "shipping | high | A-1001"),
    ("How do I change the name on my account?", "account | low | none"),  # the edge case
    ("Order A-1002 arrived in the wrong colour.", "product | medium | A-1002"),
]

# WHEN EACH WINS
# - Zero-shot: the format is well known (JSON, a sentence, a CSV row) and one line of
#   instruction describes it completely. Shortest prompt, nothing to over-anchor on.
# - One-shot: a quick anchor for an unusual format, but the model also copies that one
#   example's details (its urgency, the fact that it has an order id): over-anchoring.
# - Few-shot (3-5 varied examples): the format is unusual or has edge cases, such as
#   "none" for a missing order id. Varied examples teach the pattern, not one instance.
# - Structured outputs (4C.01): when you need a guarantee rather than a high match
#   rate. Examples raise the odds; a schema enforces the shape.


# Builds the message list for one ticket: `shots` example pairs, then the ticket.
def build_messages(ticket: str, shots: int) -> list[dict]:
    messages: list[dict] = []
    # Step 1: add the first 0, 1 or 3 example pairs as earlier turns.
    for text, tag in EXAMPLES[:shots]:
        # PATTERN MATCHING: each pair shows input -> output and the model continues the
        # pattern. FORMAT ANCHORING: it copies the shape of the outputs it has seen.
        # Example pairs earlier in messages are fine; only a final assistant turn
        # (prefill) is rejected.
        messages += [{"role": "user", "content": text},
                     {"role": "assistant", "content": tag}]
    return messages + [{"role": "user", "content": ticket}]  # Step 2: the new ticket last


# Step 3: Claude tags one ticket. A refusal or cut-off comes back as a bracketed marker,
# which never matches the format, so it counts as a miss.
def tag(ticket: str, shots: int) -> str:
    response = client.messages.create(
        model=MODEL, max_tokens=4000, system=SYSTEM,
        output_config={"effort": "low"},  # tagging is a cheap step: keep thinking short
        messages=build_messages(ticket, shots),
    )
    if response.stop_reason != "end_turn":  # e.g. "[refusal]": counted as a miss
        return f"[{response.stop_reason}]"
    return "".join(b.text for b in response.content if b.type == "text").strip()


# Tag every ticket at each example count and print one table row per count.
if __name__ == "__main__":
    print(f"{'shots':<7}{'format match':<14}first miss")  # table header
    for shots in (0, 1, 3):  # zero-shot, one-shot, few-shot
        replies = [tag(ticket, shots) for ticket in TICKETS]  # ↺ steps 3-4 per ticket
        misses = [reply for reply in replies if not FORMAT.match(reply)]  # Step 4: regex
        # Step 5: count the replies that match exactly.
        score = f"{len(replies) - len(misses)}/{len(replies)}"
        # Step 6: print the score and the first miss, so you can see how it drifted.
        print(f"{shots:<7}{score:<14}{repr(misses[0][:50]) if misses else '-'}")
