"""
Reads the inbox: the claims that came in, who needs each one, and the record a person made of it.

A claim is a text, or a scan as base64 text. A real inbox would hold the PDF files themselves: Claude reads those too.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

HERE = Path(__file__).resolve().parent


@dataclass(frozen=True)
class Claim:
    claim_id: str
    group: str  # "same-day": a reviewer waits for it. "backlog": it goes into a report that is read tomorrow
    text: str = ""
    scan: str = ""  # the image as base64, when the claim is a scan
    media_type: str = ""  # of the scan


def read_inbox() -> list[Claim]:
    """The claims in the order they came in."""
    claims = []
    for entry in json.loads((HERE / "inbox.json").read_text(encoding="utf-8")):
        content = (HERE / "inbox" / entry["file"]).read_text(encoding="utf-8").strip()
        if media_type := entry.get("media_type"):
            claims.append(Claim(entry["claim_id"], entry["group"], scan="".join(content.split()), media_type=media_type))
        else:
            claims.append(Claim(entry["claim_id"], entry["group"], text=content))
    return claims


def read_labels() -> dict[str, dict]:
    """{claim id: the record a person made of it}, to compare with what was saved."""
    return json.loads((HERE / "labels.json").read_text(encoding="utf-8"))
