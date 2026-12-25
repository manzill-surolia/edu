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


#   Good practice: When tools must run in a set order, enforce it in code that checks earlier results before each call runs; a prompt or a forced first call only makes it likely.

#   Bad practice: Trusting the prompt to keep the order: in the run the researcher opens a page before record_event, and the writer tries to file with four figures unchecked.

# must_wait(): checks a call before its tool runs: does it have to wait, and for what?
#   def must_wait(...)  makes a function with this name
#   work: Work          input: the report in work, with what the team has
#                       recorded, opened and checked so far
#   name: str           input: the name of the called tool, "file_report"
#   args: dict          input: the call's input, {"text": "TA214 left ..."}
#   -> str              returns why the call must wait, as text, or ""
#                       when it may go on
def must_wait(work: Work, name: str, args: dict) -> str:
    # Step 4:

    # If a look-up (LOOK_UPS) comes before record_event has taken down the event (work.event is empty), we say record_event comes first.
    if name in LOOK_UPS and not work.event:
        return "record_event comes first. It says which pages belong to the event"

    # A report is filed once; if work.report_id is set, it was, and nothing is left to do.
    if name == "file_report" and work.report_id:
        return f"{work.report_id} is filed already. Nothing is left to do"

    # If the call is not file_report, we return "" and its tool may run: only file_report waits for checked figures.
    if name != "file_report":
        return ""

    # We ask unchecked() for the figures of the report's text (args["text"]) that verify_fact hasn't found in their own line's source.
    left = unchecked(work, args["text"])

    # If no figure is left (the list is empty), nothing speaks against the call, so we return "" and file_report may run.
    if not left:
        return ""

    # We put the figures into one text with ", ".join(): "7 hours, 30 minutes, $565, $90".
    figures = ", ".join(left)

    # The report has to wait: we return the figures that aren't checked yet, and say how to check them with verify_fact.
    return f"not checked yet: {figures}. Use verify_fact, with the source in the brackets of that line"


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
