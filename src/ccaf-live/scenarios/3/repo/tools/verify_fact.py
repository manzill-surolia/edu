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
    # Step 1: Provide scoped cross-role tools for high-frequency needs: verify_fact checks one value in one known source.
    #
    #   Synthesis has to check numbers all the time, such as whether the heat plan says ambulance calls fell to 289 or to 298; a round trip through the coordinator for each would be slow, and a full search tool would let synthesis go researching.
    #
    #   Good practice: for a check an agent makes often, give it a narrow tool that does just that check, such as one value in one known source, rather than a broad search tool.
    #   Bad practice: sending each small check through the coordinator, or giving it a full search tool: one adds a slow round trip per check, the other lets the agent wander off its job.
    #
    #   So this tool takes only a url the findings already hold and a value, and says whether that exact value is in the source: verify_fact(url, value) runs it.
    # library.source_at(url) looks the url up among our sources; there is no query field, so the tool can't find a new one.
    source = library.source_at(url)
    # A url that isn't one of our sources is refused with ToolError(errorCategory="validation", ...).
    if source is None:
        raise ToolError(errorCategory="validation", isRetryable=False, message=f"{url} is not one of our sources")
    # The value must stand whole in the text: "12" is not found in "412", nor "$90" in "$900".
    whole = rf"(?<![\d.,]){re.escape(value)}(?!\d|[.,]\d)"
    found = re.search(whole, source["text"]) is not None
    # The reply holds the source's text and date too, so synthesis can see what the value refers to.
    return {"found": found, "source_text": source["text"], "published": source["published"]}


VERIFY_FACT = tool(
    "verify_fact",
    "Check one value in a source that is already in your findings, before you use it. Returns whether the exact value "
    "appears, and the source's text so you can check what it refers to. It can't find new sources: return anything "
    "that needs new research as an open question.",
    url={"type": "string", "description": "The finding's url"},
    value={"type": "string", "description": "The value as written, e.g. '1.6 °C' or '$900'"})
