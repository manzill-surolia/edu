"""
D2.3 · The gate: which call has to wait, and for what

must_wait() looks at a call before its tool runs, as a PreToolUse hook does in the Agent SDK. It returns "" when the call may
go on. Otherwise the text goes back to Claude as an error that names the call to make first, and the tool doesn't run.

  the look-ups    wait until record_event has taken down the event
  file_report     waits until verify_fact has found every figure of the report in the source that stands behind it
"""

from __future__ import annotations

import re

from roles.team_tools import Work, plain, whole

LOOK_UPS = ("retrieve_external_url", "retrieve_internal_document", "query_document_index")


def must_wait(work: Work, name: str, args: dict) -> str:
    # Step 4: Hold the order in code. A prompt or a forced first call makes an order likely; this makes it certain.
    # The gate reads results, not calls: a check that said "not there" opens nothing.
    if name in LOOK_UPS and not work.event:
        return "record_event comes first. It says which pages belong to the event"
    if name == "file_report" and work.report_id:
        return f"{work.report_id} is filed already. Nothing is left to do"
    if name == "file_report" and (left := unchecked(work, args["text"])):
        return f"not checked yet: {', '.join(left)}. Use verify_fact, with the source in the brackets of that line"
    return ""


def unchecked(work: Work, text: str) -> list[str]:
    """What is left with a digit in it when everything known is cut out of a line: its own source, the event's flight and
    date, and the figures that verify_fact has found in that source. A line ends at its [source], so two facts in one line
    can't lend each other their figures, and "TC-118: $90 [TC-127]" is not checked either."""
    left = []
    for line in re.split(r"\n|(?<=\])(?!\s*\[)", plain(text)):
        cited = " ".join(re.findall(r"\[([^\]]*)\]", line))
        named = [source for source in work.sources if whole(source).search(cited)]
        known = [*named, *(work.event[name] for name in ("flight", "date") if work.event)]
        known += [words for source, words in work.verified if source in named]
        for words in sorted(known, key=lambda words: (-len(words), words)):  # the longest first: TA214 is in an address too
            line = whole(words).sub(" ", line)
        left += [part.lstrip("[(") for part in re.findall(r"\S*\d[^\s,.;:)\]]*(?: [a-z]+)?", line)]
    return left
