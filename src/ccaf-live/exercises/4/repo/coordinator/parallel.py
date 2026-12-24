"""
Runs two subagents at once and measures the time it saves.

  - First one call per response, then several calls per response.
  - The calls of one response run together; all results go back at once.

Run:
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
    # Step 3: Implement parallel subagent execution: run the calls of one response at the same time.
    #
    #   When Claude asks for two subagents in one response, that is only a request: if code then runs them one after the other, web-search's 20 made-up seconds and document-analyst's 14 still add up to 34. Asking at once is Claude's part; running at once is ours.
    #
    #   Good practice: when your code runs Claude's tools and one response asks for several, run them at the same time (threads or asyncio): Claude only asks, your code runs them.
    #   Bad practice: looping over the calls one by one: Claude asked for them together, but the waits still add up, and nothing is saved.
    #
    #   So with --live the code starts every call of one response at the same time and waits for all of them; run_together(calls, run_one) does it.
    # With --live and more than one call, each call gets a thread of its own. Threads fit, because each call only waits for the network.
    if LIVE and len(calls) > 1:
        from concurrent.futures import ThreadPoolExecutor
        # pool.map(run_one, calls) starts them all at once and returns their results in the order of the calls.
        with ThreadPoolExecutor(max_workers=len(calls)) as pool:
            return list(pool.map(run_one, calls))
    # The scripted run has no network to wait for, and a browser has no threads, so it runs the calls one by one.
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
        # Step 4: Send back one result for every call made in a single response, all in one message.
        #
        #   Every tool call Claude makes has an id, and the next request must answer each of those ids. If the coordinator asked for web-search and document-analyst together and only one result came back, the API would reject the next request.
        #
        #   Good practice: send a tool_result for every tool_use in Claude's response, each with its tool_use_id, all in the very next user message.
        #   Bad practice: sending only some of the results, or one per message: the API refuses the next request, because a tool_use has no tool_result.
        #
        #   So the results of all calls go back as one list, in the order of the calls, which talk() in coordinator/loop.py sends as a single user message; run_calls(calls) inside measure(client, question, simulated, log) builds it.
        # begun is the real clock when this response's calls start, for the time that passes with --live.
        begun = time.perf_counter()
        # run_together(calls, run_one) gives one (result, seconds) pair per call, and zip() splits them into results and times.
        results, times = zip(*run_together(calls, run_one))
        # batches records how many Agent calls this response had: always 1 in the sequential run.
        batches.append(len(calls))
        # complete records whether the results' tool_use_id values match the ids of the calls, one for one and in order.
        complete.append([r["tool_use_id"] for r in results] == [c.id for c in calls])
        log(f"[4]   {len(calls)} call(s) in the response, {len(results)} result(s) sent back")

        # passed is the time this response's calls took: the slowest one on the made-up clock, or the real clock with --live.
        # overlap adds the time the calls ran side by side.
        passed = max(times) if simulated else time.perf_counter() - begun
        overlap += sum(times) - passed
        if simulated:
            # Calls that run together take as long as the slowest one.
            # Then the coordinator reads the results.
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

    # Step 1: Start from sequential execution: measure a baseline with at most one tool call per response.
    #
    #   Sequential execution means one subagent after the other. To know what running side by side saves, we first need the time without it. When the coordinator may make only one tool call per response, web-search must report back before document-analyst can even be asked.
    #
    #   Good practice: measure a sequential baseline before tuning for speed, so you can show what a change saves; disable_parallel_tool_use limits Claude to one tool call per response.
    #   Bad practice: claiming parallel calls made the team faster without a baseline: with nothing to compare, you can't tell a real saving from a lucky run.
    #
    #   So the first run sends every coordinator request with tool_choice=ONE_AT_A_TIME, which sets disable_parallel_tool_use, and measure(client, question, simulated, log, tool_choice=ONE_AT_A_TIME) times it.
    # say() prints the [1] line, with the explanation from explained() above it.
    say("[1] sequential run: at most one call per response")
    # demo.ONE_BY_ONE has scripted replies with one Agent call each. seconds holds made-up times, or None with --live, so the real clock counts.
    slow = measure(get_client(demo.ONE_BY_ONE), demo.QUESTION, seconds, log=say, tool_choice=ONE_AT_A_TIME)

    # Step 2: Have the coordinator emit multiple Task tool calls in a single response: drop the one-call switch.
    #
    #   The service-desk studies and the mentoring review don't depend on each other, and the prompt already says to ask for such briefs in the same response. Only the one-call switch kept Claude from doing it, so it is the one thing that changes.
    #
    #   Good practice: tell Claude in the prompt to make independent tool calls in the same response, and leave disable_parallel_tool_use off when you want them together.
    #   Bad practice: keeping disable_parallel_tool_use on (ONE_AT_A_TIME here): Claude may make only one call per response, so subagents that don't need each other still wait in turn.
    #
    #   So the second run is the same prompt and code without tool_choice, and measure(client, question, simulated, log) times it again.
    # The [2] line opens the parallel run in the output.
    say("[2] parallel run: several calls per response allowed")
    # demo.AT_ONCE has the scripted coordinator reply with both Agent calls (Agent is the tool once called Task) in one response.
    fast = measure(get_client(demo.AT_ONCE), demo.QUESTION, seconds, log=say)

    if LIVE:
        say(f"[3] subagents ran side by side for {fast.overlap:.0f} s")
    else:  # the made-up clock counts the calls of one response as side by side; this run makes them one by one
        say(f"[3] simulated clock: calls of one response count as side by side, {fast.overlap:.0f} simulated s of overlap")
        print("      this scripted run calls them one by one; --live runs them in threads")

    # Step 5: Measure the latency improvement: compare the parallel run with the sequential one.
    #
    #   Latency is how long the person waits for the answer. Side by side, the research takes as long as the slowest subagent instead of both added up, and the coordinator needs one turn less. In the scripted run 4+20+4+14+4 = 46 made-up seconds become 4+max(20,14)+4 = 28.
    #
    #   Good practice: compare the total wait over several live runs, sequential against parallel; Claude's speed varies between requests, so one run is only a sample.
    #   Bad practice: taking the scripted run's made-up seconds, or a single live run, as the real speed-up: live timings change from one request to the next.
    #
    #   So the program works out the saving in percent from slow.seconds and fast.seconds, the two Timing results of measure(client, question, simulated, log).
    # saved is the time the parallel run saves, as a percentage of the sequential run's time.
    saved = 100 * (slow.seconds - fast.seconds) / slow.seconds
    # One live run of each is a sample, not a benchmark: Claude's own speed varies from one request to the next.
    say(f"[5] sequential {slow.seconds:.0f}{unit}, parallel {fast.seconds:.0f}{unit}: {saved:.0f}% less")
    # In the scripted run the sums show where the made-up seconds of demo.SECONDS come from: coordinator turns and subagents.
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
