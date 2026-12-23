"""The team as one table: the names the coordinator uses, and the definition behind each name."""

from __future__ import annotations

from subagents import document_analysis, synthesis, web_search

AGENTS = {
    "web-search": web_search.AGENT,
    "document-analyst": document_analysis.AGENT,
    "synthesis": synthesis.AGENT,
}
RESEARCHERS = ("web-search", "document-analyst")  # these two bring findings, synthesis combines them
