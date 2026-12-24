"""
D4.5 · A document that is too long for one request: a request for each page, and one record of all of them

Each page is read alone and knows nothing of the others. So its request says which page it is, and what stands on another
page is null. join() puts the records together, and the check of Task 4.4 runs on the joined one: only there are all the
lines and the total. For values that point from one page to another, Task 4.4 has ids (validation/passes.py).
"""

from __future__ import annotations

from backend.invoices import pages_of
from backend.store import as_compared
from extraction.request import tool_request
from validation.passes import page_request
from validation.tools import PAPER

ASK_PAGE = """This is page {n} of {of} of one document. Record what is on this page, with one call of the tool. A value that is
not on this page is null."""


def document_request(document: str) -> dict:
    """The body for a whole document: the one of Task 4.4, word for word. A batch needs no other prompt."""
    return tool_request(document, [PAPER])


def page_requests(document: str) -> dict[str, dict]:
    """{custom_id: request} for every page, or {} when there is nothing to cut. Each page gets a custom_id of its own."""
    pages = pages_of(document)
    if len(pages) < 2:
        return {}
    return {f"{document}-page{n}": page_request(document, page, PAPER, ASK_PAGE.format(n=n, of=len(pages)))
            for n, page in enumerate(pages, 1)}


def join(pages: list[dict]) -> dict:
    """One record from the records of the pages, in their order. If two pages name different values, both are kept."""
    whole = {"lines": [line for page in pages for line in page["lines"]]}
    conflicts = [value for page in pages for value in page["conflicting_values"]]
    for field in (f for f in pages[0] if f not in ("lines", "conflict_detected", "conflicting_values")):
        named: dict = {}  # each value that differs -> (the first page that has it, as it is written there)
        for n, page in enumerate(pages, 1):
            if page[field] not in (None, ""):
                named.setdefault(as_compared(page[field]), (n, page[field]))
        whole[field] = next(iter(named.values()))[1] if named else None
        if len(named) > 1:
            conflicts += [{"where": f"{field}, page {n}", "value": str(value)} for n, value in named.values()]
    detected = bool(conflicts) or any(page["conflict_detected"] for page in pages)
    return whole | {"conflict_detected": detected, "conflicting_values": conflicts}
