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

# CONFLICT: two more fields, for a document that gives two values for one thing.
#   "conflict_detected"   true or false: does the document disagree
#                         with itself? With true, file_checked()
#                         hands both values to a person
#   "conflicting_values"  a list with each of the values, [] without
#                         a conflict
#   "items": shape(...)   what each entry of the list has: two fields
#   where=TEXT | {...}    a text, the words beside the value: "TOTAL
#                         DUE"; | adds the description to TEXT
#   value=TEXT            the value itself, as a text: "$421.00"
CONFLICT = {
    "conflict_detected": {"type": "boolean", "description": "true when the document gives two values for one thing, for "
                          "example a total that is not the sum of its lines, or two due dates"},
    "conflicting_values": {"type": "array", "description": "Each of these values, also a sum that you added up. [] without a conflict",
                           "items": shape(where=TEXT | {"description": "The words beside it in the document"}, value=TEXT)},
}

# PAPER: the tool of extraction/tools.py, with three more fields.
#   strict_tool(...)               builds a tool whose input must fit
#                                  its schema exactly
#   SUPPLIER_PAPER["name"]         the same name: record_supplier_paper
#   SUPPLIER_PAPER["description"]  and the same description
#   **KIND, **VALUES               passes their fields as named
#                                  arguments: kind, supplier, lines ...
#   due_date=DATE_OR_NULL | {...}  new: the day to pay by, or null;
#                                  | adds the description
#   **CONFLICT                     new: the two fields made above
PAPER = strict_tool(
    SUPPLIER_PAPER["name"], SUPPLIER_PAPER["description"], **KIND, **VALUES,
    due_date=DATE_OR_NULL | {"description": "The day by which it has to be paid. null if the document names no day"}, **CONFLICT)

# DELIVERIES: the tool for page 1 of an invoice that is read page by page.
#   "record_deliveries"                the tool's name
#   "Records the first ..."            its description, for the model
#   supplier=VALUES["supplier"]        the head of the invoice: these three
#                                      fields are the same as in PAPER
#   deliveries={"type": "array", ...}  a list of deliveries
#   shape(what=TEXT, ...)              what each delivery has: what, shop,
#                                      delivered_on, amount
DELIVERIES = strict_tool(
    "record_deliveries", "Records the first page of an invoice: who wrote it, and every delivery.",
    supplier=VALUES["supplier"], invoice_number=VALUES["invoice_number"], invoice_date=VALUES["invoice_date"],
    deliveries={"type": "array", "items": shape(what=TEXT, shop=TEXT, delivered_on=DATE_OR_NULL, amount=NUMBER)})

# CREDITS: the tool for page 2, where each credit names its delivery.
#   "record_credits"                   the tool's name
#   "Records the last ..."             its description, for the model
#   credits={"type": "array", ...}     a list of credits
#   shape(what=TEXT, ...)              what each credit has: three fields
#   for_delivery=TEXT_OR_NULL | {...}  the id of its delivery, "D2", or
#                                      null when the page doesn't show it
#   amount=NUMBER | {...}              the money back, without a minus
#   stated_total=VALUES[...]           the total to pay, as in PAPER
CREDITS = strict_tool(
    "record_credits", "Records the last page of an invoice: every credit, and the total to pay.",
    credits={"type": "array", "items": shape(
        what=TEXT,
        for_delivery=TEXT_OR_NULL | {"description": "The id of the delivery that this credit is for, such as D7. null if the "
                                     "page doesn't show which one it is"},
        amount=NUMBER | {"description": "The money that comes back, without a minus sign"})},
    stated_total=VALUES["stated_total"])
