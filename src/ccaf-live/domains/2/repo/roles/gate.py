"""
The gate: which call has to wait, and for what.

must_wait() checks a call before its tool runs.
  - So does a PreToolUse hook in the Agent SDK.
  - It returns "" when the call may go on.
  - Else Claude gets the text as an error that names the call to make
    first, and the tool doesn't run.

  the look-ups    wait until record_event has taken down the event
  file_report     waits until verify_fact has found every figure
                  of the report in the source behind it
"""

from __future__ import annotations

import re

from roles.team_tools import Work, plain, whole

LOOK_UPS = ("retrieve_external_url", "retrieve_internal_document", "query_document_index")


def must_wait(work: Work, name: str, args: dict) -> str:
    # Step 4: Hold the order in code, to ensure a specific tool is called first and file_report comes last.
    #
    #   A prompt or a forced first call only makes the order likely: Claude may still open a page before record_event has said which pages belong to the event, or file a report whose figures nobody has checked. In the scripted run the researcher calls retrieve_external_url too early, and the writer tries file_report with four figures unchecked.
    #
    #   Good practice: When tools must run in a set order, enforce it in code that checks earlier results before each call runs; a prompt or a forced first call only makes it likely.
    #   Bad practice: Trusting the prompt to keep the order: in the run the researcher opens a page before record_event, and the writer tries to file with four figures unchecked.
    #
    #   So every call passes the gate before its tool runs, and the gate reads results, not calls: must_wait(work, name, args) returns "" when the call may go on, or an error that names the call to make first.
    # work.event is filled only by a record_event that worked, so a failed one opens no look-up.
    if name in LOOK_UPS and not work.event:
        return "record_event comes first. It says which pages belong to the event"
    # A report is filed once; work.report_id says that it was.
    if name == "file_report" and work.report_id:
        return f"{work.report_id} is filed already. Nothing is left to do"
    # unchecked(work, text) lists every figure of the report that verify_fact hasn't found in its own line's source.
    if name == "file_report" and (left := unchecked(work, args["text"])):
        return f"not checked yet: {', '.join(left)}. Use verify_fact, with the source in the brackets of that line"
    # Nothing speaks against the call, so its tool may run.
    return ""


def unchecked(work: Work, text: str) -> list[str]:
    """What is left with a digit in it once everything known is cut out.

    Known in a line: its own source, the event's flight and date,
    and the figures that verify_fact has found in that source.
      - A line ends at its [source], so two facts in one line
        can't lend each other their figures.
      - "TC-118: $90 [TC-127]" is not checked either.
    """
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
