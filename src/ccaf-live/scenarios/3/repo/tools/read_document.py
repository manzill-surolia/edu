"""read_document: opens one of the cities' own PDF files by name. A wrong name lists the right ones."""

from __future__ import annotations

from sources import library
from tools.errors import ToolError
from tools.schema import tool

READ_DOCUMENT = tool(
    "read_document",
    "Read one city document by file name: rivermouth-heat-plan.pdf (costs, ambulance calls) or eastvale-budget.pdf "
    "(cost of trees and roofs). It can't search the web.",
    name={"type": "string", "description": "Exact file name"})


def read_document(name: str) -> dict:
    doc = library.document(name)
    if doc is None:
        raise ToolError(errorCategory="validation", isRetryable=False,
                        message=f"No document {name}. Available: {library.document_names()}")
    return doc
