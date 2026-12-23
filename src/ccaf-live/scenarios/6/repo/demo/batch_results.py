"""For batch/nightly.py: a stand-in for client.messages.batches, with the same calls and result shapes as the SDK.
You give it one dict per batch: custom_id -> what happened to that request."""

from types import SimpleNamespace

from claude_env import reply, tool_use
from demo.records import record_replies
from evals.labels import label

SURE = {"vendor": 0.98, "document_number": 0.98, "total": 0.98}  # made up; see review/calibration.py


def succeeded(record: dict | None = None, stop_reason: str = "tool_use") -> SimpleNamespace:
    blocks = [tool_use("t1", "record_document", record | {"confidence": SURE})] if record else []
    return SimpleNamespace(type="succeeded", message=reply(stop_reason, *blocks))


def errored(kind: str, message: str) -> SimpleNamespace:
    # The details sit two levels down: result.error is the response, result.error.error the error itself.
    return SimpleNamespace(type="errored", error=SimpleNamespace(error=SimpleNamespace(type=kind, message=message)))


def expired() -> SimpleNamespace:
    return SimpleNamespace(type="expired")


class ScriptedBatches:
    def __init__(self, rounds: list[dict]):
        self._rounds = iter(rounds)
        self._batches: dict[str, list] = {}

    def create(self, requests: list[dict]) -> SimpleNamespace:
        outcomes = next(self._rounds)
        batch_id = f"batch_{len(self._batches) + 1}"
        # Reversed on purpose: real results can come back in any order.
        self._batches[batch_id] = [SimpleNamespace(custom_id=r["custom_id"], result=outcomes[r["custom_id"]])
                                   for r in reversed(requests)]
        return SimpleNamespace(id=batch_id, processing_status="in_progress")

    def retrieve(self, batch_id: str) -> SimpleNamespace:
        return SimpleNamespace(id=batch_id, processing_status="ended")

    def results(self, batch_id: str):
        return iter(self._batches[batch_id])


NIGHT = ("KB-2041", "FP-118", "GS-77", "HH-005518", "TW-1128", "MS-900")
LINES = label("MS-900")["lines"]
# Batch 1 has four kinds of outcome; batch 2 holds only what failed, with its fix. FP-118 worked as a request, but its
# record has the goods total instead of the invoice total. RETRIES has the reply to the ordinary call that fixes it.
SCRIPT = [
    {"KB-2041": succeeded(label("KB-2041")), "FP-118": succeeded(label("FP-118", total=90.0)), "GS-77": expired(),
     "HH-005518": succeeded(label("HH-005518")), "TW-1128": succeeded(stop_reason="max_tokens"),
     "MS-900": errored("invalid_request_error", "prompt is too long")},
    {"GS-77": succeeded(label("GS-77")), "TW-1128": succeeded(label("TW-1128")),
     "MS-900-p1": succeeded(label("MS-900", lines=LINES[:2], tax=None, total=None)),
     "MS-900-p2": succeeded(label("MS-900", lines=LINES[2:], issue_date=None, due_date=None, po_number=None))},
]
RETRIES = record_replies(label("FP-118", confidence=SURE))
