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


#   Good practice: report a failure to the model as structured data: failure type, whether a retry helps, the query tried and partial results, so it can choose its next move.

#   Bad practice: a bare message such as "Search failed": the model can't tell what is missing or whether a retry is worth it, so it retries blindly or guesses.

# We define error_context(): it builds the dict the coordinator gets for a failed subagent; `failure_type` is a short name ("timeout", "refusal", "max_tokens" ...), and `detail` says it in words.
def error_context(agent: str, failure_type: str, query: str, partial: list[dict], detail: str = "") -> dict:
    # Step 3:

    # NEXT.get() looks up the failure type and gives whether a retry is worth it and what to do instead; a type not in NEXT gets the default RETRY.
    retryable, alternatives = NEXT.get(failure_type, RETRY)

    # We return the error as a dict: what failed and whether a retry helps, the query tried, partial_results (each keeps source, date and text; the braces are a short for loop), and what to do now.
    return {"status": "error", "failure_type": failure_type, "is_retryable": retryable, "detail": detail,
            "agent": agent, "attempted_query": query,
            "partial_results": [{k: p[k] for k in ("source", "published", "text")} for p in partial],
            "alternatives": alternatives}
