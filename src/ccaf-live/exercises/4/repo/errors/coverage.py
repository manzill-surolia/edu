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


# We define report_with_gaps(): it runs the team and returns (-> tuple) the report, the errors the coordinator received, who did send a report, and whose work is still missing at the end.
def report_with_gaps(client, question: str, took, log=quiet) -> tuple[dict, list[dict], list[str], set[str]]:
    # We start three records in one line: errors and came_through as empty lists, failed as an empty set.
    errors, came_through, failed = [], [], set()

    # We define run_one(): it runs one Agent call with a deadline on its tools, and returns its tool_result (-> dict).
    def run_one(call) -> dict:
        # partial starts empty for this subagent; with_deadline() puts every tool result into it as it arrives.
        partial: list[dict] = []

        #   Good practice: return a subagent's failure to the coordinator as a tool_result with is_error set, so the model can decide what to do and the other subagents' work survives.

        #   Bad practice: letting one subagent's exception end the whole run: the others' finished reports are thrown away, and the model never gets to choose a retry.

        # Step 4:

        # run_call() runs the subagent with run_tool=with_deadline(partial, took, log), its tools with a time limit; a timeout comes back as an error tool_result with partial in it, not as an exception.
        return run_call(client, call, partial, run_tool=with_deadline(partial, took, log))

    # We define run_calls(): talk() calls it with the Agent calls of one response; it runs them, records what happened and returns the results.
    def run_calls(calls: list) -> list[dict]:
        # run_together(calls, run_one) runs the calls of this response, at the same time with --live, and gives their results in order.
        results = run_together(calls, run_one)

        # We read the errors from the messages the coordinator is about to get (json.loads turns each error's text back into a dict), so the checks test what was sent.
        errors.extend(json.loads(r["content"]) for r in results if r["is_error"])

        # zip() pairs each call with its result, and we note the name of every subagent whose result is not an error.
        came_through.extend(c.input["subagent_type"] for c, r in zip(calls, results) if not r["is_error"])

        # update_failed() changes the set failed: a researcher that reported is taken out, one that failed is added.
        update_failed(failed, calls, results)

        # The results go back to the coordinator, all in one message.
        return results

    #   Good practice: let the coordinator answer with partial results, and give its output schema a required coverage_gaps field, so what is missing is listed apart, not lost in prose.

    #   Bad practice: stopping the whole report because one subagent failed, or naming gaps only in the prose: the reader loses what was found, or misses what was not.

    # Step 5:

    # coordinate() runs the coordinator with this file's PROMPT; output_config=json_format(REPORT_SCHEMA) makes its final reply match REPORT_SCHEMA, with its coverage_gaps field.
    output = coordinate(client, question, run_calls, prompt=PROMPT, output_config=json_format(REPORT_SCHEMA))

    # read_json(output) turns the final reply into the report; errors, came_through and failed are what run_calls(calls) recorded on the way.
    return read_json(output), errors, came_through, failed


#   Good practice: check the gaps in the model's report against the failures your code recorded; don't rely on the model alone to say what it missed.

#   Bad practice: trusting the report's own coverage_gaps: a gap left out looks like full coverage, and the reader can't tell.

# We define unnamed_gaps(): it returns the failed subagents that the report's coverage_gaps leave out, as a sorted list (-> list).
def unnamed_gaps(failed: set[str], gaps: list[dict]) -> list[str]:
    # Step 6:

    # We make a set of the agents the gaps name (the braces are a short for loop), take them away from failed with -, and sort what is left.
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
