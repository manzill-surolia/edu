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
    # Step 6: Coordinate synthesis with coverage annotations for gaps: code writes them under the report.
    #
    #   A report on payments, records, drugs, rules and decision support sounds complete, and Claude may not mention that nothing was found on telemedicine and genomic data; the reader must still learn it.
    #
    #   Good practice: write the coverage note under Claude's report in code, from the plan and the results, so the missing areas are stated whatever Claude chose to mention.
    #   Bad practice: relying on Claude to say what it didn't find: a fluent report reads as complete, and the reader never learns that two domains had no sources at all.
    #
    #   The fix writes the coverage note in code, from the map and the results, so it is there whatever Claude wrote: note(topic_map, results, report) builds it.
    # Without an accepted map nobody knows what the whole topic is, so the note says that coverage is unknown.
    if not topic_map.domains:
        return "Coverage: unknown. The topic was never mapped."
    # coverage(topic_map, results, report) puts each domain in one state: in the report, not used, nothing found, stopped early, not researched.
    states = coverage(topic_map, results, report)
    lines = [f"Coverage: {len(states.get(IN_REPORT, []))} of {len(topic_map.domains)} domains"]
    lines += [f"{name}: {'; '.join(states[name])}" for name in ORDER if name in states]
    # The angles left out on purpose are named with Claude's reason, from topic_map.left_out.
    lines += [f"Left out, {angle}: {reason}" for angle, reason in topic_map.left_out.items()]
    # A source that the report cites but no subagent brought back is named too: it didn't come from the team.
    found = {source for result in results.values() for source in result.sources}
    if unknown := [source for source in cited_in(report) if source not in found]:
        lines.append(f"Cited, but no subagent found it: {', '.join(unknown)}")
    return "\n".join(lines)


def by_label(report: str) -> dict[str, int]:
    # Step 7: Check that comprehensive decomposition = complete coverage: measure the report with the library's labels.
    #
    #   Each of the library's 12 sources has a hidden label for one of 5 domains, and Claude sees none of them, so counting them shows fairly what a report used: in the scripted run, 2 of 5 before the fix and 5 of 5 after.
    #
    #   Good practice: test your decomposition prompt on a labelled test set where you know the full answer, and count what the report really used, before trusting it on open data.
    #   Bad practice: judging coverage by reading the report: it sounds complete either way, so a prompt that covers 2 of 5 domains looks as good as one that covers all 5.
    #
    #   The fix counts the cited sources by label, which works only because this library is labelled; the real web has no such list, which is why the map comes first: by_label(report).
    # cited_in(report) finds each S-number once, and SOURCES[source]["label"] gives its hidden label.
    labels = [SOURCES[source]["label"] for source in cited_in(report) if source in SOURCES]
    # Every label in LABELS gets a count, so a domain that the report never used shows as 0.
    return {label: labels.count(label) for label in LABELS}
