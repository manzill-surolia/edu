"""4C.06 · Validation Gates and Retry Strategy

Problem: Extracting supplier invoices fails in different ways. The API itself
can fail (a 429, a 5xx, no response), a reply can stop early or break the
schema, strings can hold non-standard formats (a US date, "$" for a currency,
"sku-12"), and well-formed data can still be wrong for the business (lines that
don't add up, a date in the future). One retry policy for all of them either
gives up too soon or lets one kind of failure use up the attempts meant for
another, and retries nobody logs hide what happened.

Solution: Supplier invoices pass three validation gates: schema, format and
semantic. Each layer has its own action and budget: schema and format failures
re-prompt with the error, a semantic failure is retried once and then escalated
to a person, and API errors back off with full jitter (SDK retries are off, so
the attempts don't multiply). A refusal is escalated at once. Every attempt is
logged.

Flow:
  Each try:   call the API -> schema gate -> format gate -> semantic gate -> re-prompt with errors ↺
  API errors: 429, 5xx or no response -> back off with jitter -> retry, up to 4 tries
  Passed:     every gate passes -> accepted
  Escalate:   budget spent or refusal -> human review queue

Run: pip install anthropic, then set ANTHROPIC_API_KEY (or run `ant auth login`).
"""

# Standard library: logging records every attempt; random and time give the backoff.
import logging
import random
import re  # the format gate's patterns
import time
from collections import Counter  # retries per layer, and outcomes per run
from datetime import date  # today's date, for the "not in the future" rule

# The Anthropic SDK, its Message type, and pydantic for the schema gate.
import anthropic
from anthropic.types import Message
from pydantic import BaseModel, Field, ValidationError

# The model to call.
MODEL = "claude-opus-5-5"
# SDK retries off: this code owns the API retry policy, and two stacked retry
# loops would multiply the attempts (see 1D.04).
client = anthropic.Anthropic(max_retries=0)

# Every attempt is logged, one line each, so no retry happens unseen.
logging.basicConfig(level=logging.INFO, format="%(message)s")
log = logging.getLogger("gates")

# RETRY BUDGETS, one per layer, so one kind of failure can't use up another's.
BUDGETS = {"fix": 2, "semantic": 1}  # fix = schema and format re-prompts
API_BUDGET = 4  # attempts per call when the API itself fails
ACCEPTED: dict = {}  # invoices that passed every gate
REVIEW_QUEUE: list[dict] = []  # HUMAN ESCALATION: a real system writes to a queue

# 301 is clean, 302 has non-standard formats, 303 doesn't add up, 304 is dated next
# year (computed, so the demo keeps working).
INVOICES = {
    "INV-301": "Lumen, 14.09.2026: 4x SKU-7 = 50.00, 2x SKU-9 = 16.00; total 66.00 EUR",  # ok
    "INV-302": "Northwind, Sept 12 2026: sku-12, qty 10 @ $3.20 = $32.00; total $32.00",
    "INV-303": "Lumen, 2026-09-20: 3x SKU-7 = 37.50; total 40.00 EUR",  # 37.50 vs 40.00
    "INV-304": f"Acme Boxes, {date.today().year + 1}-01-05: 100x SKU-4 = 40.00 GBP; "
               "total 40.00 GBP",  # dated next year
}
# The system prompt sets the formats, and says not to fix the supplier's arithmetic.
SYSTEM = ("You extract supplier invoices for a small online shop's accounts team. "
          "Write dates as YYYY-MM-DD, currencies as ISO codes, SKUs as SKU-<number>. "
          "Copy amounts as stated and don't fix the supplier's arithmetic: a total "
          "that doesn't add up is for a person to see.")  # the semantic gate catches it


# One invoice line. pydantic adds the check the API can't: quantity > 0.
class Line(BaseModel):
    sku: str
    quantity: int = Field(gt=0)  # the API can't enforce gt; pydantic does
    line_total: float


# The whole invoice, as the schema gate expects it.
class Invoice(BaseModel):
    supplier: str
    invoice_date: str  # the format gate checks YYYY-MM-DD
    currency: str  # the format gate checks a 3-letter code
    # ENUM CASING isn't guaranteed ("Invoice"): accept any str, normalise later.
    kind: str = Field(json_schema_extra={"enum": ["invoice", "credit_note"]})
    lines: list[Line]
    total: float


# The schema sent to the API, and the format gate's pattern for each checked field.
SCHEMA = anthropic.transform_schema(Invoice)  # moves gt into a description
FORMATS = {"invoice_date": r"\d{4}-\d{2}-\d{2}", "currency": r"[A-Z]{3}",
           "sku": r"SKU-\d+"}


# Steps 6-8: one API call, retried with full-jitter backoff when the API itself fails.
def call_api(messages: list[dict]) -> Message:
    attempt = 0
    while True:  # Step 8: retry, at most API_BUDGET attempts in all
        attempt += 1  # counts every try, the first one included
        try:
            # The extraction call, with the invoice schema as the output format.
            return client.messages.create(
                model=MODEL, max_tokens=16000, system=SYSTEM, messages=messages,  # history
                output_config={"format": {"type": "json_schema", "schema": SCHEMA}},
            )
        except (anthropic.APIStatusError, anthropic.APIConnectionError) as exc:
            # Step 6 (TRANSIENT): 429, any 5xx, or no response at all. Other 4xx fail again.
            transient = isinstance(exc, (anthropic.RateLimitError,
                                         anthropic.APIConnectionError))
            if not (transient or exc.status_code >= 500) or attempt == API_BUDGET:
                raise  # not worth retrying, or out of attempts: the caller sees it
            # Step 7: wait a random time up to an exponential cap, so many clients
            # don't all retry at the same moment.
            delay = random.uniform(0, min(30.0, 2.0**attempt))  # FULL JITTER
            log.warning("  api attempt %d: %s, retry in %.1fs", attempt,
                        type(exc).__name__, delay)
            time.sleep(delay)


# Steps 2-4: runs the three gates in order and stops at the first that fails.
def check(response: Message) -> tuple[str, list[str], Invoice | None]:
    """Run the gates in order: the gate that failed (or "all"), why, the invoice."""
    # Step 2 (SCHEMA GATE): only a normal end_turn is complete; pydantic adds quantity > 0.
    if response.stop_reason != "end_turn":
        return "schema", [f"stopped early: {response.stop_reason}"], None
    text = "".join(b.text for b in response.content if b.type == "text")  # the JSON
    try:
        inv = Invoice.model_validate_json(text)  # types, required fields, quantity > 0
    except ValidationError as exc:
        return "schema", [f"{e['loc']}: {e['msg']}" for e in exc.errors()], None
    # Step 3 (FORMAT GATE): the schema guarantees types, not what a string holds.
    inv.kind = inv.kind.lower()  # normalise the enum's casing
    values = [("invoice_date", inv.invoice_date), ("currency", inv.currency)]
    values += [("sku", line.sku) for line in inv.lines]  # every line's SKU too
    errors = [f"{name} {value!r} does not match {FORMATS[name]}"
              for name, value in values if not re.fullmatch(FORMATS[name], value)]
    if errors:  # fix the formats before judging what the values mean
        return "format", errors, inv
    # Step 4 (SEMANTIC GATE): well-formed data that is still wrong for the business.
    lines = sum(line.line_total for line in inv.lines)  # what the lines add up to
    if abs(lines - inv.total) > 0.01:
        errors.append(f"lines add up to {lines:.2f}, total says {inv.total:.2f}")
    if inv.invoice_date > date.today().isoformat():  # ISO dates sort as strings
        errors.append(f"invoice date {inv.invoice_date} is in the future")
    return ("semantic" if errors else "all"), errors, inv


# Runs one invoice through the gates, re-prompting within each layer's budget, and
# escalates to the review queue once a budget is spent.
def process(invoice_id: str, text: str) -> str:
    messages = [{"role": "user", "content": f"Extract this invoice:\n{text}"}]
    retries: Counter = Counter()  # retries used so far, per layer
    for attempt in range(1, sum(BUDGETS.values()) + 2):  # ↺ the first try plus retries
        response = call_api(messages)  # Step 1: call the API (with its own retries)
        gate, errors, invoice = check(response)  # Steps 2-4: the gates, in order
        log.info("%s attempt %d: gate=%s outcome=%s", invoice_id, attempt, gate,
                 "; ".join(errors) or "passed")  # every attempt is logged
        if not errors:  # Steps 9-10: every gate passed, so the invoice is accepted
            ACCEPTED[invoice_id] = invoice
            return "passed first try" if attempt == 1 else "passed after retry"
        layer = "semantic" if gate == "semantic" else "fix"  # whose budget this spends
        retries[layer] += 1
        # Step 11: a refusal is not a format problem: re-prompting won't fix it. A
        # layer that has spent its budget stops too.
        if response.stop_reason == "refusal" or retries[layer] > BUDGETS[layer]:
            break
        # Step 5 (RE-PROMPT WITH THE ERROR): the model sees its output and what was wrong.
        messages += [{"role": "assistant", "content": response.content}, {
            "role": "user", "content": f"The {gate} check failed: {'; '.join(errors)}."
            " Check the invoice again and correct anything you misread."}]
    # Step 12 (HUMAN ESCALATION): the invoice, the gate it failed and why, for a person.
    REVIEW_QUEUE.append({"invoice": invoice_id, "gate": gate, "why": errors})
    return "escalated"


# Run every invoice, then summarise the outcomes, the accepted invoices and the queue.
if __name__ == "__main__":
    outcomes = Counter(process(i, text) for i, text in INVOICES.items())  # all four
    # How many invoices ended each way.
    print("\nSummary")
    for outcome in ("passed first try", "passed after retry", "escalated"):
        print(f"  {outcome:20} {outcomes[outcome]}")
    # The invoices that passed every gate.
    for invoice_id, inv in ACCEPTED.items():
        print(f"  accepted {invoice_id}: {inv.kind}, {inv.total:.2f} {inv.currency}")
    # What a person has to look at, and which gate sent it there.
    print("Human review queue")
    for item in REVIEW_QUEUE:
        print(f"  {item['invoice']} ({item['gate']}): {'; '.join(item['why'])}")
