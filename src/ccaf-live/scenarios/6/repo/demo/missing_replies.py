"""For extraction/missing_values.py: a pro forma without a due date, and a receipt with a bare "$"."""

from demo.records import record_replies
from evals.labels import label

DOCS = ("BS-440", "HH-005518")
SCRIPT = record_replies(*(label(doc_id) for doc_id in DOCS))
