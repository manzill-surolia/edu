"""
The few-shot examples: one per document format, each with its reason.

These go into the prompt (extraction/few_shot.py).
  - None is a document from documents/inbox/: an example that is also
    a test document would make the score in evals/ meaningless.
"""

from __future__ import annotations


def record(doc_type, vendor, number, issued, due, po, currency, lines, tax, total) -> dict:
    keys = ("description", "quantity", "unit_price", "amount")
    return {"doc_type": doc_type, "doc_type_detail": None, "vendor": vendor, "document_number": number,
            "issue_date": issued, "due_date": due, "po_number": po, "currency": currency,
            "lines": [dict(zip(keys, line)) for line in lines], "tax": tax, "total": total}


# Step 1: Add few-shot examples showing correct extraction from documents with varied formats, each with its reason.
#
#   Supplier documents are unstructured documents: one bill is an email that names its amounts in a sentence, another a till slip with "3 x Coffee @ 1.20", another a table with a discount row. A rule for each is hard to write, but one worked example of each shows Claude how to read it.
#
#   Good practice: give Claude one worked example per kind of input, each with the right answer and the reason, for cases a written rule can't cover well.
#   Bad practice: showing several examples of the same layout only: Claude follows that one pattern and still misreads the formats it never saw.
#
#   So we write three examples, one per format, each with the document, the right record and why that is the answer: record(doc_type, vendor, number, issued, due, po, currency, lines, tax, total) builds each record.
EXAMPLES = [
    # An email: the sent date is the issue date, each item in the sentence is a line, and no invoice number means null.
    {"format": "email", "shows": "amounts inside a sentence, no invoice number",
     "why": "The sent date is the issue date. Each item in the sentence is a line. No number is given, so null.",
     "document": "From: Joe, Alder Gardening\nSent: 3 October 2026\nTwo hedge trims at 40 pounds each and 15 for green "
                 "waste, 95 pounds in total. Please pay by the end of October.",
     "record": record("invoice", "Alder Gardening", None, "2026-10-03", "2026-10-31", None, "GBP",
                      [("Hedge trim", 2, 40.0, 80.0), ("Green waste", 1, 15.0, 15.0)], None, 95.0)},
    # A till slip: "3 x ... @ 1.20" gives the quantity and unit price, and a bare $ is "unclear", not a guess at USD.
    {"format": "receipt", "shows": "quantity @ price on one line, bare $",
     "why": "'3 x ... @ 1.20' is quantity and unit price; the right-hand number is the amount. A bare $ is unclear.",
     "document": "CORNER CAFE\n06 Oct 2026 08:15  #7741\n3 x Coffee @ 1.20      3.60\nTOTAL                 $3.60",
     "record": record("receipt", "Corner Cafe", "7741", "2026-10-06", None, None, "unclear",
                      [("Coffee", 3, 1.2, 3.6)], None, 3.6)},
    # A table: the discount row is a line with a negative amount, so the lines still add up to the total.
    {"format": "table", "shows": "a discount row",
     "why": "A discount row is a line with a negative amount, so the lines still add up to the total.",
     "document": "RIVET & CO   Invoice R-88   Date 2026-10-09   Due 2026-11-08   PO 7655\n"
                 "Item      Qty  Unit   Amount\nBolt M8   100  0.10    10.00\n"
                 "Discount               -1.00\nTOTAL EUR  9.00",
     "record": record("invoice", "Rivet & Co", "R-88", "2026-10-09", "2026-11-08", "7655", "EUR",
                      [("Bolt M8", 100, 0.1, 10.0), ("Discount", None, None, -1.0)], None, 9.0)},
]
