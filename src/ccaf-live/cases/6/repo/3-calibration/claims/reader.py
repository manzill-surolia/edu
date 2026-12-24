"""
Reads the labelled claims and the text of the vehicle claims.

A labelled claim is one that a person has read again. So there are two answers side by side: what Claude recorded with the
old prompt, with a confidence for every field, and the truth.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

HERE = Path(__file__).resolve().parent


@dataclass(frozen=True)
class Labelled:
    claim_id: str
    claim_type: str
    record: dict  # what Claude gave: the fields, "confidence" with a number per field, and maybe "flags"
    truth: dict  # the same fields as a person read them. None: the document doesn't give the value


def read_labelled(sampled: dict[str, list[str]]) -> dict[str, list[Labelled]]:
    """{claim type: its labelled claims}, for exactly the claims in the sample."""
    lines = (HERE / "labelled.jsonl").read_text(encoding="utf-8").splitlines()
    found = {claim.claim_id: claim for claim in (Labelled(**json.loads(line)) for line in lines)}
    if missing := [claim_id for ids in sampled.values() for claim_id in ids if claim_id not in found]:
        raise LookupError(f"not checked by a person yet: {', '.join(missing)}")  # leaving them out would change the numbers
    return {kind: [found[claim_id] for claim_id in ids] for kind, ids in sampled.items()}


def read_vehicle_texts() -> dict[str, str]:
    """{claim id: the claim as text} for the 50 labelled vehicle claims."""
    parts = (HERE / "vehicle_texts.txt").read_text(encoding="utf-8").split("=== ")[1:]
    return {head: body.strip() for head, _, body in (part.partition("\n") for part in parts)}
