"""4C.07 · Multi-Pass Review — When One Pass Is Not Enough

Problem: A customer wants their money back for one cracked lamp, and the
shipping too. A reply drafted in one pass can quote the wrong amount, promise
what the policy doesn't offer (shipping is refunded only with the whole order),
leave out when the money arrives or run long. A vague "is this good?" review
misses specific faults, and a reviewer that shares the writer's conversation
shares every assumption the writer made.

Solution: A writer drafts a refund reply; a reviewer checks it against an
explicit checklist of atomic items and returns pass or fail and a fix for each
item; a revision pass applies the fixes, for at most 2 rounds. Self-review runs
in the writer's own conversation, cross-review in a fresh context with a
reviewer-only system prompt. Token counts show what the extra independence
costs.

Flow:
  Draft:        order and customer email -> writer drafts the reply
  Each round:   review against the checklist -> collect failed items -> writer applies the fixes ↺
  Self-review:  writer's own conversation -> cheap, shares its assumptions
  Cross-review: fresh reviewer context -> independent, sends the case again

Run: pip install anthropic, then set ANTHROPIC_API_KEY (or run `ant auth login`).
"""

# Standard library: json parses the reviewer's verdicts.
import json

# The Anthropic SDK: the client that sends messages to Claude.
import anthropic

# The model to call, a client that reads ANTHROPIC_API_KEY, and the round limit.
MODEL = "claude-opus-5-5"
client = anthropic.Anthropic()
MAX_ROUNDS = 2  # review rounds; stop earlier once every item passes

# The case: the shop's refund policy, the order, and the customer's email.
POLICY = """<policy>
Damaged on arrival: refund the price of the damaged items to the original payment
method, or send a free replacement if it is in stock. The customer keeps the item.
Refunds reach the customer within 5 business days.
Shipping is refunded only when the whole order is refunded.
</policy>"""  # both the writer and the reviewer judge against this
ORDER = "<order>A-1001: 2 x SKU-7 desk lamp at 24.00 EUR, shipping 4.90 EUR</order>"
CUSTOMER = ("One of the two lamps (SKU-7) from order A-1001 arrived with a cracked "
            "base. I want my money back, and the shipping too.")  # half of it is out of policy

# EXPLICIT CHECKLIST: atomic items, each one property a reviewer can check.
CHECKLIST = {
    "amount": "States the refund amount, and it matches the policy for this order.",
    "timeline": "Says when the refund arrives, as the policy states it.",  # 5 days
    "in_policy": "Promises nothing the policy does not offer.",  # no shipping refund
    "apology": "Apologises once, not more.",  # tone
    "length": "Has at most six sentences.",  # brevity
}
# The reviewer's reply: one verdict per checklist item, with a fix for each failure.
REVIEW_SCHEMA = {
    "type": "object",
    "properties": {"items": {"type": "array", "items": {  # one entry per checklist item
        "type": "object",
        "properties": {"id": {"type": "string", "enum": list(CHECKLIST)},  # which item
                       "passed": {"type": "boolean"},
                       "fix": {"type": "string"}},  # empty when the item passes
        "required": ["id", "passed", "fix"],  # every field, in every entry
        "additionalProperties": False}}},
    "required": ["items"],  # the list itself must be there
    "additionalProperties": False,
}
# The review request: judge each item on its own, and say how to fix each failure.
REVIEW_ASK = (  # sent to either reviewer
    "Review the reply against each checklist item on its own. For every item give "
    "its id, whether the reply passes, and for a failed item a one-line fix that "
    "says what to change (empty when it passes).\n<checklist>\n"
    + "\n".join(f"{item}: {rule}" for item, rule in CHECKLIST.items())  # one per line
    + "\n</checklist>")
# The writer's system prompt carries the policy, so its drafts follow it.
WRITER = ("You write email replies to customers of a small online shop. Follow the "
          "policy exactly, because the support team can't honour anything it does "
          "not offer. Write plain text with no subject line.\n\n" + POLICY)
# The reviewer's system prompt: an outsider who judges only what it is given.
REVIEWER = ("You review customer emails before they are sent. You did not write "
            "them. Judge each reply only against the policy, the order and the "
            "checklist you are given.")


# One model call, optionally with a JSON schema for the reply. The reply is appended to
# the conversation, so the writer keeps its history between passes.
def ask(system: str, messages: list[dict], schema: dict | None = None
        ) -> tuple[str, int]:
    """One call. Appends the full reply to `messages`; returns text and tokens."""
    options = {}
    if schema:  # the reviewer's verdicts come back as JSON that fits the schema
        options["output_config"] = {"format": {"type": "json_schema", "schema": schema}}
    response = client.messages.create(model=MODEL, max_tokens=16000, system=system,
                                      messages=messages, **options)
    if response.stop_reason != "end_turn":  # a cut-off or refused reply isn't used
        raise RuntimeError(f"stopped early: {response.stop_reason}")
    messages.append({"role": "assistant", "content": response.content})  # history
    text = "".join(b.text for b in response.content if b.type == "text")
    return text, response.usage.input_tokens + response.usage.output_tokens


# Step 4: turns the reviewer's JSON into item id -> fix, for the items to revise.
def failures(review: str) -> dict[str, str]:
    """Item id -> fix, for each item that failed or that the reviewer skipped."""
    verdicts = {v["id"].lower(): v for v in json.loads(review)["items"]}  # casing varies
    failed = {}
    for item in CHECKLIST:
        if item not in verdicts:  # a skipped item counts as failed, never as passed
            failed[item] = "not reviewed: check this item"
        elif not verdicts[item]["passed"]:  # a failed item: keep the reviewer's fix
            failed[item] = verdicts[item]["fix"]
    return failed


# One full write-and-review run in the given mode ("self" or "cross"); returns its tokens.
def run(mode: str) -> int:
    # Step 1: the writer's conversation starts with the order and the customer's email.
    writer = [{"role": "user", "content": f"{ORDER}\nCustomer email: {CUSTOMER}\n\n"
               "Write the reply."}]
    draft, tokens = ask(WRITER, writer)  # Step 2: the first draft
    for round_no in range(1, MAX_ROUNDS + 1):  # ↺ review, revise, review again
        # Step 3: review the draft against the checklist, in one of two ways.
        if mode == "self":
            # Steps 6-7 (SELF-REVIEW): the writer's own conversation reviews its draft.
            # Cheap to set up, but it shares every assumption the writer made.
            writer.append({"role": "user", "content": REVIEW_ASK})
            review, used = ask(WRITER, writer, REVIEW_SCHEMA)
        else:
            # Steps 8-9 (CROSS-REVIEW): a fresh context with a reviewer-only system
            # prompt. It sees the policy, the order and the draft, not how the draft
            # was made, so the whole case is sent again.
            fresh = [{"role": "user", "content": f"{POLICY}\n{ORDER}\n<reply>\n"
                      f"{draft}\n</reply>\n\n{REVIEW_ASK}"}]
            review, used = ask(REVIEWER, fresh, REVIEW_SCHEMA)
        tokens += used  # the review's tokens count too
        # Step 4: collect the failed items; stop when none fail or the rounds run out.
        failed = failures(review)
        print(f"  round {round_no}: "
              + (", ".join(f"{i} failed" for i in failed) or "every item passes"))
        if not failed or round_no == MAX_ROUNDS:  # approved, or out of rounds
            break
        # Step 5 (REVISION): the writer applies the fixes for the failed items only.
        fixes = "\n".join(f"- {item}: {fix}" for item, fix in failed.items())
        writer.append({"role": "user", "content": "Revise the reply. Apply these "
                       f"fixes and keep everything else:\n{fixes}"})
        draft, used = ask(WRITER, writer)  # the revised draft, reviewed next round
        tokens += used  # the revision's tokens
    # Approved only if the last review passed every item.
    verdict = "approved" if not failed else f"not approved after {MAX_ROUNDS} rounds"
    print(f"  {verdict}, {tokens} tokens. Draft: {draft[:70]!r}")
    return tokens


# Run both modes on the same case and compare what each cost in tokens.
if __name__ == "__main__":
    cost = {}  # mode -> tokens used
    for mode in ("self", "cross"):
        print(f"{mode}-review")
        try:
            cost[mode] = run(mode)  # steps 1-9 for this mode
        except RuntimeError as exc:  # a call stopped early: report it, go on
            print(f"  {mode}-review stopped: {exc}")
    if len(cost) == 2:  # compare only when both modes finished
        print(f"\nTokens: self-review {cost['self']}, cross-review {cost['cross']}. "
              "Self-review reuses the writer's context; cross-review sends the case "
              "again to a reviewer that did not write the draft.")
