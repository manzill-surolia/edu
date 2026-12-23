"""
E4.4 · A subagent times out, and the report says what is missing
Exercise 4 · Design and Debug a Multi-Agent Research Pipeline

WHAT THE EXAM TESTS
  - A failed subagent reports what kind of failure it was, what it was trying, and what it had found so far.
  - With that, the coordinator can choose: retry, try something narrower, or go on with what there is.
  - The final report says where the evidence is thin, and why.

EXAM TRAP
  Two easy ways out, both wrong: returning an empty list as if the search had worked (the report then says
  "no evidence" when nobody looked), or stopping the whole run because one subagent failed.

RUN
  python step4_errors.py          scripted replies, no key needed
  python step4_errors.py --live   real Claude; the slow search is still simulated, so nothing really waits
"""

from __future__ import annotations

import json

import sources
from claude_env import get_client, reply, text, tool_use
from step1_coordinator import agent_call, check, coordinate, json_format, run_subagent, tool_result
from step2_parallel import run_together
from step3_findings import READ_BOTH, STRING, listing, obj

QUESTION = ("Three topics: (1) hybrid work and resignations, (2) fully remote work and tickets closed per hour, "
            "(3) mentoring of new starters in remote teams. What is known about each?")
PROMPT = ("You coordinate a research team. In one response, give web-search a brief covering topics 1 and 2, and "
          "document-analyst a brief covering topics 1 and 3 (council-staff-survey.pdf and mentoring-review.pdf). If a subagent "
          "fails, use its partial_results and retry at most once with a narrower brief. Then write the report yourself. "
          "List every topic you could not cover in coverage_gaps. Never write that there is no evidence for a topic "
          "whose search did not finish.")
DEADLINE = 30  # simulated seconds each subagent may use
FIRST_SEARCH, HANGING_SEARCH = 6, 60  # simulated: the first search answers, every later one in this run hangs


class SubagentTimeout(Exception):
    """Carries the query that got no answer."""


def with_deadline(searches: list[str], partial: list[dict]):
    """The tools for one subagent, with a time limit. `searches` is shared by the whole run, `partial` is its own."""
    used = 0

    def run_tool(name: str, args: dict) -> list[dict]:
        nonlocal used
        if name == "search_web":
            searches.append(args["query"])
            used += FIRST_SEARCH if len(searches) == 1 else HANGING_SEARCH

            # Step 2: Past the deadline, stop this subagent and say which query got no answer. In a real system the
            # trigger is a timeout on the search request or on the Claude call itself.
            if used > DEADLINE:
                print(f"[2] \"{args['query']}\": no answer in {DEADLINE} simulated s")
                raise SubagentTimeout(args["query"])

        output = sources.run_tool(name, args)
        # Step 1: Keep each result the moment it arrives, outside the subagent's conversation. When the
        # subagent is stopped its conversation is gone, and this list is all that is left.
        partial.extend(output)
        print(f"[1] {name} returned {len(output)} source(s), kept")
        return output

    return run_tool


def error_context(agent: str, failure: str, query: str, partial: list[dict]) -> dict:
    # Step 3: The failure as data. Type: is a retry worth it? Query: what exactly is missing? Partial results:
    # what can still be used? "Search failed" would answer none of these.
    return {"status": "error", "failure_type": failure, "agent": agent, "attempted_query": query,
            "partial_results": [{k: p[k] for k in ("source", "published", "text")} for p in partial],
            "options": "Use partial_results. Retry once with a narrower brief, or go on and report the gap."}


REPORT_SCHEMA = obj(
    statements=listing(obj(text=STRING, sources=listing(STRING))),
    coverage_gaps=listing(obj(topic=STRING, agent={"type": "string", "enum": ["web-search", "document-analyst"]},
                              reason={"type": "string", "description": "Why it is missing, for example: the search timed out"})))


def run(client) -> tuple[dict, list[dict], list[str]]:
    """The whole pipeline. Returns the report, the errors the coordinator received and the reports that came through."""
    errors, reports, searches = [], [], []

    def run_one(call) -> dict:
        name, partial = call.input["subagent_type"], []
        # Step 4: Each failure is caught here, per subagent, so it costs only that subagent's work. The other
        # reports go back as usual, and is_error marks the failed one for Claude.
        try:
            report = run_subagent(client, name, call.input["prompt"], run_tool=with_deadline(searches, partial))
        except SubagentTimeout as exc:
            return tool_result(call, error_context(name, "timeout", str(exc), partial), failed=True)
        except RuntimeError as exc:  # a refusal, max_tokens or the round limit
            return tool_result(call, error_context(name, str(exc), call.input["prompt"], partial), failed=True)
        reports.append(name)
        return tool_result(call, report)

    def run_calls(calls: list) -> list[dict]:
        results = run_together(calls, run_one)
        # Read the errors from the messages the coordinator is about to get, so the checks test what was sent.
        errors.extend(json.loads(r["content"]) for r in results if r["is_error"])
        return results

    # Step 5: The coordinator carries on with what it has. The report has its own field for gaps, so what is
    # missing can't get lost in the prose.
    output = coordinate(client, QUESTION, run_calls, prompt=PROMPT, output_config=json_format(REPORT_SCHEMA))
    return json.loads(output), errors, reports


# ---- Scripted Claude ----
REPORT = {
    "statements": [
        {"text": "Hybrid staff resign less often: 28% less in a trial, 25% less in a staff survey.",
         "sources": ["https://example.org/studies/hybrid-trial", "council-staff-survey.pdf"]},
        {"text": "New starters in fully remote teams received 20% less written feedback.", "sources": ["mentoring-review.pdf"]}],
    "coverage_gaps": [{"topic": "Fully remote work and tickets closed per hour", "agent": "web-search",
                       "reason": "The search timed out, so it is unknown whether studies exist."}]}
SCRIPT = [
    reply("tool_use",
          agent_call("c1", "web-search", "Resignations and output",
                     "Two topics, one search each: hybrid work and resignations; fully remote work and tickets closed per hour."),
          agent_call("c2", "document-analyst", "Survey and mentoring review",
                     "Read council-staff-survey.pdf (resignations) and mentoring-review.pdf (new starters). Give source and date.")),
    reply("tool_use", tool_use("w1", "search_web", {"query": "hybrid trial staff resigned"})),
    reply("tool_use", tool_use("w2", "search_web", {"query": "fully remote tickets per hour"})),
    READ_BOTH,
    reply("end_turn", text("- Staff at home two or more days a week resigned 25% less often. council-staff-survey.pdf, 2025-01-20\n"
                           "- New starters in fully remote teams received 20% less written feedback. mentoring-review.pdf, 2024-09-05")),
    reply("end_turn", text(json.dumps(REPORT))),
]


def main() -> None:
    report, errors, reports = run(get_client(SCRIPT))
    for e in errors:
        print(f"[3] {e['agent']} -> coordinator, is_error: true")
        print(f"      failure_type: {e['failure_type']}\n      attempted_query: {e['attempted_query']}")
        print("      partial_results: " + (", ".join(p["source"] for p in e["partial_results"]) or "none"))
    print(f"[4] reports that came through: {', '.join(reports) or 'none'}")

    print("[5] report")
    for s in report["statements"]:
        print(f"      {s['text']}\n        " + "\n        ".join(s["sources"]))
    print("      NOT COVERED")
    for gap in report["coverage_gaps"]:
        print(f"      {gap['topic']}\n        {gap['agent']}: {gap['reason']}")

    # Step 6: Compare the gaps in the report with the failures the code recorded. Don't rely on the model
    # to admit a gap: the code knows which subagents failed. It can't judge whether the topic is worded right.
    failed = {e["agent"] for e in errors}
    named = {g["agent"] for g in report["coverage_gaps"]}
    print(f"[6] failed: {', '.join(sorted(failed)) or 'none'}; named in the gaps: {', '.join(sorted(named)) or 'none'}")

    used = {s for statement in report["statements"] for s in statement["sources"]}
    partial = {p["source"] for e in errors for p in e["partial_results"]}
    check("a subagent timed out", any(e["failure_type"] == "timeout" for e in errors))
    check("the coordinator got failure type, query and partial results",
          all(e["failure_type"] and e["attempted_query"] for e in errors) and any(e["partial_results"] for e in errors))
    check("the other subagent's report came through", "document-analyst" in reports)
    check("the report uses the partial results", bool(partial & used))
    check("every failed subagent is named in the coverage gaps", bool(failed) and failed <= named)


if __name__ == "__main__":
    main()
