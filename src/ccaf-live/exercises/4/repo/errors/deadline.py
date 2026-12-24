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


def with_deadline(partial: list[dict], took, log=quiet):
    """The tools for one subagent, with a time limit. Results are also put in the caller's list `partial`."""
    used = 0

    def run(name: str, args: dict) -> list[dict]:
        nonlocal used
        used += took(name, args)
        query = " ".join(args.values())

        # Step 2: Simulate a subagent timeout: stop the subagent at the deadline, and name the query that got no answer.
        #
        #   A search can come back with nothing for two reasons. In access failures, such as a timeout, the source never answered, so nobody knows what exists; in valid empty results, the search ran and matched nothing. In the scripted run the search "fully remote tickets per hour" needs 60 made-up seconds, past the 30-second deadline: an access failure, so an empty list, which would say "no studies exist", would be wrong.
        #
        #   Good practice: tell Claude plainly when a tool timed out, and for which query, instead of returning an empty result: empty tells it the search ran and found nothing.
        #   Bad practice: returning [] on a timeout: the report can then state that no evidence exists on a topic whose search never finished.
        #
        #   So once the seconds used pass DEADLINE, code stops the subagent with an exception that carries the query, instead of handing it an empty list; run(name, args) inside with_deadline(partial, took, log) does it.
        # used adds up took(name, args) for every tool call of this subagent. Past DEADLINE, the subagent may not go on.
        if used > DEADLINE:
            log(f"[2] \"{query}\": no answer in {DEADLINE} simulated s")
            # SubagentTimeout(query) ends the subagent's conversation, and run_call(client, call, partial) turns it into the error the coordinator gets.
            raise SubagentTimeout(query)

        # Step 1: Keep partial results: save each tool result the moment it arrives, outside the subagent.
        #
        #   When a subagent is stopped, its conversation goes with it, and so does everything it had read. In the scripted run web-search has already found the hybrid-trial page when its second search hangs; with no copy outside the subagent, that page would be lost too.
        #
        #   Good practice: save each tool result outside the subagent as it arrives, so a subagent that is stopped or fails still leaves what it found for the coordinator.
        #   Bad practice: relying on the subagent's final report alone: if it times out there is no report, and the sources it had already read are gone.
        #
        #   So every tool result is added to the caller's list partial as it arrives, and that list is what is left when the subagent stops; run(name, args) inside with_deadline(partial, took, log) does it.
        # run_tool(name, args) from sources/tools.py runs the search or the document read itself.
        output = run_tool(name, args)
        # partial is the caller's list, so it outlives the subagent: run_call(client, call, partial) puts it into the error if the subagent fails.
        partial.extend(output)
        log(f"[1] {name} returned {len(output)} source(s), kept")
        return output

    return run
