"""
What the report covers: traced per domain, and measured by label.

Code works out the state of each domain and writes it under the report.
  - It reads the results and the sources the report cites.
  - The report's own words don't count:
    a report about two domains can sound complete.
"""

from __future__ import annotations

import re

from backend.library import LABELS, SOURCES
from coordinator.topic_map import TopicMap
from subagents.runner import Result

IN_REPORT, NOT_USED = "In the report", "Researched, but the report doesn't use it"
NOTHING_FOUND, NO_RESULT, NOT_STARTED = "Searched, nothing found", "No result, the subagent stopped early", "Not researched"
ORDER = (IN_REPORT, NOT_USED, NOTHING_FOUND, NO_RESULT, NOT_STARTED)


def cited_in(report: str) -> list[str]:
    """The source ids in a text, each once."""
    return list(dict.fromkeys(re.findall(r"\bS-\d+\b", report)))


def state(result: Result | None, cited: list[str]) -> str:
    """Nothing found, stopped early and never started are three different gaps. None may look like a covered domain."""
    if result is None:
        return NOT_STARTED
    if result.stopped:
        return NO_RESULT
    if not result.findings:
        return NOTHING_FOUND
    return IN_REPORT if set(result.sources) & set(cited) else NOT_USED


def coverage(topic_map: TopicMap, results: dict[str, Result], report: str) -> dict[str, list[str]]:
    """State -> the domains of the map in that state."""
    cited, states = cited_in(report), {}
    for domain in topic_map.domains:
        states.setdefault(state(results.get(domain), cited), []).append(domain)
    return states


def note(topic_map: TopicMap, results: dict[str, Result], report: str) -> str:
    # Step 6: Write the coverage part of the report in code.
    #   Why: the reader sees it, whether or not Claude mentions it.
    #   - It comes from the map and the results.
    #   - What is covered, what is not, and what was left out on purpose.
    if not topic_map.domains:
        return "Coverage: unknown. The topic was never mapped."
    states = coverage(topic_map, results, report)
    lines = [f"Coverage: {len(states.get(IN_REPORT, []))} of {len(topic_map.domains)} domains"]
    lines += [f"{name}: {'; '.join(states[name])}" for name in ORDER if name in states]
    lines += [f"Left out, {angle}: {reason}" for angle, reason in topic_map.left_out.items()]
    found = {source for result in results.values() for source in result.sources}
    if unknown := [source for source in cited_in(report) if source not in found]:
        lines.append(f"Cited, but no subagent found it: {', '.join(unknown)}")
    return "\n".join(lines)


def by_label(report: str) -> dict[str, int]:
    # Step 7: Measure the report with the library's labels.
    #   Why: they are in no prompt and no tool result, so they measure fairly.
    #   - This works only because this library is labelled.
    #   - The real web has no such list: that is why the map comes first.
    labels = [SOURCES[source]["label"] for source in cited_in(report) if source in SOURCES]
    return {label: labels.count(label) for label in LABELS}
