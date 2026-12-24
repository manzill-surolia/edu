"""A timeout is not an empty result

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
    """The search tool of one subagent. It records what happened, so the report upwards comes from code and
    doesn't depend on the subagent remembering to mention a failure."""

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
                # Step 1: Retry here, close to the failure. Most timeouts pass, and then the coordinator never
                # needs to hear about them. The wait doubles each time.
                self.log(f"[1]   '{query}' attempt {attempt}: timeout, {exc}")
                if LIVE and attempt < ATTEMPTS:
                    time.sleep(2 ** (attempt - 1))
                continue

            # Step 2: The search was answered. No matches is a normal, successful result (is_error stays
            # false), and it is kept in its own list: "we looked and found nothing" is worth reporting.
            self.found += [r["url"] for r in results]
            self.empty += [] if results else [query]
            self.log(f"[2]   '{query}': answered, {len(results)} result(s)")
            return {"status": "answered", "results": results}

        # Step 3: Still no answer. Describe the failure so that the reader can decide what to do next; a
        # bare "search unavailable" would leave it guessing.
        failure = {"errorCategory": "transient", "failure_type": "timeout", "attempted_query": query,
                   "attempts": ATTEMPTS, "isRetryable": True, "found_so_far": list(self.found),
                   "alternatives": ALTERNATIVES}
        self.failures.append(failure)
        self.log(f"[3]   gave up after {ATTEMPTS} attempts: failure_type=timeout, isRetryable=true")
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
