"""For review/routing.py. The confidence numbers are made up; real ones need the check in review/calibration.py."""

from demo.records import record_replies
from evals.labels import label


def sure(vendor: float, document_number: float, total: float) -> dict:
    return {"vendor": vendor, "document_number": document_number, "total": total}


DOCS = ("KB-2041", "FP-118", "MC-2198", "MC-2207", "OT-530", "KB-2041-resent")
SCRIPT = record_replies(
    label("KB-2041", confidence=sure(0.99, 0.98, 0.97)),
    label("FP-118", total=90.0, confidence=sure(0.98, 0.98, 0.95)),  # the goods total, then the right one
    label("FP-118", confidence=sure(0.98, 0.98, 0.96)),
    label("MC-2198", confidence=sure(0.98, 0.97, 0.98)),
    *[label("MC-2207", confidence=sure(0.97, 0.96, 0.93))] * 2,  # 1B.80 isn't 18.80, so the checks ask again
    *[label("OT-530", confidence=sure(0.99, 0.99, 0.97))] * 2,  # the supplier's sum is wrong both times
    label("KB-2041", confidence=sure(0.99, 0.98, 0.97)))
