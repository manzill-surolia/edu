"""
S3.5 · A timeout is not an empty result: pass on the error and what you have
Scenario 3 · Multi-Agent Research System

WHAT THE EXAM TESTS
  - A search that timed out was never answered. A search that returned nothing WAS answered: there is no match.
    The first is an error, the second a valid result, and they must not look alike.
  - A subagent retries short-lived failures itself. What it can't fix goes up with details: type of failure, the
    query, what it did find, and what else could be tried.
  - The coordinator then chooses: another source, or carry on and say in the report what is missing.

EXAM TRAP
  Two opposite mistakes: returning [] when the search timed out (the report then says "no evidence exists"),
  and stopping the whole run because one search failed.

RUN
  python 05_timeout_vs_empty.py          scripted replies, no key needed
  python 05_timeout_vs_empty.py --live   real Claude; the outage stays simulated
"""

from __future__ import annotations

import json
import time

from claude_env import LIVE, MODEL, get_client, reply, text, tool_use
from team import MAX_ROUNDS, SUBAGENTS, TOOLBOX, AgentStopped, ToolError, agent_tool, run_agent, search_web, show

ATTEMPTS = 3
SYSTEM = ("You coordinate a research team. Delegate with the Agent tool. Each result lists findings, empty_searches (searched, "
          "nothing found) and failures (never answered). For a failure, try one of its alternatives once. If a topic stays "
          "open, answer with what you have and say what is missing.")


def flaky_search(query: str) -> dict:
    """search_web with one simulated outage: the service with death statistics doesn't answer."""
    if any(word in query.lower() for word in ("death", "mortality")):
        raise TimeoutError("no answer after 10 s")
    return search_web(query)


class SearchLog:
    """The search tool of one subagent. It records what happened, so the report upwards comes from code and
    doesn't depend on the subagent remembering to mention a failure."""

    def __init__(self):
        self.found, self.empty, self.failures = [], [], []

    def search(self, query: str) -> dict:
        for attempt in range(1, ATTEMPTS + 1):
            try:
                results = flaky_search(query)["results"]
            except TimeoutError as exc:
                # Step 1: Retry here, close to the failure. Most timeouts pass, and then the coordinator never
                # needs to hear about them. The wait doubles each time.
                print(f"[1]   '{query}' attempt {attempt}: timeout, {exc}")
                if LIVE and attempt < ATTEMPTS:
                    time.sleep(2 ** (attempt - 1))
                continue

            # Step 2: The search was answered. No matches is a normal, successful result (is_error stays false),
            # and it is kept in its own list: "we looked and found nothing" is worth reporting.
            self.found += [r["url"] for r in results]
            self.empty += [] if results else [query]
            print(f"[2]   '{query}': answered, {len(results)} result(s)")
            return {"status": "answered", "results": results}

        # Step 3: Still no answer. Describe the failure so that the reader can decide what to do next; a
        # bare "search unavailable" would leave it guessing.
        failure = {"errorCategory": "transient", "failure_type": "timeout", "attempted_query": query, "attempts": ATTEMPTS,
                   "isRetryable": True, "found_so_far": list(self.found),
                   "alternatives": ["document-analysis: rivermouth-heat-plan.pdf has ambulance calls", "report it as a gap"]}
        self.failures.append(failure)
        print(f"[3]   gave up after {ATTEMPTS} attempts: failure_type=timeout, isRetryable=true")
        raise ToolError(message="The search service did not answer. This does not mean there are no results.", **failure)


def delegate(client, call) -> dict:
    """Run one subagent. Whatever happens, the coordinator gets a report with the same fields."""
    log = SearchLog()
    toolbox = {**TOOLBOX, "search_web": (TOOLBOX["search_web"][0], log.search)}
    try:
        answer = run_agent(client, SUBAGENTS[call.input["subagent_type"]], call.input["prompt"], None, toolbox)
    except AgentStopped as exc:
        answer = ""
        log.failures.append({"failure_type": f"subagent stopped: {exc}", "attempted_query": call.input["description"], "attempts": 1})
    # Step 4: Send up the partial results together with the failures. status says at a glance whether the
    # work is complete; a failed search doesn't throw away what the other searches found. "partial" needs at
    # least one search that was answered: a subagent that only says "no answer" has failed.
    answered = log.found or log.empty
    status = "complete" if not log.failures else "partial" if answer and answered else "failed"
    report = {"status": status, "findings": answer, "empty_searches": log.empty, "failures": log.failures}
    print(f"[4] {call.input['subagent_type']} reports: {status}, {len(log.empty)} empty, {len(log.failures)} failed")
    return report


def run_coordinator(client, request: str) -> None:
    messages = [{"role": "user", "content": request}]
    reports = []
    print(f"user: {request}")
    for _ in range(MAX_ROUNDS):
        response = client.messages.create(model=MODEL, max_tokens=16000, system=SYSTEM,
                                          tools=[agent_tool("web-search", "document-analysis")], messages=messages)
        messages.append({"role": "assistant", "content": response.content})
        if response.stop_reason != "tool_use":
            break
        results = []
        why = "after the failure, tries" if any(r["failures"] for r in reports) else "starts"  # known when it wrote this reply
        for call in (b for b in response.content if b.type == "tool_use"):
            # Step 5: The coordinator (Claude) has read the failure and its alternatives, and picks what to do:
            # here it asks another subagent for a related number instead of repeating the same search.
            print(f"[5] coordinator {why}: {call.input['subagent_type']}, {call.input['description']}")
            reports.append(delegate(client, call))
            results.append({"type": "tool_result", "tool_use_id": call.id, "is_error": reports[-1]["status"] == "failed",
                            "content": json.dumps(reports[-1], ensure_ascii=False)})
        messages.append({"role": "user", "content": results})

    if response.stop_reason != "end_turn":
        print(f"[stopped early: {response.stop_reason}]")
    show("report: " + "".join(b.text for b in response.content if b.type == "text"))

    # Step 6: Code writes the coverage notes from the recorded reports, so a smooth answer can't hide a gap.
    # The two kinds stay apart: "nothing found" is a result, "not reached" is an open question.
    print("[6] coverage notes")
    if not reports:
        print("    NOTHING RESEARCHED: the coordinator started no subagent")
    for query in (q for r in reports for q in r["empty_searches"]):
        print(f"    searched, nothing found: {query}")
    for failure in (f for r in reports for f in r["failures"]):
        print(f"    NOT REACHED ({failure['failure_type']}, {failure['attempts']} attempts): {failure['attempted_query']}")


SCRIPT = [
    reply("tool_use", tool_use("a1", "Agent", {
        "subagent_type": "web-search", "description": "Protecting older residents",
        "prompt": "How do cities protect older residents in heat? Search for: use of cooling centres, drinking fountains, and "
                  "heat deaths by age. One search each. Report numbers with url and date."})),
    reply("tool_use", tool_use("w1", "search_web", {"query": "cooling centres survey"}),
          tool_use("w2", "search_web", {"query": "drinking fountains"}),
          tool_use("w3", "search_web", {"query": "heat deaths by age"})),
    reply("end_turn", text("31% of 900 residents over 70 knew their nearest cooling centre "
                           "(https://example.com/cooling-centres-survey, 2025-08-05). No pages about drinking fountains. "
                           "The search for heat deaths was not answered.")),
    reply("tool_use", tool_use("a2", "Agent", {
        "subagent_type": "document-analysis", "description": "Ambulance calls instead",
        "prompt": "Read rivermouth-heat-plan.pdf. How many heat-related ambulance calls were there, and in which years? "
                  "Give the url and date."})),
    reply("tool_use", tool_use("d1", "read_document", {"name": "rivermouth-heat-plan.pdf"})),
    reply("end_turn", text("412 calls in summer 2022, 298 in summer 2024 "
                           "(https://example.org/docs/rivermouth-heat-plan.pdf, 2025-02-10).")),
    reply("end_turn", text("Only 31% of residents over 70 knew where their nearest cooling centre was. Heat-related ambulance calls in "
                           "Rivermouth fell from 412 (2022) to 298 (2024); the plan doesn't split them by age. Deaths by age could not be checked: the search "
                           "service did not answer.")),
]

if __name__ == "__main__":
    run_coordinator(get_client(SCRIPT), "How well do cities protect older residents in a heatwave?")
