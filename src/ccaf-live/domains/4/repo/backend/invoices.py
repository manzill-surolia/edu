"""
The documents that came in for Oakrow's shops: the text of each one, and what a person read in it.

Each one is a text file in backend/invoices/. HP-4417 came three times: as a PDF, as a scan of the paper, and in a mail.
`right` is the record a person wrote after reading the document. Without it nobody could say if a prompt reads well.
Two of the documents only look like an invoice. NOT_TO_PAY says what they are. One invoice is for two shops: SHARES says
what each of them pays.
"""

from __future__ import annotations

import re
from pathlib import Path

FOLDER = Path(__file__).resolve().parent / "invoices"
FILES = {path.stem: path for path in sorted(FOLDER.glob("*.txt"))}
FIELDS = ("supplier", "invoice_number", "invoice_date", "total")  # what the pay list needs of every invoice


def right(supplier: str, invoice_number: str, invoice_date: str, total: float) -> dict:
    """The date is the day the invoice was written. The total is what is still to pay, in dollars."""
    return dict(zip(FIELDS, (supplier, invoice_number, invoice_date, total)))


def came_in(layout: str, hard: str, record: dict) -> dict:
    """`hard` is what makes this document easy to read wrongly."""
    return {"layout": layout, "hard": hard, "right": record}


HP_4417 = right("Harbor Paper", "HP-4417", "2026-03-13", 1250.00)  # one invoice, so one record for all three documents
INVOICES = {
    "HP-4417-pdf": came_in("labels", "nothing, every value has a label", HP_4417),
    "HP-4417-scan": came_in("scan", "letters where digits belong", HP_4417),
    "HP-4417-mail": came_in("mail", "four dates in one text", HP_4417),
    "NL-0912": came_in("dots", "the day comes before the month", right("Noordzee Linnen", "0912", "2026-03-04", 930.00)),
    "QC-77": came_in("slip", "a deposit is paid already", right("Quick Courier", "77", "2026-03-17", 40.00)),
    "LC-310": came_in("table", "its total is not the sum of its lines", right("Lantern Cleaning", "LC-310", "2026-03-18", 412.00)),
    "BF-61": came_in("mail", "the amounts stand in a sentence", right("Blum Flowers", "BF-61", "2026-03-20", 133.00)),
    "BL-2204": came_in("two pages", "a credit doesn't say which shop gets it", right("Bright Lamp", "BL-2204", "2026-03-31", 456.00)),
    "PF-9060": came_in("three pages", "its total is on the last page only", right("Pier Freight", "PF-9060", "2026-03-30", 630.00)),
}
SHARES = {"BL-2204": {"Fern & Fig": 376.00, "Tide Books": 80.00}}  # one invoice for two shops, and what each has to pay
NOT_TO_PAY = {  # nobody may pay these: the receipt is paid, and the statement only names an invoice that we have
    "CH-5521": "receipt",
    "HP-ST-03": "statement of account",
}


def printed(po_number: str | None, tax_id: str | None) -> dict:
    return {"po_number": po_number, "tax_id": tax_id}


PRINTED = {  # the shop's order number and the supplier's tax number, as printed. None: the document doesn't have it
    "HP-4417-pdf": printed("FF-203", None), "HP-4417-scan": printed("FF-203", None), "HP-4417-mail": printed("FF-203", None),
    "NL-0912": printed("FF-198", None), "QC-77": printed(None, None), "LC-310": printed(None, "00-7731042"),
    "CH-5521": printed(None, None), "HP-ST-03": printed(None, None), "BF-61": printed(None, None), "BL-2204": printed(None, None),
    "PF-9060": printed(None, None),
}


def text_of(document: str) -> str:
    """The document as it came in. One that doesn't exist is an error, not an empty invoice."""
    if document not in FILES:
        raise LookupError(f"no document {document}")
    return FILES[document].read_text(encoding="utf-8").strip()


def pages_of(document: str) -> list[str]:
    """The pages of a document, for one that is read in parts. A document without page marks is one page."""
    return [page.strip() for page in re.split(r"^-- page \d+ --$", text_of(document), flags=re.M) if page.strip()]
