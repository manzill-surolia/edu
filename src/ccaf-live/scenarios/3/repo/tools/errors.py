"""
A timeout is not an empty result.

SearchLog runs each search and keeps three lists apart:
  - found, searched but nothing found, and never answered.
  - A timeout is retried here first; one that lasts is described.

Run:
  python -m tools.errors          scripted replies, no key needed
  python -m tools.errors --live   real Claude, simulated outage
"""

from __future__ import annotations

import time

from claude_env import LIVE
from sources import library

ATTEMPTS = 3
ALTERNATIVES = [f"document-analysis can read {' and '.join(library.document_names())}", "report it as a gap"]


class ToolError(Exception):
    """A tool failure with details the caller can act on."""

    def __init__(self, **info):
        super().__init__(info.get("message", "tool failed"))
        self.info = info


class SearchLog:
    """The search tool of one subagent. It records what happened.

    So the report upwards comes from code, and doesn't depend on the
    subagent remembering to mention a failure.
    """

    def __init__(self, log=lambda line: None):
        self.log = log
        self.found, self.empty, self.failures = [], [], []

    def search(self, query: str) -> dict:
        # Claude may ask the same thing again. Then only the last outcome counts.
        self.failures = [f for f in self.failures if f["attempted_query"] != query]
        for attempt in range(1, ATTEMPTS + 1):
            try:
                results = library.search(query)
            except TimeoutError as exc:
                #   Good practice: retry a timeout inside the tool a few times, with a short wait, before telling Claude anything, so a brief hiccup never costs the agent a turn or a new plan.

                #   Bad practice: passing every brief timeout straight to Claude: the agent spends turns on a failure that a retry a second later would have fixed.

                # Step 1:

                self.log(f"[1]   '{query}' attempt {attempt}: timeout, {exc}")
                # With --live the wait doubles, 1 s and then 2 s; the scripted run doesn't wait, so it stays fast.
                if LIVE and attempt < ATTEMPTS:
                    time.sleep(2 ** (attempt - 1))
                # continue goes round the for loop again: the next attempt, with the same query.
                continue

            #   Good practice: return "searched, nothing found" as a normal tool result, not an error, so Claude reports it as an answer instead of retrying.

            #   Bad practice: returning an empty search as an error: Claude may run the same search again and find nothing again, or report a gap that isn't one.

            # Step 2:

            self.found += [r["url"] for r in results]
            self.empty += [] if results else [query]
            # The log shows every answered search with its number of results, 0 included.
            self.log(f"[2]   '{query}': answered, {len(results)} result(s)")
            # This reply is no error, so Claude reads an empty list as an answer, not as a failure.
            return {"status": "answered", "results": results}

        #   Good practice: when a tool gives up, return the failure type, what was tried, the partial results and the alternatives, so Claude can choose to wait, switch source or report a gap.

        #   Bad practice: returning a generic "search unavailable": Claude can't tell whether to wait, try another source or report a gap, and the partial results are lost.

        # Step 3:

        failure = {"errorCategory": "transient", "failure_type": "timeout", "attempted_query": query,
                   "attempts": ATTEMPTS, "isRetryable": True, "found_so_far": list(self.found),
                   "alternatives": ALTERNATIVES}
        # The failure is kept in self.failures, so the report upwards comes from code, not from the subagent's memory.
        self.failures.append(failure)
        self.log(f"[3]   gave up after {ATTEMPTS} attempts: failure_type=timeout, isRetryable=true")
        # The message says plainly that no answer does not mean no results; call_tool(name, args, allowed, toolbox) hands every field to Claude as an error.
        raise ToolError(message="The search service did not answer. That does not mean there are no results.",
                        **failure)


def main() -> None:
    from claude_env import get_client
    from coordinator.recovery import research
    from demo import search_outage
    from demo.terminal import narrow
    from explain import explained

    say = narrow(explained({
        1: "No answer is not the same as no matches. Most timeouts pass, so the subagent's search tool tries again itself.",
        2: 'An answered search is a success, even with no matches: "we looked and found nothing" is worth reporting.',
        3: 'Still no answer. The error says what failed and what else to try; "search unavailable" would leave Claude guessing.',
        4: "The coordinator gets results and failures together, so one failed search doesn't cost the results of the others.",
        5: "The coordinator read what failed and what else to try, so it can use another source, not the same search again.",
        6: "A smooth answer could hide a gap, so code lists both: what was searched without a match and what was never answered.",
    }))
    library.OUTAGES.update(search_outage.OUTAGE)
    research(get_client(search_outage.SCRIPT), search_outage.REQUEST, log=say)


if __name__ == "__main__":
    main()
