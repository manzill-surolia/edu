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


#   Good practice: write the coverage note under the model's report in code, from the plan and the results, so the missing areas are stated whatever the model chose to mention.

#   Bad practice: relying on the model to say what it didn't find: a fluent report reads as complete, and the reader never learns that two domains had no sources at all.

# We define note(): it writes the coverage note that goes under the report, as text (-> str), from the map, the results and the report.
def note(topic_map: TopicMap, results: dict[str, Result], report: str) -> str:
    # Step 6:

    # If the map has no domains (topic_map.domains is empty), the topic was never mapped, so we return a note that says the coverage is unknown.
    if not topic_map.domains:
        return "Coverage: unknown. The topic was never mapped."

    # coverage(topic_map, results, report) puts each domain in one state: in the report, not used, nothing found, stopped early, not researched.
    states = coverage(topic_map, results, report)

    # The first line counts the domains in the IN_REPORT state against all the domains of the map (.get(..., []) gives an empty list, so 0, when none is in it).
    lines = [f"Coverage: {len(states.get(IN_REPORT, []))} of {len(topic_map.domains)} domains"]

    # We add one line for each state that has domains, in the ORDER of the states, naming its domains joined with "; " (the brackets are a short for loop).
    lines += [f"{name}: {'; '.join(states[name])}" for name in ORDER if name in states]

    # The angles left out on purpose are named with the model's reason, from topic_map.left_out.
    lines += [f"Left out, {angle}: {reason}" for angle, reason in topic_map.left_out.items()]

    # We collect in a set every source that any subagent brought back (result.sources of every result).
    found = {source for result in results.values() for source in result.sources}

    # A source that the report cites (cited_in(report)) but no subagent found is named too (`:=` keeps the list in unknown): it didn't come from the team.
    if unknown := [source for source in cited_in(report) if source not in found]:
        lines.append(f"Cited, but no subagent found it: {', '.join(unknown)}")

    # We return the lines one under another, joined with "\n".
    return "\n".join(lines)


#   Good practice: test your decomposition prompt on a labelled test set where you know the full answer, and count what the report really used, before trusting it on open data.

#   Bad practice: judging coverage by reading the report: it sounds complete either way, so a prompt that covers 2 of 5 domains looks as good as one that covers all 5.

# We define by_label(): it counts the sources the report cites by the library's own labels, as a dict of label -> count (-> dict[str, int]).
def by_label(report: str) -> dict[str, int]:
    # Step 7:

    # For each source id that cited_in(report) finds and SOURCES knows, we take its "label" (the brackets are a short for loop).
    labels = [SOURCES[source]["label"] for source in cited_in(report) if source in SOURCES]

    # Every label in LABELS gets a count (labels.count), so a domain that the report never used shows as 0.
    return {label: labels.count(label) for label in LABELS}
