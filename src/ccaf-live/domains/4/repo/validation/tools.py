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

# Step 5: Add "conflict_detected" booleans for inconsistent source data, and keep both values.
#
#   LC-310 prints TOTAL DUE $421.00, but its three lines add up to $412.00. The document disagrees with itself, so no retry can make it right, and with one field Claude must choose, and the other value is lost.
#
#   Good practice: give Claude a conflict flag and room for both values when a document contradicts itself, so it reports the clash instead of picking one.
#   Bad practice: retrying until the record agrees with itself: when the document itself is wrong, every retry fails, or Claude changes a value just to end the error.
#
#   So the record gets a flag and a list of both values with the words beside them, while code still adds up a calculated_total to hold against stated_total: CONFLICT is added to PAPER.
CONFLICT = {
    # Claude sets conflict_detected; when in_conflict(record) is true, file_checked() in validation/check_desk.py hands both_values(record) to a person.
    "conflict_detected": {"type": "boolean", "description": "true when the document gives two values for one thing, for "
                          "example a total that is not the sum of its lines, or two due dates"},
    # conflicting_values keeps each value with the words beside it, so a person sees both and code never picks one.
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
