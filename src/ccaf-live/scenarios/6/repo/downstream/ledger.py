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

    #   Good practice: make every post safe to repeat: key it on the sender and the document number (an id beats a name Claude may spell two ways), and skip keys already posted.

    #   Bad practice: posting each record as it arrives, with no key to check: a bill the supplier sends again, or a job that runs twice, gets paid twice.

    def post(self, record: dict) -> str:
        # Step 6:

        key = ("".join(c for c in record["vendor"].lower() if c.isalnum()), record["document_number"])
        # The same vendor and number again, such as KB-2041-resent: skipped, not paid twice.
        if key in self.entries:
            return "already posted, skipped"
        # The ledger keeps the record without its confidence, which only the review needed.
        self.entries[key] = {name: value for name, value in record.items() if name != "confidence"}
        return f"posted {record['total']:.2f} {record['currency']}"
