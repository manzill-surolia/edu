"""
The accounts payable ledger: each vendor and document number posts once.

It lives in memory here.
  - A real project would call its accounting system at this point,
    with the same key.
"""

from __future__ import annotations


# The downstream system: the ledger that accepted records are posted to.
# Made as Ledger() and called as self.ledger.post(done.record) in review/routing.py.
class Ledger:
    def __init__(self):
        self.entries: dict[tuple, dict] = {}

    #   Good practice: make every post safe to repeat: key it on the sender and the document number (an id beats a name the model may spell two ways), and skip keys already posted.

    #   Bad practice: posting each record as it arrives, with no key to check: a bill the supplier sends again, or a job that runs twice, gets paid twice.

    # We define post(): it posts one record to the ledger, at most once per key, and gives back a line saying what happened (-> str).
    def post(self, record: dict) -> str:
        # Step 6:

        # The key is the vendor's name in lower case (lower()), kept to its letters and digits (isalnum(), glued by join), plus the document number, so spaces, dots and capitals make no difference.
        key = ("".join(c for c in record["vendor"].lower() if c.isalnum()), record["document_number"])

        # The same vendor and number again, such as KB-2041-resent, is skipped, not paid twice.
        if key in self.entries:
            return "already posted, skipped"

        # The ledger keeps the record under its key without its confidence, which only the review needed (the braces are a short for loop that builds a dict).
        self.entries[key] = {name: value for name, value in record.items() if name != "confidence"}

        # We report the amount posted, with two decimals (:.2f), and its currency.
        return f"posted {record['total']:.2f} {record['currency']}"
