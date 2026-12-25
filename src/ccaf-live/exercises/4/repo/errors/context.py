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

# error_context(): builds the dict the coordinator gets for a failed subagent, in place of its report.
#   def error_context(...)  makes a function with this name; run_call() in
#                           coordinator/calls.py and collect() in
#                           findings/collect.py call it
#   agent: str              input: the subagent that failed, "web-search"
#   failure_type: str       input: a short name of the failure, "timeout"
#                           ("refusal", "max_tokens" ...)
#   query: str              input: the query or brief that got no answer,
#                           "fully remote tickets per hour"
#   partial: list[dict]     input: the sources found before it failed,
#                           each with "source", "published" and "text"
#   detail: str = ""        input: the failure in words, "no answer before
#                           the deadline"; "" when it is left out
#   -> dict                 returns the error, as a dict
def error_context(agent: str, failure_type: str, query: str, partial: list[dict], detail: str = "") -> dict:
    # Step 3:

    # NEXT.get() looks up the failure type and gives whether a retry is worth it and what to do instead; a type not in NEXT gets the default RETRY.
    #   NEXT.get(failure_type, RETRY)  the pair for "timeout": RETRY
    #   retryable, alternatives = ...  fills two names from the pair
    retryable, alternatives = NEXT.get(failure_type, RETRY)

    # We start an empty list for the partial results the coordinator gets.
    partial_results = []

    # We go through the sources found before the failure, one at a time, in their order.
    for found in partial:
        # We keep only the source, the date and the text of each one (the braces are a short for loop that makes a dict).
        #   {k: found[k] for k in (...)}  a dict of these three keys only
        #   partial_results.append(...)   adds it at the end of the list
        partial_results.append({k: found[k] for k in ("source", "published", "text")})

    # We return the error as a dict: what failed and whether a retry helps, the query tried, partial_results, and what to do now.
    #   "status": "error"             says this is no report
    #   "is_retryable": retryable     True when a retry may work
    #   "attempted_query": query      "fully remote tickets per hour"
    #   "alternatives": alternatives  what the coordinator can do instead
    return {"status": "error", "failure_type": failure_type, "is_retryable": retryable, "detail": detail,
            "agent": agent, "attempted_query": query,
            "partial_results": partial_results,
            "alternatives": alternatives}
