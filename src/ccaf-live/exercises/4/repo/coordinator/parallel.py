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


#   Good practice: when your code runs the model's tools and one response asks for several, run them at the same time (threads or asyncio): the model only asks, your code runs them.

#   Bad practice: looping over the calls one by one: the model asked for them together, but the waits still add up, and nothing is saved.

# We define run_together(): with --live it runs every call of one response at the same time, and returns their results in the order of the calls (-> list).
def run_together(calls: list, run_one) -> list[dict]:
    # Step 3:

    # Only with --live (LIVE) and more than one call do we use threads.
    if LIVE and len(calls) > 1:
        # We import ThreadPoolExecutor: it runs functions in several threads at once, so their waits overlap.
        from concurrent.futures import ThreadPoolExecutor

        # The with block makes a pool of one thread per call and waits for all of them; pool.map(run_one, calls) starts them all at once and returns their results in the order of the calls.
        with ThreadPoolExecutor(max_workers=len(calls)) as pool:
            return list(pool.map(run_one, calls))

    # The scripted run has no network to wait for, and a browser has no threads, so it runs the calls one by one (the brackets are a short for loop).
    return [run_one(call) for call in calls]


# We define measure(): it runs the team once, times it and returns a Timing; `simulated` has made-up seconds per agent (None: the real clock), `extra` goes to the coordinator.
def measure(client, question: str, simulated: dict | None = None, log=quiet, **extra) -> Timing:
    # We start four values in one line: empty lists batches and complete, overlap 0, and clock at one coordinator turn on the made-up clock, or 0 for the real clock.
    batches, complete, overlap, clock = [], [], 0, simulated["coordinator turn"] if simulated else 0

    # time.perf_counter() reads the real clock, in seconds; we keep the start time in started.
    started = time.perf_counter()

    # We define run_one(): it runs one Agent call and returns its result and the seconds it took, as a pair (-> tuple).
    def run_one(call) -> tuple[dict, float]:
        # We note the real time the call starts.
        begun = time.perf_counter()

        # run_call(client, call) runs the subagent and returns its tool_result.
        result = run_call(client, call)

        # took is the made-up seconds of this subagent (its subagent_type in simulated), or with --live the real seconds that passed since begun.
        took = simulated[call.input["subagent_type"]] if simulated else time.perf_counter() - begun

        # We return the result and its time together.
        return result, took

    # We define run_calls(): talk() calls it with the Agent calls of one response, and it returns one tool_result for each.
    def run_calls(calls: list) -> list[dict]:
        # nonlocal lets this inner function change clock and overlap of measure(), not make new ones.
        nonlocal clock, overlap

        #   Good practice: send a tool_result for every tool_use in the model's response, each with its tool_use_id, all in the very next user message.

        #   Bad practice: sending only some of the results, or one per message: the API refuses the next request, because a tool_use has no tool_result.

        # Step 4:

        # We note the real time this response's calls start.
        begun = time.perf_counter()

        # run_together(calls, run_one) gives one (result, seconds) pair per call, and zip() splits them into results and times (`*` lays the list of pairs out item by item).
        results, times = zip(*run_together(calls, run_one))

        # batches records how many Agent calls this response had: always 1 in the sequential run.
        batches.append(len(calls))

        # complete records whether the results' tool_use_id values match the ids of the calls, one for one and in order (the brackets are short for loops).
        complete.append([r["tool_use_id"] for r in results] == [c.id for c in calls])

        # We log how many calls the response had and how many results go back.
        log(f"[4]   {len(calls)} call(s) in the response, {len(results)} result(s) sent back")

        # passed is the time this response's calls took: the slowest one, max(times), on the made-up clock, or the real clock with --live.
        passed = max(times) if simulated else time.perf_counter() - begun

        # overlap adds the time the calls ran side by side: all their times added up, minus the time that passed.
        overlap += sum(times) - passed

        # On the made-up clock, calls that run together take as long as the slowest one, then the coordinator reads the results, so we add passed and one "coordinator turn".
        if simulated:
            clock += passed + simulated["coordinator turn"]

        # zip() gave a tuple, so list() turns the results into the list that talk() sends back.
        return list(results)

    # coordinate() runs the coordinator with this file's PROMPT and run_calls; extra (e.g. tool_choice) goes to its requests.
    coordinate(client, question, run_calls, prompt=PROMPT, **extra)

    # We return a Timing: the seconds (made-up clock, or real time since started), the batches, all(complete) (True only if every response was complete), and the overlap.
    return Timing(clock if simulated else time.perf_counter() - started, batches, all(complete), overlap)


# We define main(): it times the team twice, one call per response and then several, prints each step and the PASS and FAIL checks, and returns nothing (-> None).
def main() -> None:
    # We import get_client(): it gives the scripted client, or the real one with --live.
    from claude_env import get_client

    # We import parallel_replies under the name demo (as): it holds this page's scripted replies, QUESTION and made-up SECONDS.
    from demo import parallel_replies as demo

    # We import check(): it prints one PASS or FAIL line.
    from demo.checks import check

    # We import explained(): it makes a print() that puts a step's note above that step's first line.
    from explain import explained

    # say prints like print(), and above the first line that starts with [n] it prints note n of this dict.
    say = explained({
        1: "First the baseline, one subagent after the other: the second can't start before the first has reported back.",
        2: "The same prompt and code, without the one-call limit. Subagents that don't need each other's results can start together.",
        3: "Claude can ask for several calls at once. Your code must also run them at once, or nothing overlaps.",
        4: "All results of one response go back in one message. Leave one out and the API rejects the next request.",
        5: "Side by side, the research takes only as long as the slowest subagent, and the coordinator needs one turn less.",
    })

    # With --live, seconds is None (the real clock counts) and the unit is "s"; else seconds is the made-up demo.SECONDS and the unit " simulated s".
    seconds, unit = (None, "s") if LIVE else (demo.SECONDS, " simulated s")

    #   Good practice: measure a sequential baseline before tuning for speed, so you can show what a change saves; disable_parallel_tool_use limits the model to one tool call per response.

    #   Bad practice: claiming parallel calls made the team faster without a baseline: with nothing to compare, you can't tell a real saving from a lucky run.

    # Step 1:

    # We print the heading of the sequential run.
    say("[1] sequential run: at most one call per response")

    # In demo.ONE_BY_ONE each scripted coordinator reply has one Agent call, and tool_choice=ONE_AT_A_TIME allows at most one call per response; measure() returns the run's Timing as slow.
    slow = measure(get_client(demo.ONE_BY_ONE), demo.QUESTION, seconds, log=say, tool_choice=ONE_AT_A_TIME)

    #   Good practice: tell the model in the prompt to make independent tool calls in the same response, and leave disable_parallel_tool_use off when you want them together.

    #   Bad practice: keeping disable_parallel_tool_use on (ONE_AT_A_TIME here): the model may make only one call per response, so subagents that don't need each other still wait in turn.

    # Step 2:

    # We print the heading of the parallel run.
    say("[2] parallel run: several calls per response allowed")

    # demo.AT_ONCE has the scripted coordinator reply with both Agent calls (Agent is the tool once called Task) in one response; no tool_choice, so several calls are allowed.
    fast = measure(get_client(demo.AT_ONCE), demo.QUESTION, seconds, log=say)

    # With --live, we print how many real seconds the subagents ran side by side (:.0f rounds to whole seconds).
    if LIVE:
        say(f"[3] subagents ran side by side for {fast.overlap:.0f} s")
    else:
        # The made-up clock counts the calls of one response as side by side, so we print the simulated overlap.
        say(f"[3] simulated clock: calls of one response count as side by side, {fast.overlap:.0f} simulated s of overlap")

        # We also say that this scripted run made them one by one, and --live runs them in threads.
        print("      this scripted run calls them one by one; --live runs them in threads")

    #   Good practice: compare the total wait over several live runs, sequential against parallel; the model's speed varies between requests, so one run is only a sample.

    #   Bad practice: taking the scripted run's made-up seconds, or a single live run, as the real speed-up: live timings change from one request to the next.

    # Step 5:

    # saved is the time the parallel run saved, as a percentage of the sequential run.
    saved = 100 * (slow.seconds - fast.seconds) / slow.seconds

    # We print both times and the saving; one live run of each is a sample, not a benchmark, as the model's own speed varies from one request to the next.
    say(f"[5] sequential {slow.seconds:.0f}{unit}, parallel {fast.seconds:.0f}{unit}: {saved:.0f}% less")

    # In the scripted run (seconds is not None), the sums show where the made-up seconds of demo.SECONDS come from: coordinator turns and subagents.
    if seconds:
        # We read the made-up seconds of a coordinator turn, the web search and the document analyst, in one line.
        turn, web, docs = seconds["coordinator turn"], seconds["web-search"], seconds["document-analyst"]

        # We print the sequential sum: three coordinator turns, with the two subagents one after the other.
        print(f"      sequential = {turn}+{web}+{turn}+{docs}+{turn}")

        # We print the parallel sum: two coordinator turns, with only the slower subagent counted (max).
        print(f"      parallel   = {turn}+max({web},{docs})+{turn}")

        # We remind the reader that these seconds are made up.
        print("      The seconds are made up. Use --live to measure.")

    # We check that the sequential run never had more than one call per response, with max() (default=0 when batches is empty).
    check("sequential: never more than one Agent call per response", max(slow.batches, default=0) == 1)

    # We check that the parallel run had at least one response with two or more calls.
    check("parallel: several Agent calls in a single response", max(fast.batches, default=0) >= 2)

    # We check that both runs made calls, and that in both every call got its own result in one message (complete).
    check("every call got its own result, in one message",
          bool(slow.batches and fast.batches) and slow.complete and fast.complete)

    # clock adds " (simulated clock)" to the names of the last two checks, unless the run is --live.
    clock = "" if LIVE else " (simulated clock)"

    # We check that the parallel run overlapped more than half a second and the sequential run less (a chained comparison: fast.overlap > 0.5 and 0.5 > slow.overlap).
    check("the subagents of the parallel run overlapped" + clock, fast.overlap > 0.5 > slow.overlap)

    # We check that the parallel run took fewer seconds than the sequential one.
    check("the parallel run took less time" + clock, fast.seconds < slow.seconds)


if __name__ == "__main__":
    try:
        main()
    except AgentStopped as exc:  # real Claude can refuse, or run out of tokens
        raise SystemExit(f"No answer: {exc}")
