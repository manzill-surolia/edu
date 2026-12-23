"""
S6.6 · The accounts payable ledger: posting the same invoice twice does no harm

It lives in memory here. A real project would call its accounting system at this point, with the same key.
"""

from __future__ import annotations


class Ledger:
    def __init__(self):
        self.entries: dict[tuple, dict] = {}

    def post(self, record: dict) -> str:
        # Step 6: Post under a key made from the document itself. The same invoice emailed twice, or a job
        # that is run again after a crash, then can't be paid twice.
        key = (record["vendor"].lower(), record["document_number"])
        if key in self.entries:
            return "already posted, skipped"
        self.entries[key] = {name: value for name, value in record.items() if name != "confidence"}
        return f"posted {record['total']:.2f} {record['currency']}"
