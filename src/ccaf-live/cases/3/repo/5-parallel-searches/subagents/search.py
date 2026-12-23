"""
C3.5 · The web-search subagent: one area or one region, and findings with their sources

It gets one narrow task and one tool. A finding counts only if its source came back from a search of this subagent.
"""

from __future__ import annotations

from backend import library
from subagents.runner import Result, obj, rows, run_subagent

TEXT = {"type": "string"}
SEARCH_TOOL = {
    "name": "search_web", "strict": True,
    "description": "Search the web by keywords. Returns up to 3 sources with id, region, title, publisher, date and text. An "
                   "empty list means that nothing matched: try other words. For sources from one region, name the region.",
    "input_schema": obj(query={**TEXT, "description": "2-8 keywords, for example 'medical devices approval'"})}
FINDINGS = obj(findings={
    "type": "array", "description": "One for each source that fits the task. Empty if there is none",
    "items": obj(claim={**TEXT, "description": "What the source says, in one sentence"},
                 source_id={**TEXT, "description": "For example R-01"})})


def search(client, prompt: str, covers: str) -> Result:
    """One search subagent at work."""
    read: dict[str, dict] = {}  # the sources that came back, by id
    seconds, answered = 0, 0

    def use_tool(name: str, args: object) -> tuple[dict, bool]:
        nonlocal seconds, answered
        query = args.get("query") if isinstance(args, dict) else None
        if name != "search_web" or not isinstance(query, str) or not query.strip():
            return {"error": "Use search_web with a query, as text"}, True
        found, took = library.search(query)
        read.update({source["source_id"]: source for source in found})
        seconds, answered = seconds + took, answered + 1
        return {"sources": found}, False

    reply, stopped = run_subagent(client, "web-search", prompt, FINDINGS, [SEARCH_TOOL], use_tool)
    findings = [{"claim": row["claim"], "source_id": row["source_id"], "region": read[row["source_id"]]["region"], "covers": covers}
                for row in rows(reply, "findings")
                if isinstance(row.get("claim"), str) and isinstance(row.get("source_id"), str) and row["source_id"] in read]
    if not stopped and not answered:
        stopped = "it ended without a search"  # not the same as "nothing found"
    elif not stopped and not findings and rows(reply, "findings"):
        stopped = "it named only sources that no search returned"
    return Result(findings=[] if stopped else findings, stopped=stopped, seconds=seconds)
