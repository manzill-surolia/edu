"""
E4.2 · Two subagents at once, and the time it saves
Exercise 4 · Design and Debug a Multi-Agent Research Pipeline

WHAT THE EXAM TESTS
  - Parallel subagents come from ONE coordinator response that holds several Agent (Task) calls.
  - One call per response is sequential, however fast your code is: the next call isn't written until the last
    result is back.
  - All results go back together, in one user message, each with its own tool_use_id.

EXAM TRAP
  Sending work in parallel when one part needs the other's output. Synthesis needs the findings, so it can never
  go in the same response as the research.

RUN
  python step2_parallel.py          scripted replies and a simulated clock
  python step2_parallel.py --live   real Claude, real seconds
"""

from __future__ import annotations

import time

from claude_env import LIVE, get_client, reply, text, tool_use
from step1_coordinator import agent_call, check, coordinate, run_subagent, tool_result

QUESTION = "How does fully remote work change output on service desks, and how does it change the mentoring of new starters?"
PROMPT = ("You coordinate a research team. Give web research to web-search and internal files to document-analyst, one brief "
          "each, with everything the subagent needs. If two briefs don't depend on each other, make both Agent calls in the "
          "same response. Then answer from the reports yourself in three sentences, with sources and dates.")

# The clock for the scripted run. These seconds are made up; only a --live run measures anything real.
SIMULATED = {"coordinator turn": 4, "web-search": 20, "document-analyst": 14, "synthesis": 10}


def run_together(calls: list, run_one) -> list[dict]:
    """Run every call of one response at the same time. Results come back in the order of the calls."""
    # Step 3: Asking for two calls at once is Claude's part; running them at once is yours. Threads fit because
    # each call only waits for the network. The scripted run has no network, so it goes one by one.
    if LIVE and len(calls) > 1:
        from concurrent.futures import ThreadPoolExecutor

        with ThreadPoolExecutor(max_workers=len(calls)) as pool:
            return list(pool.map(run_one, calls))
    return [run_one(call) for call in calls]


def measure(client, **extra) -> tuple[float, list[int], list[bool]]:
    """One run of the team: seconds taken, Agent calls in each response, and whether each result set was complete."""
    batches, complete, simulated = [], [], SIMULATED["coordinator turn"]
    started = time.perf_counter()

    def run_one(call) -> dict:
        try:
            return tool_result(call, run_subagent(client, call.input["subagent_type"], call.input["prompt"]))
        except RuntimeError as exc:
            return tool_result(call, str(exc), failed=True)

    def run_calls(calls: list) -> list[dict]:
        nonlocal simulated
        # Step 4: One list with a result for every call. step1's loop sends it as a single user message.
        # Leave one out and the API rejects the next request.
        results = run_together(calls, run_one)
        batches.append(len(calls))
        complete.append([r["tool_use_id"] for r in results] == [c.id for c in calls])
        print(f"[4]   {len(calls)} call(s) in the response, {len(results)} result(s) sent back")

        # Calls that run together cost as much as the slowest one, not their sum. Then the coordinator reads the results.
        simulated += max(SIMULATED[c.input["subagent_type"]] for c in calls) + SIMULATED["coordinator turn"]
        return results

    coordinate(client, QUESTION, run_calls, prompt=PROMPT, **extra)
    return (time.perf_counter() - started if LIVE else simulated), batches, complete


# ---- Scripted Claude: the same two briefs, first in two responses, then in one ----
WEB = agent_call("c1", "web-search", "Output on service desks",
                 "Find studies on how fully remote work changes tickets closed per hour. Give source and date.")
DOCS = agent_call("c2", "document-analyst", "Mentoring of new starters",
                  "Read mentoring-review.pdf. Report what it says about feedback for new starters, with the date.")
WEB_WORK = [reply("tool_use", tool_use("w1", "search_web", {"query": "fully remote tickets per hour"})),
            reply("end_turn", text("- 9% more tickets per hour. https://example.com/reports/remote-output, 2024-11-18\n"
                                   "- 6% fewer tickets per hour. https://example.org/data/service-desk-panel, 2025-06-02"))]
DOCS_WORK = [reply("tool_use", tool_use("d1", "read_document", {"name": "mentoring-review.pdf"})),
             reply("end_turn", text("- 20% less written feedback for new starters. mentoring-review.pdf, 2024-09-05"))]
ANSWER = reply("end_turn", text("Two studies disagree on output: 9% more tickets per hour (example.com/reports/remote-output, 2024-11-18) "
                                "and 6% fewer (example.org/data/service-desk-panel, 2025-06-02). New starters received 20% less "
                                "written feedback (mentoring-review.pdf, 2024-09-05)."))
ONE_BY_ONE = [reply("tool_use", WEB), *WEB_WORK, reply("tool_use", DOCS), *DOCS_WORK, ANSWER]
AT_ONCE = [reply("tool_use", WEB, DOCS), *WEB_WORK, *DOCS_WORK, ANSWER]


def main() -> None:
    unit = "s" if LIVE else " simulated s"

    # Step 1: The baseline. This switch allows at most one tool call per response, so the second
    # subagent can't start before the first has reported back.
    print("[1] sequential run: at most one call per response")
    slow, slow_batches, slow_ok = measure(get_client(ONE_BY_ONE),
                                          tool_choice={"type": "auto", "disable_parallel_tool_use": True})

    # Step 2: The same prompt and the same code without the switch. The prompt asks for independent briefs in
    # one response, and Claude can now do that.
    print("[2] parallel run: several calls per response allowed")
    fast, fast_batches, fast_ok = measure(get_client(AT_ONCE))

    # Step 3 is in run_together() above.
    ran = "at the same time" if LIVE else "counted as running at the same time"
    print(f"[3] largest group {ran}: {max(fast_batches, default=0)} subagents")

    # Step 5: Compare. The saving has two parts: the research takes as long as the slowest subagent, and the
    # coordinator needs one turn less.
    print(f"[5] sequential {slow:.0f}{unit}, parallel {fast:.0f}{unit}: {100 * (slow - fast) / slow:.0f}% less")
    if not LIVE:
        s = SIMULATED
        turn, web, docs = s["coordinator turn"], s["web-search"], s["document-analyst"]
        print(f"      sequential = {turn}+{web}+{turn}+{docs}+{turn}\n      parallel   = {turn}+max({web},{docs})+{turn}")
        print("      The seconds are made up. Use --live to measure.")

    check("sequential: never more than one Agent call per response", max(slow_batches, default=0) == 1)
    check("parallel: several Agent calls in a single response", max(fast_batches, default=0) >= 2)
    check("every call got its own result, in one message", all(slow_ok + fast_ok))
    check("the parallel run took less time", fast < slow)


if __name__ == "__main__":
    main()
