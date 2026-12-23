"""The document-analysis subagent: exact numbers from the cities' own PDF files."""

from __future__ import annotations

from subagents.runner import Subagent
from tools.scoped import TOOLS_FOR

DOCUMENT_ANALYSIS = Subagent(
    name="document-analysis",
    description="Reads the cities' own PDF documents: costs, plans, ambulance calls.",
    prompt="You answer from documents you open with read_document. Quote numbers exactly, with the document's url and "
           "publication date.",
    tools=TOOLS_FOR["document-analysis"])
