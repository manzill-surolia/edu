"""
S6.6 · The accounts payable ledger: each vendor and document number is posted once

It lives in memory here. A real project would call its accounting system at this point, with the same key.
"""

from __future__ import annotations


class Ledger:
    def __init__(self):
        self.entries: dict[tuple, dict] = {}

    def post(self, record: dict) -> str:
        # Step 6: Post under a key made from the document itself. The same invoice emailed twice, or a job
        # that is run again after a crash, is then skipped the second time. Only the vendor's letters and digits
        # count ("Ltd." is "LTD"). A real ledger keys on the supplier's id from its supplier list, because
        # Claude can write one name two ways ("Ltd" and "Limited").
        key = ("".join(c for c in record["vendor"].lower() if c.isalnum()), record["document_number"])
        if key in self.entries:
            return "already posted, skipped"
        self.entries[key] = {name: value for name, value in record.items() if name != "confidence"}
        return f"posted {record['total']:.2f} {record['currency']}"
