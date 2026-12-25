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

# Names for the types below, from the inside out.
# One invoice as a dict: {"supplier": "Harbor Paper", "total": 1250.0, ...}
InvoiceRecord = dict

# What one reply gave: (the record, "") or (None, why it can't be used).
ReadReply = tuple[InvoiceRecord | None, str]


#   Good practice: get structured data through a strict tool or the structured outputs format, so the API holds the model to the schema; a line in the prompt holds nothing.

#   Bad practice: relying on "answer only with JSON", as read_by_words does: nothing enforces it, so some replies fail json.loads or give a number as text.

# read_by_words(): asks for JSON in words only, and reads the reply by hand.
#   def read_by_words(...)  makes a function with this name
#   client                  the connection to the model
#   document: str           input: the document's name, "LC-310"
#   -> ReadReply            returns two things: the record or None, and why
#                           there is no record ("" when there is one)
def read_by_words(client, document: str) -> ReadReply:
    # Step 1:

    # The request for one document, without the part that enforces JSON.
    #   record_request(...)      builds the request's body, a dict
    #   IN_WORDS                 the instructions, which ask for JSON
    #   .items()                 the dict's pairs: a key and its value
    #   for k, v in ...          takes each pair apart into two names
    #   if k != "output_config"  leaves out the key that holds the schema
    #   {k: v for ...}           a new dict of the pairs that are kept
    request = {k: v for k, v in record_request(document, IN_WORDS).items() if k != "output_config"}

    # We send the request to the model and keep its reply in response.
    #   client.messages.create(...)  makes one call to the model
    #   **request                    passes each key as a named argument:
    #                                model=..., system=..., messages=...
    response = client.messages.create(**request)

    # If the reply didn't end by itself ("end_turn"), we don't read it: return A, B gives back no record and the stop_reason, such as "max_tokens".
    if response.stop_reason != "end_turn":
        return None, response.stop_reason

    # We try to read the reply's text as JSON; nothing has made sure that it is.
    try:
        # json.loads() fails on a sentence before the JSON or on a missing comma: these are the syntax errors.
        #   response.content         the blocks of the reply
        #   for block in ...         goes through the blocks
        #   if block.type == "text"  keeps only the blocks that hold text
        #   block.text               the text of one block
        #   "".join(...)             joins the texts, with nothing between
        #   json.loads(...)          reads that text as JSON: here, a dict
        record = json.loads("".join(block.text for block in response.content if block.type == "text"))

    # If json.loads() fails (json.JSONDecodeError, named error here), we return no record and what broke where: "Expecting value, character 0".
    except json.JSONDecodeError as error:
        return None, f"{error.msg}, character {error.pos}"

    # Even valid JSON can have the wrong shape: misfits(RECORD, record) finds a total written as text.
    wrong = misfits(RECORD, record)

    # We return one of two pairs: no record and why, or the record.
    #   A if wrong else B  A when wrong has anything in it, else B
    #   (None, wrong[0])   no record, and the first thing that is wrong
    #   (record, "")       the record, and no reason
    return (None, wrong[0]) if wrong else (record, "")


#   Good practice: leave room in a strict schema for the truth (null for "not there", "other" for a new kind), since the model's answer must fit it even when nothing true does.

#   Bad practice: closing the schema, as CLOSED_TOOL does: missing order numbers come back invented, a statement is filed as an invoice, and every record still passes.

# Step 3:

# CLOSED_TOOL: the strict tool of the desk before, with no room for a gap.
#   strict_tool(...)           builds a strict tool, a dict (see tools.py)
#   "record_invoice"           the tool's name
#   "Records an invoice ..."   its description, which the model reads
#   kind={..., "enum": [...]}  a text field with two allowed values only:
#                              "invoice" and "credit_note"
#   supplier=TEXT              a field that must hold a text, never null;
#                              invoice_number and invoice_date likewise
#   total=NUMBER               a field that must hold a number
#   po_number=TEXT             an order number must be there, printed or not
#   tax_id=TEXT                the same for the supplier's tax number
CLOSED_TOOL = strict_tool(
    "record_invoice", "Records an invoice of a supplier.", kind={"type": "string", "enum": ["invoice", "credit_note"]},
    supplier=TEXT, invoice_number=TEXT, invoice_date=TEXT, total=NUMBER, po_number=TEXT, tax_id=TEXT)


def file_closed(document: str, got: Recorded) -> None:
    """WRONG: whatever is called an invoice goes on the pay list. Nothing in the record says that it is something else."""
    if got.record["kind"].casefold() == "invoice":
        file_record(document, {field: got.record[field] for field in FIELDS})
    else:
        store.hand_over(document, "a credit note")
