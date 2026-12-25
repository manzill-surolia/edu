"""
A deadline for one subagent, which keeps what was found before it.

`took(name, args)` says how many seconds a tool call needed.
  - This project passes made-up seconds, also with --live
    (demo/timeout_replies.py, pipeline_replies.py),
    so a timeout can be tested without waiting.
  - In a real system the trigger is a timeout on the search request
    or on the Claude call itself.
"""

from __future__ import annotations

from coordinator.loop import quiet
from sources.tools import run_tool

DEADLINE = 30  # seconds each subagent may use


class SubagentTimeout(Exception):
    """Carries the query that got no answer."""


# with_deadline(): gives the tools for one subagent with a time limit; each result is also put in the caller's list partial.
#   def with_deadline(...)  makes a function with this name; run_one() in
#                           errors/coverage.py and coordinator/pipeline.py
#                           calls it for each subagent
#   partial: list[dict]     input: the caller's list, [] at the start; the
#                           sources found go into it
#   took                    input: how many seconds a tool call takes,
#                           demo.SlowSearch(): 6, then 60
#   log=quiet               where the log goes; quiet writes it nowhere
#   returns                 the function run, which runs one tool call
def with_deadline(partial: list[dict], took, log=quiet):
    # used counts the seconds the subagent's tool calls have taken so far.
    used = 0

    # run(): runs one tool call of the subagent, unless the deadline has passed.
    #   def run(...)   makes a function with this name; the subagent's tool
    #                  calls come here
    #   name: str      input: the tool asked for, "search_web"
    #   args: dict     input: its arguments, {"query": "fully remote
    #                  tickets per hour"}
    #   -> list[dict]  returns the tool's sources
    def run(name: str, args: dict) -> list[dict]:
        # nonlocal lets run() change used of with_deadline(), not make a new one.
        nonlocal used

        # took(name, args) says how many seconds this tool call needs, and we add them to used (+=).
        #   took(name, args)  the seconds: 6 for the first search, then 60
        #   used += ...       adds them to the seconds used so far
        used += took(name, args)

        # The query is the call's argument values, joined by spaces, so the log and the error can name it.
        #   args.values()  the argument values, without their names
        #   " ".join(...)  one text: "fully remote tickets per hour"
        query = " ".join(args.values())

        #   Good practice: tell the model plainly when a tool timed out, and for which query, instead of returning an empty result: empty tells it the search ran and found nothing.

        #   Bad practice: returning [] on a timeout: the report can then state that no evidence exists on a topic whose search never finished.

        # Step 2:

        # If the time used is past DEADLINE, the subagent gets no answer for this query.
        if used > DEADLINE:
            # We log which query got no answer in time.
            log(f"[2] \"{query}\": no answer in {DEADLINE} simulated s")

            # raise SubagentTimeout(query) ends the subagent's conversation, and run_call(client, call, partial) turns it into the error the coordinator gets.
            raise SubagentTimeout(query)

        #   Good practice: save each tool result outside the subagent as it arrives, so a subagent that is stopped or fails still leaves what it found for the coordinator.

        #   Bad practice: relying on the subagent's final report alone: if it times out there is no report, and the sources it had already read are gone.

        # Step 1:

        # run_tool(name, args) runs the real tool (search_web or read_document) and returns its list of sources.
        output = run_tool(name, args)

        # partial is the caller's list, so extend() adds the sources to a list that outlives the subagent: run_call(client, call, partial) puts it into the error if the subagent fails.
        partial.extend(output)

        # We log how many sources the tool returned, all kept.
        log(f"[1] {name} returned {len(output)} source(s), kept")

        # We return the tool's results, so the subagent gets them as usual.
        return output

    # We return the function run itself (not a call of it), for the subagent to use as its run_tool.
    return run
