"""4C.05 · Validation Loops and Hallucination Prevention

Problem: Refund facts extracted from a customer email can be wrong even when the
JSON is valid: a value the email never states may be made up, the order id may
not exist, or the claim may not fit the order (a SKU it doesn't contain, more
units or more money than it covers). Acting on such facts can refund the wrong
order. Some failures are the model's misreading, but a claim that breaks a
business rule may be the customer's own mistake, and no re-prompt can fix that.

Solution: Refund facts are extracted from a customer email, then checked three
ways: schema (pydantic, which also enforces the ge= bounds the API could not),
grounding (each extracted string appears in the email, the order exists) and
business rules (against the order). Failures go back to Claude with the specific
errors and the source, up to three rounds, asking for a re-check, never for a
value that merely passes. Grounded facts that only break a business rule, or the
best attempt after the last round, go to a person to review.

Flow:
  Each round: extract -> schema check -> grounding check -> rule check -> re-prompt with errors ↺
  Pass:       no errors -> accepted
  Rules only: grounded but breaks a rule -> a person reviews
  Last round: best attempt so far -> a person reviews

Run: pip install anthropic, then set ANTHROPIC_API_KEY (or run `ant auth login`).
"""

# Standard library: json prints each outcome; Literal spells out the closed set of reasons.
import json
from typing import Literal

# The Anthropic SDK, and pydantic for the schema check and the field descriptions.
import anthropic
from pydantic import BaseModel, Field, ValidationError, field_validator

# The model to call, a client that reads ANTHROPIC_API_KEY, and the round limit.
MODEL = "claude-opus-5-5"
client = anthropic.Anthropic()
MAX_ROUNDS = 3  # extraction rounds before a person takes over

# The order system the checks look things up in: items (SKU -> units) and total paid.
ORDERS = {
    "A-1001": {"items": {"SKU-7": 2}, "total": 25.00},  # two lamp shades
    "A-1002": {"items": {"SKU-9": 2, "SKU-7": 1}, "total": 18.50},  # two cables, a shade
}


# The facts to extract. Every field but reason is nullable: null beats a guess.
class RefundFacts(BaseModel):
    order_id: str | None = Field(description="As written in the email, e.g. A-1001.")
    sku: str | None = Field(description="As written in the email, e.g. SKU-7.")
    quantity: int | None = Field(ge=1, description="Units the refund is for.")  # 1 or more
    amount_claimed: float | None = Field(ge=0, description="EUR the customer asks for.")
    reason: Literal["damaged", "wrong_item", "not_delivered", "changed_mind", "other"]

    # Runs before the Literal check, so "Damaged" still validates as "damaged".
    @field_validator("reason", mode="before")
    @classmethod
    def lower(cls, value: object) -> object:
        # ENUM CASING: the API may vary the capitalisation, so normalise first.
        return value.lower() if isinstance(value, str) else value


# The output schema, and a system prompt that asks for null rather than a guess.
SCHEMA = anthropic.transform_schema(RefundFacts)  # ge= moves into the descriptions
SYSTEM = ("You extract refund requests from customer emails for the refunds team. "
          "Copy order ids and SKUs exactly as written. When the email does not state "
          "a value, use null rather than a guess: a guessed order id or amount can "
          "refund the wrong order.")  # why null matters


# Steps 2-4: checks one extraction three ways. Returns the facts (None if the schema
# check failed) and every error found.
def validate(text: str, email: str) -> tuple[dict | None, list[str]]:
    # Step 2 (SCHEMA): pydantic parses the reply and also checks what the API could
    # not enforce (ge=).
    try:
        facts = RefundFacts.model_validate_json(text)
    except ValidationError as exc:  # the reply doesn't fit RefundFacts
        return None, [f"schema: {'.'.join(map(str, e['loc']))}: {e['msg']}"
                      for e in exc.errors()]  # one error per failing field
    errors: list[str] = []
    # Step 3 (GROUNDING): extracted strings must appear in the email (enums are labels,
    # not quotes) and the order must exist. A value not in the source was made up.
    for name in ("order_id", "sku"):  # the values copied from the email
        value = getattr(facts, name)
        if value is not None and value not in email:
            errors.append(f"grounding: {name} {value!r} does not appear in the email")
    order = ORDERS.get(facts.order_id or "")  # None for no id or an unknown one
    if facts.order_id is not None and order is None:
        errors.append(f"grounding: order {facts.order_id} does not exist")
    # Step 4 (BUSINESS RULES): the claim has to fit the order it refers to.
    if order:
        ordered = order["items"].get(facts.sku or "", 0)  # units of this SKU ordered
        if facts.sku and not ordered:
            errors.append(f"rule: {facts.sku} is not in order {facts.order_id}")
        if facts.quantity and ordered and facts.quantity > ordered:  # more than bought
            errors.append(f"rule: quantity {facts.quantity} > {ordered} ordered")
        if facts.amount_claimed and facts.amount_claimed > order["total"]:  # over total
            errors.append(f"rule: amount {facts.amount_claimed} > order total "
                          f"{order['total']}")
    return facts.model_dump(), errors  # the facts, plus every error found


# The validation loop: extract, check, and re-prompt with the errors, up to MAX_ROUNDS.
def extract_refund(email: str) -> dict:
    messages = [{"role": "user", "content": f"<email>\n{email}\n</email>"}]
    best: dict = {"facts": None, "errors": ["no usable attempt"]}  # best attempt so far
    for round_no in range(1, MAX_ROUNDS + 1):  # ↺ one pass per round
        # Step 1: extract, with the schema as the output format.
        response = client.messages.create(
            model=MODEL, max_tokens=16000, system=SYSTEM, messages=messages,
            output_config={"format": {"type": "json_schema", "schema": SCHEMA}},  # schema
        )
        if response.stop_reason in ("refusal", "max_tokens"):  # output not trusted
            print(f"  round {round_no}: {response.stop_reason}, stopping")
            if best["facts"] is None:  # nothing better to hand over: record why
                best["errors"] = [f"stop_reason {response.stop_reason}"]
            break
        # Steps 2-4: run the three checks on the reply.
        text = "".join(b.text for b in response.content if b.type == "text")
        facts, errors = validate(text, email)
        print(f"  round {round_no}: {'; '.join(errors) or 'all checks pass'}")
        # Step 10: keep the attempt with the fewest errors, for the person who reviews it.
        if facts and (best["facts"] is None or len(errors) < len(best["errors"])):
            best = {"facts": facts, "errors": errors}
        if not errors:  # Steps 6-7: every check passes, so the facts are accepted
            return {"status": "accepted", "rounds": round_no, **best}
        if facts and all(error.startswith("rule:") for error in errors):
            # Steps 8-9 (GROUNDED, BUT AGAINST THE RULES): the email really says it,
            # so another round cannot fix it. A person decides now.
            return {"status": "needs review", "rounds": round_no,
                    "facts": facts, "errors": errors}
        # Step 5 (RE-PROMPT): the specific errors and the source, in the same
        # conversation. A failed business rule may be the customer's mistake, not
        # the model's, so ask for a re-check, never for a value that merely passes.
        listed = "\n".join(f"- {error}" for error in errors)
        messages.append({"role": "assistant", "content": response.content})  # its reply
        messages.append({"role": "user", "content": (  # the errors, then the source
            f"Your extraction failed these checks:\n{listed}\n\nRead the email again "
            "and correct any value you misread or that it does not contain. Keep a "  # re-check
            "value the email does state, even if a check fails; the refunds team "
            f"reviews those. Use null for anything it does not give.\n\n<email>\n"
            f"{email}\n</email>")})  # the source again
    return {"status": "needs review", **best}  # Step 11: out of rounds, a person decides


# Two emails: one that passes every check, one that only breaks a business rule.
if __name__ == "__main__":
    for email in (
        # Every fact is in the email and fits order A-1002.
        "Hi, order A-1002 came with two SKU-9 cables, but one is the wrong length. "
        "Please refund that one cable, EUR 3.00. Thanks, Sam",
        # The customer claims more than order A-1001 cost: grounded, so straight to
        # review once the rest checks out.
        "Order A-1001: both SKU-7 lamp shades arrived cracked. I paid EUR 80 for "
        "them and want all of it back. - Dana",
    ):
        print(f"EMAIL: {email[:70]}...")  # which email this is
        print(json.dumps(extract_refund(email), indent=2))  # the outcome and its facts
