"""
verify_fact: check one value in a source the team already has.

It can do nothing else: no query, no new sources.
"""

from __future__ import annotations

import re

from sources import library
from tools.errors import ToolError
from tools.schema import tool


#   Good practice: for a check an agent makes often, give it a narrow tool that does just that check, such as one value in one known source, rather than a broad search tool.

#   Bad practice: sending each small check through the coordinator, or giving it a full search tool: one adds a slow round trip per check, the other lets the agent wander off its job.

# We define verify_fact(): it checks whether one value stands in one of our sources, and returns the answer with the source's text and date (-> dict).
def verify_fact(url: str, value: str) -> dict:
    # Step 1:

    # library.source_at(url) looks up our source with that url, or gives None.
    source = library.source_at(url)

    # If source is None (the url isn't one of our sources), we refuse it: raise ToolError(errorCategory="validation", ...).
    if source is None:
        raise ToolError(errorCategory="validation", isRetryable=False, message=f"{url} is not one of our sources")

    # whole is a regex for the value alone: re.escape makes it literal, (?<![\d.,]) bars a digit, dot or comma before it, (?!\d|[.,]\d) a digit or a decimal after it: "12" is not in "412", nor "1" in "1.6".
    whole = rf"(?<![\d.,]){re.escape(value)}(?!\d|[.,]\d)"

    # re.search(whole, source["text"]) looks for it in the source's text; found is True when it matched (is not None).
    found = re.search(whole, source["text"]) is not None

    # We return found with the source's text and date (published) too, so synthesis can see what the value refers to.
    return {"found": found, "source_text": source["text"], "published": source["published"]}


VERIFY_FACT = tool(
    "verify_fact",
    "Check one value in a source that is already in your findings, before you use it. Returns whether the exact value "
    "appears, and the source's text so you can check what it refers to. It can't find new sources: return anything "
    "that needs new research as an open question.",
    url={"type": "string", "description": "The finding's url"},
    value={"type": "string", "description": "The value as written, e.g. '1.6 °C' or '$900'"})
