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


#   Good practice: after changing a prompt, run every labelled item again, not only the ones that were wrong, because a new example can break answers that were right.

#   Bad practice: re-testing only the items that failed: they look fixed, while items the new examples broke go unseen.

# extract_again(): extracts every labelled claim again with a new system prompt, and gives the claims back with their new records.
#   def extract_again(...)  makes a function with this name; main() in
#                           calibration/report.py runs it
#   client                  the connection to the model (scripted replies
#                           without --live)
#   claims: list[Labelled]  input: the 50 labelled vehicle claims
#   texts: dict[str, str]   input: each claim's text by its id:
#                           {"VEH-0001": "Vehicle claim VEH-0001 ..."}
#   system: str             input: the system prompt, with the examples
#   -> list[Labelled]       returns the same claims, each with the record
#                           the model gave this time
def extract_again(client, claims: list[Labelled], texts: dict[str, str], system: str) -> list[Labelled]:
    # Step 7:

    # For each claim, extract() reads its text again, and replace() makes a copy of the claim with that new record.
    #   texts[claim.claim_id]         the claim's text, found by its id
    #   extract(client, ..., system)  the new record: {"claimAmount": ...}
    #   replace(claim, record=...)    a copy of the claim with the new
    #                                 record; the claim itself is unchanged
    #   [... for claim in claims]     a list, one for each claim (a short
    #                                 for loop)
    return [replace(claim, record=extract(client, texts[claim.claim_id], system)) for claim in claims]
