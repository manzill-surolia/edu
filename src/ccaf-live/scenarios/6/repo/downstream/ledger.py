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

    # post(): posts one record to the ledger, at most once per key, and says what it did.
    #   def post(...)  makes a function with this name; review/routing.py
    #                  calls it as self.ledger.post(done.record)
    #   self           the Ledger it works on, with its entries
    #   record: dict   input: one accepted record, such as KB-2041 from
    #                  "Kestrel Bearings Ltd", total 174.6, "GBP"
    #   -> str         returns a line: "posted 174.60 GBP", or
    #                  "already posted, skipped"
    def post(self, record: dict) -> str:
        # Step 6:

        # We write the vendor's name in small letters with lower(): "kestrel bearings ltd", so capitals make no difference.
        vendor_lower = record["vendor"].lower()

        # We start an empty list for the letters and digits of that name.
        kept_characters = []

        # We go through the name one character at a time.
        for character in vendor_lower:
            # If the character is a letter or a digit (isalnum()), we keep it; spaces and dots are left out, as the model may write them two ways.
            if character.isalnum():
                kept_characters.append(character)

        # We glue the kept characters into one text with "".join(): "kestrelbearingsltd".
        vendor_key = "".join(kept_characters)

        # The key is a tuple of that name and the document number: ("kestrelbearingsltd", "KB-2041").
        key = (vendor_key, record["document_number"])

        # If the same vendor and number come again, such as KB-2041-resent, we skip the record: it must not be paid twice.
        if key in self.entries:
            return "already posted, skipped"

        # We start an empty dict for the record as the ledger keeps it.
        entry = {}

        # We go through each field's name and value of the record, in their order.
        for name, value in record.items():
            # We keep every field but the confidence (!= "confidence"): only the review needed it, not the ledger.
            if name != "confidence":
                entry[name] = value

        # We keep the entry in the ledger (self.entries) under its key.
        self.entries[key] = entry

        # We return the amount posted, with two decimals (:.2f), and its currency: "posted 174.60 GBP".
        return f"posted {record['total']:.2f} {record['currency']}"
