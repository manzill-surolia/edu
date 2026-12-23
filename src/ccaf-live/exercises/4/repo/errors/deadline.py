"""
E4.4 · A deadline for one subagent, which keeps what was found before it

`took(name, args)` says how many seconds a tool call needed. This project passes
made-up seconds, also with --live (demo/timeout_replies.py, pipeline_replies.py), so
a timeout can be tested without waiting. In a real system the trigger is a timeout on
the search request or on the Claude call itself.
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

        # Step 2: Past the deadline, stop this subagent and say which query got no answer. An empty list would
        # say "nothing exists", and that is not what happened.
        if used > DEADLINE:
            log(f"[2] \"{query}\": no answer in {DEADLINE} simulated s")
            raise SubagentTimeout(query)

        # Step 1: Keep each result the moment it arrives, outside the subagent's conversation. When the
        # subagent is stopped its conversation is gone, and this list is all that is left.
        output = run_tool(name, args)
        partial.extend(output)
        log(f"[1] {name} returned {len(output)} source(s), kept")
        return output

    return run
