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


# old_search(): the search before the fix; whatever happens, it says "success".
#   def old_search(...)  makes a function with this name; run() below
#                        calls it once for each section
#   section: str         input: the section to search, "guidance"
#   log=quiet            where the log goes; quiet writes it nowhere
#   -> dict              returns {"status": "success", "documents": [...]}
def old_search(section: str, log=quiet) -> dict:
    # We start documents as an empty list: the documents that arrive go in it.
    documents = []

    # We start seconds at 0: the time the register has taken so far.
    seconds = 0

    #   Good practice: return a failed tool call as an error the model can see, marked as an error with its reason, never as a success with an empty list.

    #   Bad practice: old_search in coordinator/before.py logs "Search unavailable" and returns success with no documents, so the coordinator reports that no rules exist.

    # Step 1:

    # The try block runs the search; a failure jumps to except.
    try:
        # We go through what sources.read() sends for this section: each year of the register, the seconds it took and its documents.
        #   sources.read(...)      sends (year, seconds, documents)
        #   "register"             the source: the regulators' register
        #   list(sources.YEARS)    all years: [2020, 2021, 2022, 2023, 2024]
        #   for year, took, found  fills three names from each item it sends
        for year, took, found in sources.read("register", section, list(sources.YEARS)):
            # We add the year's seconds to the total.
            seconds = seconds + took

            # We add the year's documents to documents (+ makes a new, longer list).
            documents = documents + found

            # If the seconds pass LIMIT (30), we raise a TimeoutError that names the year.
            if seconds > LIMIT:
                raise TimeoutError(year)

    # Any OSError, a timeout or an expired key, is caught here.
    except OSError:
        # The mistake: LOG_FILE, which only a developer reads, gets "Search unavailable" and nothing about what went wrong.
        LOG_FILE.append(f"{section}: Search unavailable")

        # The mistake: the documents that did arrive are dropped.
        documents = []

    # Whatever happened, the coordinator gets "success" and a list that may be empty: that is silently suppressing errors.
    result = {"status": "success", "documents": documents}

    # We log the status and how many documents came back, next to how many the register really has (sources.published).
    #   result['status']            "success", always
    #   len(documents)              how many came back: 0 for guidance
    #   sources.published(section)  how many the register has: 5
    log(f"[1] {section}: {result['status']}, {len(documents)} documents (the register has {sources.published(section)})")

    # We return the result, "success" in every case.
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
