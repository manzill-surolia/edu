"""Reads evals/labels.json: the correct record for each document in documents/inbox/, written by a person."""

from __future__ import annotations

import json
from pathlib import Path

LABELS = json.loads((Path(__file__).resolve().parent / "labels.json").read_text(encoding="utf-8"))


def label(doc_id: str, **changes) -> dict:
    """A copy of the right answer, with some fields changed. demo/ builds its scripted replies from this."""
    return json.loads(json.dumps(LABELS[doc_id])) | changes
