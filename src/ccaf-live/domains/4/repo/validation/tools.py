"""
The check desk's tools: room for two values that disagree, and ids.

  PAPER       the tool of extraction/tools.py with three more fields:
              the due date, and two for a document that disagrees
              with itself
  DELIVERIES  for page 1 of an invoice read page by page
  CREDITS     for page 2, each credit naming its delivery

All three are strict, so a wrong shape can't come back.
What is left for the checks are wrong values.
"""

from __future__ import annotations

from extraction.tools import DATE_OR_NULL, KIND, NUMBER, SUPPLIER_PAPER, TEXT, TEXT_OR_NULL, VALUES, shape, strict_tool

# Step 5: Give two values for one thing a place of their own.
#   Why: with one field Claude must choose, and the other value is lost.
#   - Both are kept, with the words around them.
#   - conflict_detected tells the code to ask a person.
CONFLICT = {
    "conflict_detected": {"type": "boolean", "description": "true when the document gives two values for one thing, for "
                          "example a total that is not the sum of its lines, or two due dates"},
    "conflicting_values": {"type": "array", "description": "Each of these values, also a sum that you added up. [] without a conflict",
                           "items": shape(where=TEXT | {"description": "The words beside it in the document"}, value=TEXT)},
}

PAPER = strict_tool(
    SUPPLIER_PAPER["name"], SUPPLIER_PAPER["description"], **KIND, **VALUES,
    due_date=DATE_OR_NULL | {"description": "The day by which it has to be paid. null if the document names no day"}, **CONFLICT)

DELIVERIES = strict_tool(
    "record_deliveries", "Records the first page of an invoice: who wrote it, and every delivery.",
    supplier=VALUES["supplier"], invoice_number=VALUES["invoice_number"], invoice_date=VALUES["invoice_date"],
    deliveries={"type": "array", "items": shape(what=TEXT, shop=TEXT, delivered_on=DATE_OR_NULL, amount=NUMBER)})

CREDITS = strict_tool(
    "record_credits", "Records the last page of an invoice: every credit, and the total to pay.",
    credits={"type": "array", "items": shape(
        what=TEXT,
        for_delivery=TEXT_OR_NULL | {"description": "The id of the delivery that this credit is for, such as D7. null if the "
                                     "page doesn't show which one it is"},
        amount=NUMBER | {"description": "The money that comes back, without a minus sign"})},
    stated_total=VALUES["stated_total"])
