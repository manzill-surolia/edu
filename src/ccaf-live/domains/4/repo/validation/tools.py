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

#   Good practice: give the model a conflict flag and room for both values when a document contradicts itself, so it reports the clash instead of picking one.

#   Bad practice: retrying until the record agrees with itself: when the document itself is wrong, every retry fails, or the model changes a value just to end the error.

# Step 5:

# CONFLICT lets the model set conflict_detected and list each value with the words beside it; when in_conflict(record) is true, file_checked() hands both_values(record) to a person.
CONFLICT = {
    "conflict_detected": {"type": "boolean", "description": "true when the document gives two values for one thing, for "
                          "example a total that is not the sum of its lines, or two due dates"},
    "conflicting_values": {"type": "array", "description": "Each of these values, also a sum that you added up. [] without a conflict",
                           "items": shape(where=TEXT | {"description": "The words beside it in the document"}, value=TEXT)},
}

# PAPER is the strict tool of extraction/tools.py, same name and description, with due_date and the CONFLICT fields added (`**` passes a dict as named arguments).
PAPER = strict_tool(
    SUPPLIER_PAPER["name"], SUPPLIER_PAPER["description"], **KIND, **VALUES,
    due_date=DATE_OR_NULL | {"description": "The day by which it has to be paid. null if the document names no day"}, **CONFLICT)

# DELIVERIES, for page 1: the head of the invoice and every delivery (what, shop, delivered_on, amount), as a strict tool.
DELIVERIES = strict_tool(
    "record_deliveries", "Records the first page of an invoice: who wrote it, and every delivery.",
    supplier=VALUES["supplier"], invoice_number=VALUES["invoice_number"], invoice_date=VALUES["invoice_date"],
    deliveries={"type": "array", "items": shape(what=TEXT, shop=TEXT, delivered_on=DATE_OR_NULL, amount=NUMBER)})

# CREDITS, for page 2: every credit with the id of its delivery (for_delivery, null if the page doesn't show it), and the stated total.
CREDITS = strict_tool(
    "record_credits", "Records the last page of an invoice: every credit, and the total to pay.",
    credits={"type": "array", "items": shape(
        what=TEXT,
        for_delivery=TEXT_OR_NULL | {"description": "The id of the delivery that this credit is for, such as D7. null if the "
                                     "page doesn't show which one it is"},
        amount=NUMBER | {"description": "The money that comes back, without a minus sign"})},
    stated_total=VALUES["stated_total"])
