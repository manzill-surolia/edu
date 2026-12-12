"""4A.03 · The System Prompt — Purpose, Structure, and Best Practices

Problem: A shop's support assistant answers many emails, each about a different
order. If the role, shop facts, rules and order details are mixed into one prompt
that changes per customer, the model gets no clear structure, the prompt cache misses
on every request, and news that arrives mid-conversation, such as a tracking update,
can only go in by editing the system prompt.

Solution: Build the system prompt from parts: a one-line role, reference data in
tags, behaviour rules in prose with their reasons, and the output format. It is
stable, so it is one cached block; per-request data (the order record) goes in the
user turn. A mid-session update is appended as a system message, so the system prompt
and the cache stay untouched.

Flow:
  Build:     role -> tagged facts -> rules with reasons -> output format -> one cached block
  Session:   count tokens -> order record + question -> address change -> question + system update
  Each send: call with cached system -> print cache usage -> keep the full reply

Run: pip install anthropic, then set ANTHROPIC_API_KEY (or run `ant auth login`).
"""

# Standard library: json formats the order record for the user turn.
import json

# The Anthropic SDK: the client that sends messages to Claude.
import anthropic

# The model to call, and a client that reads ANTHROPIC_API_KEY from the environment.
MODEL = "claude-opus-5-5"
client = anthropic.Anthropic()

# Step 1: ROLE: one line that sets the focus. The context comes from the parts below it.
ROLE = ("You answer customer emails for our online shop, which sells desk lamps "
        "and lighting parts.")

# Step 2: REFERENCE DATA: facts the model looks things up in, so structure them with
# tags. Three blocks: <shop> (hours, shipping, delivery), <products> (one SKU per line)
# and <policy> (returns, damage, late delivery, warranty, refunds and changes).
REFERENCE = """<shop>
Online only: no showroom and no phone line.
Support hours: Monday to Friday, 09:00-17:00 CET. Emails sent outside these hours
are answered on the next working day.
Ships to Germany, Austria, the Netherlands, Belgium and France, with DHL. A tracking
link is emailed when an order ships.
Delivery: 2-3 business days in Germany, 3-5 business days elsewhere. Orders placed
before 14:00 CET on a business day ship the same day.
Shipping costs 4.90 EUR and is free on orders over 60 EUR.
</shop>

<products>
SKU-7   Arc desk lamp, black, 49.00 EUR, 2-year warranty
SKU-8   Arc desk lamp, white, 49.00 EUR, 2-year warranty
SKU-12  Clamp lamp with USB-C port, 39.00 EUR, 2-year warranty
SKU-21  Replacement LED module for Arc lamps, 14.00 EUR, 1-year warranty
SKU-30  Base weight kit for Arc lamps, 9.00 EUR, no warranty
</products>

<policy>
Returns: unused items in their original box can be returned within 30 days of
delivery for a refund of the item price. The customer pays return shipping unless
the item was faulty or damaged.
Damaged in delivery: the customer sends a photo within 14 days of delivery. We then
send a replacement or refund in full, shipping included.
Late delivery: if an order arrives more than 3 business days after its estimated
date, we refund the shipping cost on request.
Warranty: a covered fault is fixed with a free replacement part or a new lamp.
Damage from misuse is not covered.
Refunds are paid to the original payment method within 5 business days of approval.
Cancellations are free until the order ships.
Address changes are possible until the order ships. After that, the customer
arranges a change with DHL using the tracking link.
Discounts and credit: support cannot give them. The billing team decides and replies
within 2 business days.
</policy>"""

# Step 3: BEHAVIOUR: prose, with the reason beside each rule. Three rules: answer only
# from the record and policy (else hand over), end with the next step, and
# acknowledge an upset customer once before moving to the fix.
BEHAVIOUR = """Answer from the order record in the conversation and from the facts and \
policy above. If they do not cover a question, say so and tell the customer a \
colleague will reply within one working day, because a guess about an order becomes \
a promise we may not keep. End with the next step and when it will happen, because \
most follow-up emails ask what happens now. If the customer is upset, acknowledge the \
problem once and move to the fix, because repeated apologies read as stalling."""

# Step 4: OUTPUT FORMAT: what every reply looks like, again with the reason.
OUTPUT_FORMAT = """Write plain text without Markdown, because replies go out as \
plain-text email. Keep replies under 150 words and sign off as "Support team". \
Respond directly without preamble."""

# Step 5: STABLE CONTENT in `system`, cached as one block. Nothing per-customer or
# dated goes in here: that would change the prefix on every request and the cache
# would miss. The minimum cacheable prefix on Opus 5.5 is 512 tokens: a shorter system
# prompt is accepted but silently not cached (cache_read_input_tokens stays 0).
SYSTEM = [{"type": "text", "cache_control": {"type": "ephemeral"},  # cache up to here
           "text": "\n\n".join([ROLE, REFERENCE, BEHAVIOUR, OUTPUT_FORMAT])}]

# PER-REQUEST DATA belongs in the user turn: it changes with every customer.
# Here: one late order, with the tracking note that explains the delay.
ORDERS = {"A-1001": {"items": ["SKU-7"], "ordered": "2026-09-28",
                     "estimated_delivery": "2026-10-01", "status": "shipped",
                     "tracking": "DHL shows a delay at the Leipzig hub"}}


# Sends the conversation so far with the cached system prompt, prints the cache usage
# and appends Claude's turn to the history. Returns the reply text.
def send(messages: list) -> str:
    # Step 10: call Claude; the system block is identical every time, so it is cached.
    response = client.messages.create(model=MODEL, max_tokens=16000,
                                      system=SYSTEM, messages=messages)
    # Step 11: print the cache usage: tokens read from the cache and written to it.
    usage = response.usage
    print(f"  [cache read {usage.cache_read_input_tokens or 0}, "
          f"written {usage.cache_creation_input_tokens or 0}]")
    # A refusal or cut-off turn shouldn't join the history.
    if response.stop_reason != "end_turn":
        raise RuntimeError(f"stopped early: {response.stop_reason}")
    # Step 12: keep the full reply in the history, thinking blocks included.
    messages.append({"role": "assistant", "content": response.content})  # full
    return "".join(b.text for b in response.content if b.type == "text")


# A three-turn session: a late order, an address change, then a question that arrives
# together with a tracking update.
if __name__ == "__main__":
    # Step 6: count the system prompt's tokens to see whether it can be cached.
    tokens = client.messages.count_tokens(
        model=MODEL, system=SYSTEM, messages=[{"role": "user", "content": "Hi"}],
    ).input_tokens
    verdict = "can be cached" if tokens >= 512 else "too short to cache"  # the minimum
    print(f"system prompt: about {tokens} tokens ({verdict})\n")

    # Step 7: turn 1: the order record (per-request data) in tags, then the question.
    record = json.dumps({"A-1001": ORDERS["A-1001"]}, indent=2)
    messages = [{"role": "user", "content": f"<order>\n{record}\n</order>\n\n"
                 "Where is my lamp? Order A-1001 should have been here yesterday."}]
    print("turn 1:", send(messages), "\n")  # Steps 10-12 run inside send()

    # Step 8: turn 2: a follow-up the policy covers (the order has already shipped).
    messages.append({"role": "user", "content": "Can you send it to my office "
                     "address instead? It's Hauptstrasse 5, Leipzig."})
    print("turn 2:", send(messages), "\n")

    # Step 9: MID-SESSION INSTRUCTION: the app learns something new. Append it as a
    # system message after the user turn, phrased as context rather than an override.
    # Editing `system` instead would change the start of the prefix: every cached
    # token would be re-processed, and the thinking blocks already in the history
    # would no longer match their signatures (400).
    messages.append({"role": "user", "content": "If it comes late, do I get "
                     "anything back?"})  # the user turn comes first
    # Then the update, as a system message after it.
    messages.append({"role": "system", "content": "Tracking update at 11:40: DHL "
                     "shows order A-1001 out for delivery, expected today by 18:00."})
    print("turn 3:", send(messages))  # the reply can use the update
