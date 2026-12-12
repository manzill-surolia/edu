"""5D.01 · Per-Field Confidence — Beyond a Single Score

Problem: One confidence score per document hides which field is shaky. A messy
scanned invoice may have a clear vendor but a guessed total, yet a single score
means the whole invoice is either trusted or sent to a reviewer.

Solution: The extraction schema asks for a value, a confidence and evidence for
every field, and the prompt gives a rubric for the numbers. Code checks that each
piece of evidence really is in the source. Each field then has its own threshold:
confident fields are accepted automatically and only the uncertain ones go to a
reviewer, so one invoice can be split.

Flow:
  Extract:    rubric + invoice -> value, confidence, evidence per field
  Each field: clamp confidence -> evidence in source? -> meets threshold? -> accept or review ↺
  Report:     count accepted vs review -> print each field's verdict

Run: pip install anthropic, then set ANTHROPIC_API_KEY (or run `ant auth login`).
"""

# Standard library: json parses the structured extraction.
import json

# The Anthropic SDK: the client that sends messages to Claude.
import anthropic

# The model to call, and a client that reads ANTHROPIC_API_KEY from the environment.
MODEL = "claude-opus-5-5"
client = anthropic.Anthropic()

# PER-FIELD THRESHOLDS: set from a validation set (see 5D.02), not by feel.
THRESHOLDS = {"vendor": 0.80, "invoice_number": 0.90, "invoice_date": 0.85,
              "due_date": 0.95, "total": 0.97, "currency": 0.90}  # the total needs most

# One field of the extraction: its value, how sure Claude is, and the text it used.
FIELD = {"type": "object",  # value + confidence + evidence
         "properties": {"value": {"anyOf": [{"type": "string"}, {"type": "null"}]},
                        "confidence": {"type": "number"},  # 0 to 1, per the rubric
                        "evidence": {"type": "string",  # checked against the source
                                     "description": "Exact source text, or ''"}},
         "required": ["value", "confidence", "evidence"],
         "additionalProperties": False}
# The whole extraction: the same FIELD shape for every field that has a threshold.
SCHEMA = {"type": "object", "properties": {f: FIELD for f in THRESHOLDS},
          "required": list(THRESHOLDS), "additionalProperties": False}

# The system prompt: a rubric that says what each confidence range means, so the
# numbers are comparable from field to field and invoice to invoice.
RUBRIC = """\
Extract each field with a confidence between 0 and 1:
- 0.95-1.0: printed clearly and labelled (e.g. "Total due: 1,240.00")
- 0.80-0.94: printed but unlabelled, or one of several candidates
- 0.50-0.79: inferred (e.g. a due date computed from payment terms)
- below 0.5: a guess. Prefer value null with confidence 0.
Evidence is the exact source text you used, copied character for character."""  # rubric

# Two invoices: one clean and labelled, one a messy scan where some fields are guesses.
INVOICES = {  # label -> invoice text
    "clean": """ACME OFFICE SUPPLY LTD
Invoice no: INV-20931      Invoice date: 2026-09-18
Due date: 2026-10-18
Total due: EUR 1,240.00""",  # every field printed and labelled
    "messy scan": """Acme 0ffice Supp1y
lnvoice INV-2O93? dated 18/09
Payment terms: 30 days net
TOTAL 1.24O,0O (EUR?)""",  # OCR errors; the due date has to be inferred
}


# Steps 1-2: one structured call returns a value, confidence and evidence per field.
def extract(text: str) -> dict:
    response = client.messages.create(
        model=MODEL, max_tokens=4000, system=RUBRIC,  # the rubric sets the scale
        output_config={"effort": "low",
                       "format": {"type": "json_schema", "schema": SCHEMA}},  # per field
        messages=[{"role": "user", "content": text}])
    # A cut-off reply can't be parsed, so stop here.
    if response.stop_reason != "end_turn":
        raise RuntimeError(f"stopped early: {response.stop_reason}")
    return json.loads("".join(b.text for b in response.content if b.type == "text"))


# Decides each field on its own: accepted automatically, or sent to review.
def route(fields: dict, source: str) -> tuple[dict, dict]:
    accepted, review = {}, {}  # field -> value, and field -> what the reviewer needs
    for name, f in fields.items():
        conf = max(0.0, min(1.0, f["confidence"]))  # Step 3: clamp to 0-1
        # Step 4 - EVIDENCE CHECK: quoted text that isn't in the source zeroes the score.
        if f["evidence"] and f["evidence"] not in source:
            conf, f["note"] = 0.0, "evidence not found in the source"
        # Step 5: compare with this field's own threshold.
        if f["value"] is not None and conf >= THRESHOLDS[name]:
            accepted[name] = f["value"]  # Step 6: confident, so auto-accepted
        else:  # Step 6: uncertain or unproven, so a reviewer sees it
            review[name] = {**f, "confidence": conf, "threshold": THRESHOLDS[name]}
    return accepted, review


# Extract and route both invoices, and show how each one splits.
if __name__ == "__main__":
    for label, text in INVOICES.items():
        fields = extract(text)  # Steps 1-2
        accepted, review = route(fields, text)  # Steps 3-6, field by field ↺
        # Step 7: how this invoice split.
        print(f"\n{label}: {len(accepted)} auto-accepted, {len(review)} to review")
        # Step 8: one line per field: its verdict, value, confidence and threshold.
        for name, f in fields.items():
            where = "accept" if name in accepted else "REVIEW"
            note = review.get(name, {}).get("note", "")  # why, if the evidence failed
            print(f"  {where:<7}{name:<15}{str(f['value']):<24}"
                  f"conf {f['confidence']:.2f} (needs {THRESHOLDS[name]:.2f}) {note}")
