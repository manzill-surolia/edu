"""1D.03 · Error Detection — Identifying Failures Before They Cascade

Problem: A refund pipeline has Claude extract a request from a free-text email,
writes it to the ledger, then confirms. With no checks between the stages, one
bad extraction cascades: a malformed order id, an amount larger than the order or
the wrong currency moves real money, and a ledger write that didn't land is still
confirmed to the customer.

Solution: A validation gate between stages (extract, apply, confirm). Output
validation checks the extracted values beyond the schema, sanity checks compare
them with the real order, and state verification reads the ledger back after the
write. Each gate raises GateError and logs pass or fail as JSON with the stage
name. The pipeline fails fast, so a bad extraction never reaches the ledger.

Flow:
  Extract:    email -> Claude fills the refund schema -> output validation -> sanity checks
  Apply:      write to the ledger -> read it back to verify
  Confirm:    every gate passed -> return the refund line
  Gate fails: log stage + reason -> raise GateError -> stop before the next stage

Run: pip install anthropic, then set ANTHROPIC_API_KEY (or run `ant auth login`).
"""

# Standard library: json for structured logs and parsing, logging for the gate log,
# re to check the order id's format.
import json
import logging
import re

# The Anthropic SDK: the client that sends messages to Claude.
import anthropic

# The model to call, and a client that reads ANTHROPIC_API_KEY from the environment.
MODEL = "claude-opus-5-5"
client = anthropic.Anthropic()

# Every gate writes one log line, so a failure says where the pipeline stopped.
logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
log = logging.getLogger("refund-pipeline")

# What the shop really knows: the orders, and the ledger refunds are written to.
ORDERS = {
    "A-1001": {"total": 42.00, "currency": "USD"},  # the real total and currency
    "A-1002": {"total": 95.00, "currency": "USD"},
}
LEDGER: dict[str, dict] = {}  # refund_id -> row

# The shape Claude's extraction must have. The schema fixes the shape, not the values.
SCHEMA = {
    "type": "object",
    "properties": {
        "order_id": {"type": "string"},  # e.g. A-1001
        "amount": {"type": "number"},  # what the customer asks for
        "currency": {"type": "string", "enum": ["USD", "EUR", "GBP"]},  # one of three
        "reason": {"type": "string"},  # why they want the refund
    },
    "required": ["order_id", "amount", "currency", "reason"],  # every field present
    "additionalProperties": False,  # and nothing else
}


# Raised by any gate. It carries the stage, so the caller can say where the run stopped.
class GateError(Exception):
    def __init__(self, stage: str, reason: str) -> None:
        super().__init__(reason)  # the message is the reason
        self.stage = stage  # where the pipeline stopped


# Logs a gate that passed.
def passed(stage: str) -> None:  # structured logs: one JSON object per gate
    log.info(json.dumps({"stage": stage, "gate": "pass"}))


# Step 9: logs a failed gate with its stage and reason, and builds the error to raise.
def failed(stage: str, reason: str) -> GateError:
    log.error(json.dumps({"stage": stage, "gate": "fail", "reason": reason}))
    return GateError(stage, reason)  # Step 10: every gate does `raise failed(...)`


# ---------------------------------------------------------------- stage 1: extract
def extract(email: str) -> dict:
    """Stage 1: Claude turns a free-text email into a structured refund request."""
    # Step 2: Claude fills the refund schema from the email.
    response = client.messages.create(
        model=MODEL,
        max_tokens=4000,  # a short JSON reply
        system="Extract the refund request from this customer email. Copy the "
        "order id and the amount the customer asks for exactly as written.",
        output_config={"effort": "low",  # a simple task
                       "format": {"type": "json_schema", "schema": SCHEMA}},
        messages=[{"role": "user", "content": email}],  # Step 1: the customer's email
    )
    # Anything but end_turn (max_tokens, say) means the JSON may be cut off: stop here.
    if response.stop_reason != "end_turn":
        raise failed("extract", f"stop_reason={response.stop_reason}")
    # The JSON arrives as the text block; parse it into a dict.
    return json.loads("".join(b.text for b in response.content if b.type == "text"))


# ---------------------------------------------------------------- gates
# Step 3: the first gate, between extract and apply.
def check_output(req: dict) -> None:
    """OUTPUT VALIDATION: the schema fixed the shape; now check the values."""
    # The order id must look like A-1234.
    if not re.fullmatch(r"A-\d{4}", req["order_id"]):
        raise failed("output", f"order id {req['order_id']!r} is not like A-1234")
    # The amount must be positive, with at most two decimals.
    if req["amount"] <= 0 or round(req["amount"], 2) != req["amount"]:
        raise failed("output", f"amount {req['amount']} is not a money value")
    if not req["reason"].strip():  # a refund needs a reason
        raise failed("output", "no reason given")
    passed("output")  # every value checks out


# Step 4: the second gate. The values are well formed; do they match the real order?
def check_sanity(req: dict) -> None:
    """SANITY CHECKS: does the request make sense against what we know?"""
    order = ORDERS.get(req["order_id"])  # the order as the shop records it
    if order is None:
        raise failed("sanity", f"order {req['order_id']} does not exist")
    # The refund must be in the order's currency and no more than its total.
    if req["currency"] != order["currency"]:
        raise failed("sanity", f"currency {req['currency']} != {order['currency']}")
    if req["amount"] > order["total"]:  # can't refund more than was paid
        raise failed("sanity", f"amount {req['amount']} > order total {order['total']}")
    passed("sanity")  # the request fits the order


# ---------------------------------------------------------------- stage 2: apply
# Step 5: the only stage that changes anything. It runs only after both gates pass.
def apply_refund(req: dict) -> str:
    """Stage 2: write the refund to the ledger."""
    refund_id = f"R-{len(LEDGER) + 1:04d}"  # R-0001, R-0002, ...
    LEDGER[refund_id] = {k: req[k] for k in ("order_id", "amount", "currency")}
    return refund_id


# Step 6: the third gate, after the write.
def verify_state(refund_id: str, req: dict) -> None:
    """STATE VERIFICATION: read the ledger back; a write that "worked" may not have."""
    row = LEDGER.get(refund_id)  # read back what was actually stored
    if row is None:
        raise failed("state", f"{refund_id} is missing after the write")
    # The stored row must match the request that passed the gates.
    if row["amount"] != req["amount"] or row["order_id"] != req["order_id"]:
        raise failed("state", f"{refund_id} holds {row}, expected {req}")
    passed("state")  # the ledger holds what we meant to write


# ---------------------------------------------------------------- pipeline
# The whole run: each stage, then its gate. Any gate raises and stops the run there.
def pipeline(email: str) -> str:
    req = extract(email)  # steps 1-2: email in, structured request out
    check_output(req)  # FAIL FAST: each gate stops the run before the next stage
    check_sanity(req)  # steps 3-4 pass before any money moves
    refund_id = apply_refund(req)  # step 5
    verify_state(refund_id, req)  # step 6
    # Steps 7-8 (stage 3): confirm, only once every gate has passed.
    return f"{refund_id}: {req['amount']:.2f} {req['currency']} on {req['order_id']}"


# Two customer emails: a valid request, and one asking for more than the order cost.
EMAILS = {
    "good": "Hi, order A-1001 came with a chipped mug. Please refund the $18.50.",  # passes
    "bad": "Order A-1002 never arrived after three weeks. Refund me $240 USD today.",
}

# Run both emails; a GateError says which gate stopped the bad one.
if __name__ == "__main__":
    for label, email in EMAILS.items():
        try:
            print(f"{label}: refunded {pipeline(email)}")  # every stage and gate
        except GateError as e:  # Step 11: stopped before the next stage
            print(f"{label}: stopped at the {e.stage} gate ({e})")
    print("ledger:", LEDGER)  # only the good refund was written
