"""
E4.2 · Two subagents at once, and the time it saves
Domain 1 · Agentic Architecture & Orchestration (27%)

WHAT THE EXAM TESTS
  - Parallel subagents come from ONE coordinator response that holds
    several Agent (exam: Task) calls.
  - One call per response is sequential, however fast your code is:
    Claude writes the next call only after it has read the last result.
  - All results go back together, in one user message, each with its own
    tool_use_id.
  - The research then takes as long as the slowest subagent, not as long
    as all of them added up.

KEY IDEAS
  - Asking for two calls at once is Claude's part. Running them at once
    is your code's part (the Agent SDK does it for you).
  - Distractor: "emit the Task calls in separate turns, the SDK overlaps
    them". Wrong on the exam: each call waits for the last result.
    (Today the SDK runs subagents in the background by default, so there
    they can overlap.)
  - Distractor: "start synthesis in the same response, to save another
    turn". Wrong: it needs the findings, and they are not there yet.
    Only independent work can run in parallel.
  - Distractor: "give the subagents a faster model to cut the total
    time". Wrong: each step gets shorter, but they still run one after
    the other.

RUN
  python -m coordinator.parallel         scripted, simulated clock
  python -m coordinator.parallel --live  real Claude, real seconds
"""

from __future__ import annotations

import time
from dataclasses import dataclass

from claude_env import LIVE
from coordinator.calls import run_call
from coordinator.delegate import ROLE, coordinate
from coordinator.loop import AgentStopped, quiet

PROMPT = ROLE + (" If two briefs don't depend on each other, make both Agent calls in the same response. Then answer "
                 "from the reports yourself in three sentences, with sources and dates.")
ONE_AT_A_TIME = {"type": "auto", "disable_parallel_tool_use": True}  # at most one tool call per response


@dataclass
class Timing:
    """One run of the team."""
    seconds: float
    batches: list[int]  # how many Agent calls each response had
    complete: bool  # every call got its own result, in the order of the calls
    overlap: float  # the subagents' times added up, minus the time that passed (by the made-up clock in a scripted run)


def run_together(calls: list, run_one) -> list[dict]:
    """With --live, run every call of one response at the same time. Results come back in the order of the calls."""
    # Step 3: Asking for two calls at once is Claude's part; running them at once is yours. Threads fit because
    # each call only waits for the network. The scripted run has no network, so it goes one by one.
    if LIVE and len(calls) > 1:
        from concurrent.futures import ThreadPoolExecutor
        with ThreadPoolExecutor(max_workers=len(calls)) as pool:
            return list(pool.map(run_one, calls))
    return [run_one(call) for call in calls]


def measure(client, question: str, simulated: dict | None = None, log=quiet, **extra) -> Timing:
    """Run the team once and time it. `simulated` holds made-up seconds per agent for the scripted run; without it
    the real clock counts. `extra` goes to the coordinator's requests."""
    batches, complete, overlap, clock = [], [], 0, simulated["coordinator turn"] if simulated else 0
    started = time.perf_counter()

    def run_one(call) -> tuple[dict, float]:
        begun = time.perf_counter()
        result = run_call(client, call)
        took = simulated[call.input["subagent_type"]] if simulated else time.perf_counter() - begun
        return result, took

    def run_calls(calls: list) -> list[dict]:
        nonlocal clock, overlap
        # Step 4: One list with a result for every call. coordinator/loop.py sends it as a single user message.
        # Leave one out and the API rejects the next request.
        begun = time.perf_counter()
        results, times = zip(*run_together(calls, run_one))
        batches.append(len(calls))
        complete.append([r["tool_use_id"] for r in results] == [c.id for c in calls])
        log(f"[4]   {len(calls)} call(s) in the response, {len(results)} result(s) sent back")

        passed = max(times) if simulated else time.perf_counter() - begun
        overlap += sum(times) - passed
        if simulated:
            # Calls that run together cost as much as the slowest one. Then the coordinator reads the results.
            clock += passed + simulated["coordinator turn"]
        return list(results)

    coordinate(client, question, run_calls, prompt=PROMPT, **extra)
    return Timing(clock if simulated else time.perf_counter() - started, batches, all(complete), overlap)


def main() -> None:
    from claude_env import get_client
    from demo import parallel_replies as demo
    from demo.checks import check
    from explain import explained

    say = explained({
        1: "First the baseline, one subagent after the other: the second can't start before the first has reported back.",
        2: "The same prompt and code, without the one-call limit. Subagents that don't need each other's results can start together.",
        3: "Claude can ask for several calls at once. Your code must also run them at once, or nothing overlaps.",
        4: "All results of one response go back in one message. Leave one out and the API rejects the next request.",
        5: "Side by side, the research takes only as long as the slowest subagent, and the coordinator needs one turn less.",
    })
    seconds, unit = (None, "s") if LIVE else (demo.SECONDS, " simulated s")

    # Step 1: The baseline. This switch allows at most one tool call per response, so the second
    # subagent can't start before the first has reported back.
    say("[1] sequential run: at most one call per response")
    slow = measure(get_client(demo.ONE_BY_ONE), demo.QUESTION, seconds, log=say, tool_choice=ONE_AT_A_TIME)

    # Step 2: The same prompt and the same code without the switch. The prompt asks for independent briefs in
    # one response, and Claude can now do that.
    say("[2] parallel run: several calls per response allowed")
    fast = measure(get_client(demo.AT_ONCE), demo.QUESTION, seconds, log=say)

    if LIVE:
        say(f"[3] subagents ran side by side for {fast.overlap:.0f} s")
    else:  # the made-up clock counts the calls of one response as side by side; this run makes them one by one
        say(f"[3] simulated clock: calls of one response count as side by side, {fast.overlap:.0f} simulated s of overlap")
        print("      this scripted run calls them one by one; --live runs them in threads")

    # Step 5: Compare. The saving has two parts: the research takes as long as the slowest subagent, and the
    # coordinator needs one turn less. One live run of each is a sample, not a benchmark: Claude's own speed varies.
    saved = 100 * (slow.seconds - fast.seconds) / slow.seconds
    say(f"[5] sequential {slow.seconds:.0f}{unit}, parallel {fast.seconds:.0f}{unit}: {saved:.0f}% less")
    if seconds:
        turn, web, docs = seconds["coordinator turn"], seconds["web-search"], seconds["document-analyst"]
        print(f"      sequential = {turn}+{web}+{turn}+{docs}+{turn}")
        print(f"      parallel   = {turn}+max({web},{docs})+{turn}")
        print("      The seconds are made up. Use --live to measure.")

    check("sequential: never more than one Agent call per response", max(slow.batches, default=0) == 1)
    check("parallel: several Agent calls in a single response", max(fast.batches, default=0) >= 2)
    check("every call got its own result, in one message",
          bool(slow.batches and fast.batches) and slow.complete and fast.complete)
    clock = "" if LIVE else " (simulated clock)"
    check("the subagents of the parallel run overlapped" + clock, fast.overlap > 0.5 > slow.overlap)
    check("the parallel run took less time" + clock, fast.seconds < slow.seconds)


if __name__ == "__main__":
    try:
        main()
    except AgentStopped as exc:  # real Claude can refuse, or run out of tokens
        raise SystemExit(f"No answer: {exc}")
