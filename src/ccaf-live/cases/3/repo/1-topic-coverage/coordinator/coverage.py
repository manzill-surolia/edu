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

# note(): writes the coverage note that goes under the report, from the map, the results and the report.
#   def note(...)            makes a function with this name; Research.run()
#                            in coordinator/research.py calls it
#   topic_map: TopicMap      input: the accepted map, six domains here
#   results: dict[str, ...]  input: each domain -> what its subagent
#                            brought back: "Medical records" -> Result
#   report: str              input: the report the model wrote
#   -> str                   returns the note: "Coverage: 5 of 6 domains"
#                            and a line for each state under it
def note(topic_map: TopicMap, results: dict[str, Result], report: str) -> str:
    # Step 6:

    # If the map has no domains (topic_map.domains is empty), the topic was never mapped, so we return a note that says the coverage is unknown.
    if not topic_map.domains:
        return "Coverage: unknown. The topic was never mapped."

    # coverage(topic_map, results, report) puts each domain in one state: in the report, not used, nothing found, stopped early, not researched.
    states = coverage(topic_map, results, report)

    # The first line counts the domains in the IN_REPORT state against all the domains of the map.
    #   states.get(IN_REPORT, [])  the domains in the report, or []
    #   len(...)                   how many there are: 5
    #   len(topic_map.domains)     how many domains the map has: 6
    #   [f"..."]                   a list with this one line in it
    lines = [f"Coverage: {len(states.get(IN_REPORT, []))} of {len(topic_map.domains)} domains"]

    # We go through the states in their ORDER, the same order in every note.
    for name in ORDER:
        # If no domain is in this state, it gets no line (a guard clause: continue goes on with the next state).
        if name not in states:
            continue

        # We add one line that names the state and its domains, joined with "; ": "Searched, nothing found: Telemedicine and genomic data".
        lines.append(f"{name}: {'; '.join(states[name])}")

    # The angles left out on purpose are named with the model's reason, from topic_map.left_out.
    #   topic_map.left_out.items()  each angle with its reason, in pairs
    #   for angle, reason in ...    fills two names from each pair
    #   [f"Left out, ..." ...]      one line for each (a short for loop)
    #   lines += [...]              adds those lines at the end of lines
    lines += [f"Left out, {angle}: {reason}" for angle, reason in topic_map.left_out.items()]

    # We start an empty set for every source that any subagent brought back.
    found = set()

    # We go through the results of all the domains (results.values()).
    for result in results.values():
        # We go through the sources of this result, "S-01" and so on.
        for source in result.sources:
            # We add the source to found; a set keeps each source once.
            found.add(source)

    # We start an empty list for the sources that the report cites but no subagent found.
    unknown = []

    # We go through the sources the report cites (cited_in(report)), each once, in the order of the report.
    for source in cited_in(report):
        # If no subagent found this source, we add it to unknown.
        if source not in found:
            unknown.append(source)

    # If any source is in unknown, it didn't come from the team, so the note names them: "Cited, but no subagent found it: ...".
    if unknown:
        lines.append(f"Cited, but no subagent found it: {', '.join(unknown)}")

    # We return the lines one under another, joined with "\n".
    return "\n".join(lines)


#   Good practice: test your decomposition prompt on a labelled test set where you know the full answer, and count what the report really used, before trusting it on open data.

#   Bad practice: judging coverage by reading the report: it sounds complete either way, so a prompt that covers 2 of 5 domains looks as good as one that covers all 5.

# by_label(): counts the sources the report cites by the library's own labels.
#   def by_label(...)  makes a function with this name; main() in
#                      coordinator/research.py calls it for each report
#   report: str        input: the report: "... paid in 2 days (S-01) ..."
#   -> dict[str, int]  returns each label -> how many sources the report
#                      cites with it: {"payments": 2, ...}
def by_label(report: str) -> dict[str, int]:
    # Step 7:

    # We start an empty list for the labels of the sources the report cites.
    labels = []

    # We go through the source ids the report cites (cited_in(report)), each once: "S-01", "S-03" ...
    for source in cited_in(report):
        # If the library knows the source (it is in SOURCES), we add its "label" to labels: "payments".
        if source in SOURCES:
            labels.append(SOURCES[source]["label"])

    # Every label in LABELS gets a count, so a domain that the report never used shows as 0.
    #   {label: ... for label in LABELS}  a dict with one key for each label
    #                                     (a short for loop)
    #   labels.count(label)               how often the label is in labels
    return {label: labels.count(label) for label in LABELS}
