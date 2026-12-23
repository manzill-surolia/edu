"""
E4.4 · What the coordinator is told about a failed subagent

It goes back as the content of the tool_result, with is_error set, in the place
where the report would have been.
"""

from __future__ import annotations


def error_context(agent: str, failure: str, query: str, partial: list[dict]) -> dict:
    # Step 3: The failure as data. Type: is a retry worth it? Query: what exactly is missing? Partial results:
    # what can still be used? Alternatives: what now? "Search failed" would answer none of these.
    return {"status": "error", "failure_type": failure, "agent": agent, "attempted_query": query,
            "partial_results": [{k: p[k] for k in ("source", "published", "text")} for p in partial],
            "alternatives": "Use partial_results. Retry once with a narrower brief, or go on and report the gap."}
