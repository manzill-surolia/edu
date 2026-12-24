"""
One vehicle claim in, one record out: the call to Claude.

The labelled claims go through here again after a prompt change.
"""

from __future__ import annotations

import json
from dataclasses import replace

from claims.reader import Labelled
from claude_env import MODEL
from extraction.schema import VEHICLE

MAX_TRIES = 2
SHAPE = {"format": {"type": "json_schema", "schema": VEHICLE}}  # structured outputs: the answer is JSON in this shape


def read(response) -> dict | None:
    """The record in a reply. Only a reply that ended normally holds one: with any other stop_reason it can be cut off."""
    if response.stop_reason != "end_turn":
        return None
    texts = [block.text for block in response.content if block.type == "text"]
    try:
        record = json.loads(texts[-1])
    except (IndexError, ValueError):  # an empty reply, or no JSON
        return None
    return record if isinstance(record, dict) else None


def extract(client, text: str, system: str) -> dict:
    """The record of one claim, or {} when Claude gave none. {} has no values, so the claim goes to a person."""
    for _ in range(MAX_TRIES):
        response = client.messages.create(model=MODEL, max_tokens=16000, system=system, output_config=SHAPE,
                                          messages=[{"role": "user", "content": f"<claim>\n{text}\n</claim>"}])
        if (record := read(response)) is not None:
            return record
        if response.stop_reason in ("refusal", "max_tokens", "model_context_window_exceeded"):
            break  # the same request would most likely stop the same way
    return {}


def extract_again(client, claims: list[Labelled], texts: dict[str, str], system: str) -> list[Labelled]:
    # Step 7: Extract all labelled claims again, not only the wrong ones.
    #   Why: an example can also break a claim that was right.
    #   - The truth stays as it is, so old and new records are measured
    #     in the same way.
    return [replace(claim, record=extract(client, texts[claim.claim_id], system)) for claim in claims]
