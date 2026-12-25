"""
What each section has, what it lacks, and why.

Used for the notes under the report and for later questions.
  - A Section collects every search that was made for it.
  - The gap is worked out from them: the years no source answered.
  - Nobody has to remember it, and no sentence can hide it.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from backend.sources import YEARS
from subagents.runner import HandOver
from subagents.search import Search, spans

TO_DO = {  # what a person can do about a gap, by the failure behind it
    "timeout": "read it by hand",
    "access_denied": "renew the key",
    "not_found": "try later",
    "service_unavailable": "try later",
    "resource_exhausted": "try fewer years at a time",
    "invalid_input": "run this section again",
}


@dataclass
class Section:
    """One section of the report, and everything that happened for it."""
    name: str
    findings: list[str] = field(default_factory=list)
    searches: list[Search] = field(default_factory=list)
    decision: str = ""  # proceed_with_partial or escalate, once the coordinator has said so

    def take(self, done: HandOver) -> None:
        self.searches += done.searches
        self.findings += [done.findings] if done.findings else []

    @property
    def documents(self) -> list[dict]:
        return list({d["id"]: d for s in self.searches for d in s.documents}.values())  # each one once

    @property
    def missing(self) -> list[int]:
        reached = {year for search in self.searches for year in search.reached}
        return [year for year in YEARS if year not in reached]

    @property
    def open(self) -> bool:
        """Years are missing, and nobody has decided what to do about it."""
        return bool(self.missing) and not self.decision

    def answered_by(self, years: list[int]) -> str:
        """Which sources answered these years. "Nothing published" is true only for them."""
        return " and the ".join(dict.fromkeys(s.source for s in self.searches if set(s.reached) & set(years)))

    def failures(self, year: int) -> list[Search]:
        """The searches that should have brought this year, and didn't."""
        return [s for s in self.searches if s.error and (year in s.missing or not s.years)]


#   Good practice: write the gaps under each report section in code, from the search records, so a timeout is stated as a gap and never read as "nothing exists".

#   Bad practice: leaving gaps for synthesis to mention: it writes from what it got, so a source that timed out turns into a confident claim that nothing was published.

# notes(): writes the lines under one section's text, in code, not by the model.
#   def notes(...)    makes a function with this name; Research.write() in
#                     coordinator/research.py calls it for each section
#   section: Section  input: one section and its searches, "guidance"
#   text: str         input: the text synthesis wrote for that section
#   -> list[str]      returns the lines: "GAP 2022: timeout (...)"
def notes(section: Section, text: str) -> list[str]:
    # Step 7:

    # We start read as an empty list: the years that some source answered.
    read = []

    # We go through the years of YEARS, 2020 to 2024, in their order.
    for year in YEARS:
        # If section.missing doesn't list the year, a source answered it, and we add it to read.
        if year not in section.missing:
            read.append(year)

    # names lists the id of every document the section has, each once (the brackets are a short for loop).
    #   d["id"]                     a document's id: "G-20"
    #   for d in section.documents  each document the section has, once
    names = [d["id"] for d in section.documents]

    # lines starts with "Answered: no year"; the if below replaces it when some years were read.
    lines = ["Answered: no year"]

    # If years were read, section.answered_by(read) names only the sources that answered, so "nothing published" is said only of them.
    if read:
        # We write one line: who answered, which years (spans() writes them as ranges), and the documents or "nothing published".
        #   section.answered_by(read)  the sources that answered: "register"
        #   spans(read)                years as ranges: "2020-2021, 2023"
        #   ', '.join(names)           the ids in one text: "G-20, G-21"
        #   or 'nothing published'     the words used when there is no id
        lines = [f"Answered by the {section.answered_by(read)}: {spans(read)} ({', '.join(names) or 'nothing published'})"]

    # We start unused as an empty list: the documents that were read but are not in synthesis's text.
    unused = []

    # We go through the ids in names, in their order.
    for name in names:
        # If the id is not in synthesis's text, we add it to unused.
        if name not in text:
            unused.append(name)

    # If some document is not in the text, we name it, so it isn't lost without a word.
    if unused:
        lines.append(f"Read, but not in the text: {', '.join(unused)}")

    # gaps(section) groups the missing years by the searches that failed for them; we go through each group.
    for years, failures in gaps(section):
        # spans() writes the group's years as ranges: "2022".
        years_text = spans(years)

        # We start reasons as an empty list: one reason for each search that failed.
        reasons = []

        # We go through the failed searches, in their order.
        for search in failures:
            # reason(search) says what went wrong: "timeout (register 2020-2024)"; we add it to reasons.
            reasons.append(reason(search))

        # We join the reasons into one text, with "; " between them.
        gap_reason = "; ".join(reasons)

        # If no search failed for these years, nobody searched them, and the GAP line says so.
        if not gap_reason:
            gap_reason = "nobody searched"

        # We add the GAP line: the years and why they are missing.
        lines.append(f"GAP {years_text}: {gap_reason}")

        # The next line gives the coordinator's decision and what a person can do about it.
        #   section.decision or 'none'  the decision, or "none"
        #   to_do(failures)             what to do: "read it by hand"
        lines.append(f"  decision: {section.decision or 'none'}. To do: {to_do(failures)}")

    # We return the lines, to go under the section's text.
    return lines


def gaps(section: Section) -> list[tuple[list[int], list[Search]]]:
    """The missing years, together when the same searches failed for them."""
    found: list[tuple[list[int], list[Search]]] = []
    for year in section.missing:
        failures = section.failures(year)
        same = next((years for years, others in found if others == failures), None)
        if same is None:
            found.append(([year], failures))
        else:
            same.append(year)
    return found


def reason(search: Search) -> str:
    return f"{search.error['error_type']} ({search})" if search.years else search.error["failure_description"]


def to_do(failures: list[Search]) -> str:
    return ", or ".join(dict.fromkeys(TO_DO[s.error["error_type"]] for s in failures)) or "run this section again"


#   Good practice: keep a record of every search, its source, years and outcome, so anyone can later explain why a document was missed without running the system again.

#   Bad practice: logging only each subagent's final status: when a missing document turns up later, nobody can tell a timeout from a search that found nothing.

# why(): says why a document found later is not in the report.
#   def why(...)      makes a function with this name; main() in
#                     coordinator/research.py calls it at the end of a run
#   section: Section  input: the section the document is for, "guidance"
#   year: int         input: the year it was published, 2022
#   -> str            returns "not reached: ..." or what was read that year
def why(section: Section, year: int) -> str:
    # Step 8:

    # If the year is missing, no source answered it.
    if year in section.missing:
        # We take the failure_description of each search that failed for that year (the brackets are a short for loop).
        #   s.error["failure_description"]  what went wrong, in words
        #   section.failures(year)          the searches that failed for it
        reasons = [s.error["failure_description"] for s in section.failures(year)]

        # We say it was not reached and why, or that nobody searched.
        #   '; '.join(reasons)    the reasons in one text, "; " between them
        #   or 'nobody searched'  the words used when there is no reason
        return f"not reached: {'; '.join(reasons) or 'nobody searched'}"

    # We start names as an empty list: the ids of the documents published that year.
    names = []

    # We go through the documents of the section, in their order.
    for document in section.documents:
        # If the document was published that year, we add its id to names.
        if document["published"] == year:
            names.append(document["id"])

    # If some document is from that year, we return their ids: the year was read.
    if names:
        return f"read: {', '.join(names)}"

    # If not, we say nothing was published, naming the sources that answered (section.answered_by).
    return f"nothing published, says the {section.answered_by([year])}"
