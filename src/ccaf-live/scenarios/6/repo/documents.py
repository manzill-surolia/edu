"""
Sample documents for every page, and the right answers a person wrote for them. All of it is invented.

DOCUMENTS  id -> text, as it arrives from email or a scanner
LABELS     id -> the correct record (some pages score against these; scripted replies start from them)
"""

from __future__ import annotations

import copy

DOCUMENTS = {
    # A table with a VAT line.
    "KB-2041": """KESTREL BEARINGS LTD
INVOICE KB-2041      Date: 2026-11-12
PO: 7731             Payment due: 2026-12-12
Item                  Qty   Unit    Amount
Deep groove bearing    40   3.20    128.00
Shaft seal             10   1.75     17.50
VAT 20%                              29.10
TOTAL GBP                           174.60""",
    # A till receipt. It prints "$" and nothing that says which dollar.
    "HH-005518": """HARBOUR HARDWARE
14 Nov 2026 09:41  Till 3  #005518
2 x Masking tape @ 2.50     5.00
1 x Paint roller            6.75
TOTAL                     $11.75
CARD ****4410""",
    # An invoice written as an email.
    "TW-1128": """From: Priya, Tidewater Cleaning
Sent: 28 November 2026
Hi, here is what we did in November: three office cleans at 85 euros each, plus a one-off window
clean for 120. So 375 euros all in. No VAT, I'm below the threshold. Could you pay by 15 December?""",
    # Looks like an invoice, but isn't one.
    "BS-440": """BRIGHTWELL SIGNS          PRO FORMA BS-440
Issued 2026-11-20         Offer valid until 2026-12-31
This is not a request for payment.
1 x Shopfront sign      640.00
TOTAL EUR               640.00""",
    # Prints a goods total and a total: easy to pick the wrong one.
    "FP-118": """FENLAND PACKAGING         Invoice FP-118
Date 2026-11-18   PO 7802   Due 2026-12-18
200 x Mailing box @ 0.45     90.00
Goods total                  90.00
VAT 20%                      18.00
Invoice total GBP           108.00""",
    # Never had a purchase order.
    "GS-77": """GREYFRIARS STATIONERY     Invoice GS-77
Date 2026-11-19   Due 2026-12-19   Ordered by phone (Sam)
5 x Copier paper @ 4.20      21.00
Total GBP                    21.00""",
    # The supplier's own arithmetic is wrong: 168 + 20 is 188.
    "OT-530": """OAKLINE TIMBER            Invoice OT-530
Date 2026-11-21   PO 7810   Due 2026-12-21
12 x Oak plank @ 14.00      168.00
1 x Delivery                 20.00
TOTAL GBP                   198.00""",
    # Two pages, separated by a form feed (\f), the way PDF-to-text tools mark a page break.
    "MS-900": """MARLOW SUPPLIES   Invoice MS-900   Page 1 of 2
Date 2026-11-25   PO 7844   Due 2026-12-25
50 x Safety gloves @ 4.00   200.00
20 x Dust mask @ 6.50       130.00
\fMARLOW SUPPLIES   Invoice MS-900   Page 2 of 2
8 x Hard hat @ 25.00        200.00
VAT 20%                     106.00
TOTAL GBP                   636.00""",
    # Two receipts from the same cafe. On the second, faded one the scanner read a digit as "B".
    "MC-2198": """MILL ROAD CAFE
01 Dec 2026 12:44  Table 6  #2198
4 x Lunch special @ 8.50   34.00
TOTAL GBP                  34.00""",
    "MC-2207": """MILL ROAD CAFE
02 Dec 2026 13:20  Table 2  #2207
2 x Lunch special @ 9.40   1B.80
TOTAL GBP                  1B.80""",
}
# The supplier emails KB-2041 again a week later. Same invoice, new document id.
DOCUMENTS["KB-2041-resent"] = DOCUMENTS["KB-2041"]


def _line(description: str, quantity: float | None, unit_price: float | None, amount: float) -> dict:
    return {"description": description, "quantity": quantity, "unit_price": unit_price, "amount": amount}


def _record(doc_type: str, vendor: str, number: str | None, issued: str | None, due: str | None, po: str | None,
            currency: str, lines: list[dict], tax: float | None, total: float, detail: str | None = None) -> dict:
    return {"doc_type": doc_type, "doc_type_detail": detail, "vendor": vendor, "document_number": number,
            "issue_date": issued, "due_date": due, "po_number": po, "currency": currency,
            "lines": lines, "tax": tax, "total": total}


LABELS = {
    "KB-2041": _record("invoice", "Kestrel Bearings Ltd", "KB-2041", "2026-11-12", "2026-12-12", "7731", "GBP",
                       [_line("Deep groove bearing", 40, 3.2, 128.0), _line("Shaft seal", 10, 1.75, 17.5)], 29.1, 174.6),
    "HH-005518": _record("receipt", "Harbour Hardware", "005518", "2026-11-14", None, None, "unclear",
                         [_line("Masking tape", 2, 2.5, 5.0), _line("Paint roller", 1, 6.75, 6.75)], None, 11.75),
    "TW-1128": _record("invoice", "Tidewater Cleaning", None, "2026-11-28", "2026-12-15", None, "EUR",
                       [_line("Office clean", 3, 85.0, 255.0), _line("Window clean", 1, 120.0, 120.0)], None, 375.0),
    "BS-440": _record("other", "Brightwell Signs", "BS-440", "2026-11-20", None, None, "EUR",
                      [_line("Shopfront sign", 1, 640.0, 640.0)], None, 640.0, detail="pro forma invoice"),
    "FP-118": _record("invoice", "Fenland Packaging", "FP-118", "2026-11-18", "2026-12-18", "7802", "GBP",
                      [_line("Mailing box", 200, 0.45, 90.0)], 18.0, 108.0),
    "GS-77": _record("invoice", "Greyfriars Stationery", "GS-77", "2026-11-19", "2026-12-19", None, "GBP",
                     [_line("Copier paper", 5, 4.2, 21.0)], None, 21.0),
    "OT-530": _record("invoice", "Oakline Timber", "OT-530", "2026-11-21", "2026-12-21", "7810", "GBP",
                      [_line("Oak plank", 12, 14.0, 168.0), _line("Delivery", 1, 20.0, 20.0)], None, 198.0),
    "MS-900": _record("invoice", "Marlow Supplies", "MS-900", "2026-11-25", "2026-12-25", "7844", "GBP",
                      [_line("Safety gloves", 50, 4.0, 200.0), _line("Dust mask", 20, 6.5, 130.0),
                       _line("Hard hat", 8, 25.0, 200.0)], 106.0, 636.0),
    "MC-2198": _record("receipt", "Mill Road Cafe", "2198", "2026-12-01", None, None, "GBP",
                       [_line("Lunch special", 4, 8.5, 34.0)], None, 34.0),
    "MC-2207": _record("receipt", "Mill Road Cafe", "2207", "2026-12-02", None, None, "GBP",
                       [_line("Lunch special", 2, 9.4, 18.8)], None, 18.8),
}


def label(doc_id: str, **changes) -> dict:
    """A copy of the right answer, with some fields changed. Scripted replies are built from this."""
    return copy.deepcopy(LABELS[doc_id]) | changes
