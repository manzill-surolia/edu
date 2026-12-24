"""
The desk before: JSON on request, then a schema with no room for truth.

Kept to compare with the new tools on the same documents.
  - No real document goes through them; the tests hold what's wrong.
  - The closed tool gets the same words as the new ones:
    only the schema differs.
"""

from __future__ import annotations

import json

from backend import store
from backend.invoices import FIELDS
from examples.example_desk import file_record
from examples.request import INVOICE_TASK, RECORD, record_request
from extraction.request import Recorded
from extraction.tools import NUMBER, TEXT, misfits, strict_tool

IN_WORDS = INVOICE_TASK + "\nAnswer only with JSON: supplier, invoice_number, invoice_date and total, a number."


#   Good practice: get structured data through a strict tool or the structured outputs format, so the API holds the model to the schema; a line in the prompt holds nothing.

#   Bad practice: relying on "answer only with JSON", as read_by_words does: nothing enforces it, so some replies fail json.loads or give a number as text.

def read_by_words(client, document: str) -> tuple[dict | None, str]:
    # Step 1:

    request = {k: v for k, v in record_request(document, IN_WORDS).items() if k != "output_config"}
    response = client.messages.create(**request)
    if response.stop_reason != "end_turn":
        return None, response.stop_reason
    try:
        # json.loads() fails on a sentence before the JSON or on a missing comma: these are the syntax errors.
        record = json.loads("".join(block.text for block in response.content if block.type == "text"))
    except json.JSONDecodeError as error:
        return None, f"{error.msg}, character {error.pos}"
    # Even valid JSON can have the wrong shape: misfits(RECORD, record) finds a total written as text.
    wrong = misfits(RECORD, record)
    return (None, wrong[0]) if wrong else (record, "")


#   Good practice: leave room in a strict schema for the truth (null for "not there", "other" for a new kind), since the model's answer must fit it even when nothing true does.

#   Bad practice: closing the schema, as CLOSED_TOOL does: missing order numbers come back invented, a statement is filed as an invoice, and every record still passes.

# Step 3:

CLOSED_TOOL = strict_tool(
    "record_invoice", "Records an invoice of a supplier.", kind={"type": "string", "enum": ["invoice", "credit_note"]},
    supplier=TEXT, invoice_number=TEXT, invoice_date=TEXT, total=NUMBER, po_number=TEXT, tax_id=TEXT)


def file_closed(document: str, got: Recorded) -> None:
    """WRONG: whatever is called an invoice goes on the pay list. Nothing in the record says that it is something else."""
    if got.record["kind"].casefold() == "invoice":
        file_record(document, {field: got.record[field] for field in FIELDS})
    else:
        store.hand_over(document, "a credit note")
