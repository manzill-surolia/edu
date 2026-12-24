"""
The team before the fix: a failed search looks like a success.

It comes back as an empty list, marked "success". Kept to compare:
  - the register and the failures are the same;
  - only the reason gets lost on the way.
It runs with scripted replies only: --live starts with the fix.
"""

from __future__ import annotations

import json

from backend import sources
from claude_env import MODEL
from subagents.search import LIMIT, SEARCH_TOOL, quiet

RESEARCH = "You research one section of a report. Search once, then write down what the documents say."
LOG_FILE: list[str] = []  # only a developer reads it, and it doesn't say what went wrong
SYNTHESIS = "You get the results of a research team. Combine them into one coherent report."


def old_search(section: str, log=quiet) -> dict:
    """What every subagent got from its search, whatever happened."""
    documents, seconds = [], 0
    # Step 1: Show the problem: the subagent logs "Search unavailable" and returns empty results marked as successful.
    #
    #   The register's guidance of 2022 takes 45 seconds, more than the 30 a search may take, so the search fails; the old subagent writes a vague line to a log nobody reads and hands over an empty success, which reads as "no regulations exist".
    #
    #   Good practice: return a failed tool call as an error the model can see, marked as an error with its reason, never as a success with an empty list.
    #   Bad practice: old_search in coordinator/before.py logs "Search unavailable" and returns success with no documents, so the coordinator reports that no rules exist.
    #
    #   This is the team before the fix, kept to compare with it; the fix starts from the same register and the same failures: old_search(section, log) is the old way.
    # sources.read("register", section, years) gives each year's seconds and documents; past LIMIT the search raises TimeoutError.
    try:
        for year, took, found in sources.read("register", section, list(sources.YEARS)):
            seconds, documents = seconds + took, documents + found
            if seconds > LIMIT:
                raise TimeoutError(year)
    # Any OSError, a timeout or an expired key, is caught: LOG_FILE gets "Search unavailable", and the documents that did arrive are dropped.
    except OSError:
        LOG_FILE.append(f"{section}: Search unavailable")
        documents = []
    # Whatever happened, the coordinator gets "success" and a list that may be empty: that is silently suppressing errors.
    result = {"status": "success", "documents": documents}
    log(f"[1] {section}: {result['status']}, {len(documents)} documents (the register has {sources.published(section)})")
    return result


def run(client, question: str, log=quiet) -> tuple[dict[str, dict], str]:
    """Each section's result, as the coordinator got it, and the report."""
    results, written = {}, []
    LOG_FILE.clear()
    for section, about in sources.SECTIONS.items():
        messages = [{"role": "user", "content": f"Section {section}: {about}. Search the register, all years."}]
        reply = client.messages.create(model=MODEL, max_tokens=16000, system=RESEARCH, tools=[SEARCH_TOOL], messages=messages)
        call = next(block for block in reply.content if block.type == "tool_use")
        results[section] = old_search(section, log)
        result = {"type": "tool_result", "tool_use_id": call.id, "content": json.dumps(results[section])}
        messages += [{"role": "assistant", "content": reply.content}, {"role": "user", "content": [result]}]
        reply = client.messages.create(model=MODEL, max_tokens=16000, system=RESEARCH, tools=[SEARCH_TOOL], messages=messages)
        written.append(f"{section}: {reply.content[0].text}")
    log(f"    log file: {'; '.join(LOG_FILE)}")
    reply = client.messages.create(model=MODEL, max_tokens=16000, system=SYNTHESIS,
                                   messages=[{"role": "user", "content": question + "\n\n" + "\n".join(written)}])
    return results, reply.content[0].text
