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

    def post(self, record: dict) -> str:
        # Step 6: Integrate with downstream systems: post under a key made from the document itself.
        #
        #   The ledger is the downstream system here, and it can see one document twice: Kestrel Bearings sent invoice KB-2041 a second time, and a job that is run again sends everything again. Paying twice would be a real loss, so a post must be safe to repeat.
        #
        #   Good practice: make every post safe to repeat: key it on the sender and the document number (an id beats a name Claude may spell two ways), and skip keys already posted.
        #   Bad practice: posting each record as it arrives, with no key to check: a bill the supplier sends again, or a job that runs twice, gets paid twice.
        #
        #   So each record is posted under its vendor and its document number, and a key the ledger already has is skipped: post(record) of the Ledger does it.
        # Only the vendor's letters and digits count ("Ltd." is "ltd"). A real ledger keys on the supplier's id from its supplier list: Claude can write one name two ways ("Ltd" and "Limited").
        key = ("".join(c for c in record["vendor"].lower() if c.isalnum()), record["document_number"])
        # The same vendor and number again, such as KB-2041-resent: skipped, not paid twice.
        if key in self.entries:
            return "already posted, skipped"
        # The ledger keeps the record without its confidence, which only the review needed.
        self.entries[key] = {name: value for name, value in record.items() if name != "confidence"}
        return f"posted {record['total']:.2f} {record['currency']}"
