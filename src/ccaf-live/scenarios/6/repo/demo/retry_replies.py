"""For validation/retry.py. FP-118: takes the goods total first, then corrects it. OT-530: the invoice's own sum is
wrong, so an honest second reading gives the same numbers."""

from demo.records import record_replies
from evals.labels import label

DOCS = ("KB-2041", "FP-118", "GS-77", "OT-530")
SCRIPT = record_replies(
    label("KB-2041"),
    label("FP-118", total=90.0), label("FP-118"),
    label("GS-77"),
    label("OT-530"), label("OT-530"))
