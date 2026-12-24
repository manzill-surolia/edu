"""
What the coordinator is told about a failed subagent.

  - It goes back as the content of the tool_result, with is_error set,
    in the place where the report would have been.
"""

from __future__ import annotations


# Whether a retry is worth it, and what to do instead, by failure type.
#   - A refusal is not retried: the same brief would most likely be
#     refused again.
#   - Time, tokens or rounds that ran out, or a reply that is not JSON,
#     may work with a narrower brief: that is the default.
NEXT = {
    "refusal": (False, "Don't send the same brief again: it would most likely be refused again. Use partial_results "
                       "and report the gap."),
    "no_research": (True, "Run the research subagents first, then call synthesis again."),
}
RETRY = (True, "Use partial_results. Retry once with a narrower brief, or go on and report the gap.")


#   Good practice: report a failure to Claude as structured data: failure type, whether a retry helps, the query tried and partial results, so it can choose its next move.

#   Bad practice: a bare message such as "Search failed": Claude can't tell what is missing or whether a retry is worth it, so it retries blindly or guesses.

def error_context(agent: str, failure_type: str, query: str, partial: list[dict], detail: str = "") -> dict:
    """`failure_type` is a short name ("timeout", "refusal", "max_tokens" ...); `detail` says it in words."""
    # Step 3:

    retryable, alternatives = NEXT.get(failure_type, RETRY)
    # failure_type, attempted_query and partial_results say what failed, what was tried and what can still be used; alternatives, what to do now.
    return {"status": "error", "failure_type": failure_type, "is_retryable": retryable, "detail": detail,
            "agent": agent, "attempted_query": query,
            # Each partial result keeps its source, date and text, so the coordinator can still use it and cite it.
            "partial_results": [{k: p[k] for k in ("source", "published", "text")} for p in partial],
            "alternatives": alternatives}
