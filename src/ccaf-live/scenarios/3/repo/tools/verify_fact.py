"""
verify_fact: check one value in a source the team already has.

It can do nothing else: no query, no new sources.
"""

from __future__ import annotations

import re

from sources import library
from tools.errors import ToolError
from tools.schema import tool


def verify_fact(url: str, value: str) -> dict:
    # Step 1: Look for one value in one source the findings already have.
    #   Why: a narrow tool can check a fact, but not go looking for new ones.
    #   - It has no query field.
    source = library.source_at(url)
    if source is None:
        raise ToolError(errorCategory="validation", isRetryable=False, message=f"{url} is not one of our sources")
    whole = rf"(?<![\d.,]){re.escape(value)}(?!\d|[.,]\d)"  # "12" is not in "412", nor "$90" in "$900"
    found = re.search(whole, source["text"]) is not None
    return {"found": found, "source_text": source["text"], "published": source["published"]}


VERIFY_FACT = tool(
    "verify_fact",
    "Check one value in a source that is already in your findings, before you use it. Returns whether the exact value "
    "appears, and the source's text so you can check what it refers to. It can't find new sources: return anything "
    "that needs new research as an open question.",
    url={"type": "string", "description": "The finding's url"},
    value={"type": "string", "description": "The value as written, e.g. '1.6 °C' or '$900'"})
