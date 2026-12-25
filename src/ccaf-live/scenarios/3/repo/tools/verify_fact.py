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

# verify_fact(): checks whether one value stands in one of our sources, and gives the answer with the source's text and date.
#   def verify_fact(...)  makes a function with this name; call_tool() in
#                         tools/scoped.py runs it when synthesis asks
#   url: str              input: a source the team already has,
#                         "https://example.org/cool-roofs-eastvale"
#   value: str            input: the value as written, "2.1 °C"
#   -> dict               returns found, and the source's text and date
def verify_fact(url: str, value: str) -> dict:
    # Step 1:

    # library.source_at(url) looks up our source with that url; it gives None when we have no such source.
    source = library.source_at(url)

    # If source is None (the url isn't one of our sources), we refuse the call with a ToolError: the tool checks known sources only, it never goes looking for new ones.
    if source is None:
        raise ToolError(errorCategory="validation", isRetryable=False, message=f"{url} is not one of our sources")

    # whole is a regex (a search pattern) for the value alone, so "12" is not found in "412", nor "1" in "1.6".
    #   rf"..."           a raw f-string: \d stays, {...} is filled in
    #   re.escape(value)  the value with its special signs made literal
    #   (?<![\d.,])       no digit, dot or comma right before it
    #   (?!\d|[.,]\d)     no digit, nor a dot or comma and a digit, after it
    whole = rf"(?<![\d.,]){re.escape(value)}(?!\d|[.,]\d)"

    # We look for the value in the source's text; found is True when it is there.
    #   re.search(whole, ...)  looks for the pattern; None if it is absent
    #   source["text"]         the source's text
    #   ... is not None        True when the search found it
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
