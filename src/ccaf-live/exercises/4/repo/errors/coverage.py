"""
Runs the research when a subagent times out; the report names the gap.

  - A failure costs only that subagent's work.
  - The report has a field for gaps, checked against what really failed.

Run:
  python -m errors.coverage         scripted replies, no key needed
  python -m errors.coverage --live  real Claude; the slow search is
                                    simulated, so nothing really waits
"""

from __future__ import annotations

import json

from coordinator.calls import run_call
from coordinator.delegate import ROLE, coordinate
from coordinator.loop import AgentStopped, json_format, quiet, read_json, wrap
from coordinator.parallel import run_together
from errors.deadline import with_deadline
from findings.schema import STRING, listing, obj
from sources.library import BY_SOURCE
from subagents.team import RESEARCHERS

TEAM = ROLE + (" Make Agent calls that don't depend on each other in the same response. If a subagent fails, use its "
               "partial_results and follow its alternatives: retry at most once, and only if is_retryable is true. List "
               "every topic you could not cover in coverage_gaps. Never write that there is no evidence for a topic "
               "whose search did not finish.")
PROMPT = TEAM + " Write the report yourself, from the subagents' reports."
GAPS = listing(obj(
    topic=STRING,
    agent={"type": "string", "enum": list(RESEARCHERS)},
    reason={"type": "string", "description": "Why it is missing, for example: the search timed out"}))
SOURCES = {"type": "array", "items": STRING, "description": "Addresses or file names only, exactly as reported"}
REPORT_SCHEMA = obj(statements=listing(obj(text=STRING, sources=SOURCES)), coverage_gaps=GAPS)


def update_failed(failed: set[str], calls: list, results: list[dict]) -> None:
    """Keep the set of researchers whose work is still missing. A retry that worked closes its gap. Failures are added
    last: one in the same response stays open. The code sees agents, not topics: any later report counts as the
    retry."""
    outcome = [(call.input["subagent_type"], result["is_error"]) for call, result in zip(calls, results)
               if call.input["subagent_type"] in RESEARCHERS]
    failed -= {name for name, is_error in outcome if not is_error}
    failed |= {name for name, is_error in outcome if is_error}


def report_with_gaps(client, question: str, took, log=quiet) -> tuple[dict, list[dict], list[str], set[str]]:
    """Run the team. Returns the report, the errors the coordinator received, who did send a report, and whose work is
    still missing at the end."""
    errors, came_through, failed = [], [], set()

    def run_one(call) -> dict:
        partial: list[dict] = []
        # Step 4: Implement error propagation: catch each subagent's failure in run_call() and send it up as its result.
        #
        #   Error propagation means a failure travels up to the one who can decide what to do about it, the coordinator, without stopping the others. If the web-search timeout ended the whole run, the document analyst's report on the survey and the mentoring review would be lost as well.
        #
        #   Good practice: return a subagent's failure to the coordinator as a tool_result with is_error set, so Claude can decide what to do and the other subagents' work survives.
        #   Bad practice: letting one subagent's exception end the whole run: the others' finished reports are thrown away, and Claude never gets to choose a retry.
        #
        #   So each Agent call is carried out by run_call(), which catches its subagent's failure and returns it as that call's tool_result with is_error set; run_one(call) calls run_call(client, call, partial, run_tool).
        # with_deadline(partial, took, log) gives this subagent its tools with a deadline, and partial is where they keep each result.
        # run_call(client, call, partial, run_tool) returns the report, or error_context(...) with is_error when the subagent failed.
        return run_call(client, call, partial, run_tool=with_deadline(partial, took, log))

    def run_calls(calls: list) -> list[dict]:
        results = run_together(calls, run_one)
        # Read the errors from the messages the coordinator is about to get,
        # so the checks test what was sent.
        errors.extend(json.loads(r["content"]) for r in results if r["is_error"])
        came_through.extend(c.input["subagent_type"] for c, r in zip(calls, results) if not r["is_error"])
        update_failed(failed, calls, results)
        return results

    # Step 5: Let the coordinator proceed with partial results, and give its report a field for coverage gaps.
    #
    #   One missing topic is no reason to throw away the others: in the scripted run the coordinator still has the hybrid-trial page that web-search found before it was stopped, and the document analyst's report, so it should answer with them and say plainly that tickets closed per hour is missing. A gap that is only a sentence in the prose is easy to lose.
    #
    #   Good practice: let the coordinator answer with partial results, and give its output schema a required coverage_gaps field, so what is missing is listed apart, not lost in prose.
    #   Bad practice: stopping the whole report because one subagent failed, or naming gaps only in the prose: the reader loses what was found, or misses what was not.
    #
    #   So the coordinator goes on with what it has, and its report must match REPORT_SCHEMA, where coverage_gaps is a field of its own; coordinate(client, question, run_calls, prompt, output_config) runs it.
    # PROMPT tells the coordinator to use partial_results, retry at most once and only if is_retryable, and list every topic it could not cover in coverage_gaps.
    output = coordinate(client, question, run_calls, prompt=PROMPT, output_config=json_format(REPORT_SCHEMA))
    # read_json(output) turns the final reply into the report; errors, came_through and failed are what run_calls(calls) recorded on the way.
    return read_json(output), errors, came_through, failed


def unnamed_gaps(failed: set[str], gaps: list[dict]) -> list[str]:
    # Step 6: Check that the coordinator does annotate the final output with coverage gaps: compare them with the failures.
    #
    #   Claude may forget a gap, or write that there is no evidence for a topic whose search never finished. Code knows better: it recorded which subagents failed, web-search in the scripted run, and can check that each of them is named.
    #
    #   Good practice: check the gaps in Claude's report against the failures your code recorded; don't rely on Claude alone to say what it missed.
    #   Bad practice: trusting the report's own coverage_gaps: a gap left out looks like full coverage, and the reader can't tell.
    #
    #   So code compares the subagents whose work is still missing with the agents named in coverage_gaps, and lists any the report leaves out; unnamed_gaps(failed, gaps) does it.
    # failed comes from update_failed(failed, calls, results). Code can't judge whether a gap's topic is worded right, only that its agent is named.
    return sorted(failed - {gap["agent"] for gap in gaps})


def render_gaps(gaps: list[dict]) -> str:
    lines = [f"    {gap['topic']}\n" + wrap(f"{gap['agent']}: {gap['reason']}", 6) for gap in gaps]
    return "\n".join(["  NOT COVERED", *(lines or ["    nothing: every topic was covered"])])


def main() -> None:
    from claude_env import get_client
    from demo import timeout_replies as demo
    from demo.checks import check
    from explain import explained

    say = explained({
        1: "Each result is saved as it arrives. If the subagent is stopped, its conversation is gone and only this copy is left.",
        2: 'The deadline has passed, so the subagent is stopped. An empty list would say "nothing exists", and nobody knows that.',
        3: "Each field helps the coordinator decide: is a retry worth it, what is missing, what can still be used?",
        4: "One failure costs only one subagent's work. The other reports go back to the coordinator as usual.",
        5: "The coordinator goes on with what it has. Gaps get a field of their own, so they can't get lost in the text.",
        6: "Don't rely on Claude to admit a gap. Code recorded which subagents failed and compares them with the report.",
    })
    client = get_client(demo.SCRIPT)
    report, errors, came_through, failed = report_with_gaps(client, demo.QUESTION, demo.SlowSearch(), log=say)
    for e in errors:
        say(f"[3] {e['agent']} -> coordinator, is_error: true")
        print(f"      failure_type: {e['failure_type']}\n      is_retryable: {json.dumps(e['is_retryable'])}")
        print(f"      attempted_query: {e['attempted_query']}")
        print("      partial_results: " + (", ".join(p["source"] for p in e["partial_results"]) or "none"))
    say(f"[4] reports that came through: {', '.join(came_through) or 'none'}")

    say("[5] report")
    for s in report["statements"]:
        print("\n      ".join([wrap(s["text"], 4), *s["sources"]]))
    print(render_gaps(report["coverage_gaps"]))
    unnamed = unnamed_gaps(failed, report["coverage_gaps"])
    say(f"[6] still failed: {', '.join(sorted(failed)) or 'none'}")
    print(f"      not named in the gaps: {', '.join(unnamed) or 'none'}")

    used = {s for statement in report["statements"] for s in statement["sources"]}
    partial = {p["source"] for e in errors for p in e["partial_results"]}
    check("a subagent timed out", any(e["failure_type"] == "timeout" for e in errors))
    check("the coordinator got failure type, attempted query and partial results",
          all(e["failure_type"] and e["attempted_query"] for e in errors)
          and any(e["partial_results"] for e in errors))
    check("the other subagent's report came through", "document-analyst" in came_through)
    check("the report uses the partial results", bool(partial & used))
    check("every source in the report is a real one", used <= set(BY_SOURCE))
    check("every failed subagent is named in the coverage gaps", bool(failed) and not unnamed)


if __name__ == "__main__":
    try:
        main()
    except AgentStopped as exc:  # real Claude can refuse, or run out of tokens
        raise SystemExit(f"No answer: {exc}")
