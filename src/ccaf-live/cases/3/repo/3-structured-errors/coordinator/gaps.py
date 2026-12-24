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


def notes(section: Section, text: str) -> list[str]:
    """The lines under the text of one section. Code writes them, not Claude."""
    # Step 7: Annotate report gaps when failures occur: under each section, write what was read and every gap.
    #
    #   Before the fix the report said "there are no rules for blockchain in clinical trials"; now under guidance it says that 2022 is a gap, a timeout of the register, and that a person could read it by hand.
    #
    #   Good practice: write the gaps under each report section in code, from the search records, so a timeout is stated as a gap and never read as "nothing exists".
    #   Bad practice: leaving gaps for synthesis to mention: it writes from what it got, so a source that timed out turns into a confident claim that nothing was published.
    #
    #   The fix writes the notes in code from the section's searches, so no sentence of synthesis can hide a gap: notes(section, text) writes them.
    # read lists the years that some source answered, and names the ids of section.documents.
    read = [year for year in YEARS if year not in section.missing]
    names = [d["id"] for d in section.documents]
    # section.answered_by(read) names only the sources that answered, so "nothing published" is said only of them.
    lines = ["Answered: no year"]
    if read:
        lines = [f"Answered by the {section.answered_by(read)}: {spans(read)} ({', '.join(names) or 'nothing published'})"]
    # A document that was read but is not in synthesis's text is named, so it isn't lost without a word.
    if unused := [name for name in names if name not in text]:
        lines.append(f"Read, but not in the text: {', '.join(unused)}")
    # gaps(section) groups the missing years by the searches that failed; each GAP line gives reason(search), the decision and to_do(failures).
    for years, failures in gaps(section):
        lines.append(f"GAP {spans(years)}: {'; '.join(reason(s) for s in failures) or 'nobody searched'}")
        lines.append(f"  decision: {section.decision or 'none'}. To do: {to_do(failures)}")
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


def why(section: Section, year: int) -> str:
    """Somebody finds a document later: why is this year not in the report?"""
    # Step 8: Tell a developer who later finds new regulations why the system missed them, from the records.
    #
    #   Somebody later finds G-22, guidance of 2022; before the fix all anyone could say was "success, 0 documents", but the records of the searches know that the register timed out after 30 seconds.
    #
    #   Good practice: keep a record of every search, its source, years and outcome, so anyone can later explain why a document was missed without running the system again.
    #   Bad practice: logging only each subagent's final status: when a missing document turns up later, nobody can tell a timeout from a search that found nothing.
    #
    #   The fix answers for any year from the section's searches: read, searched with nothing published, or not reached and why: why(section, year) answers.
    # A missing year gives the failure_description of each search in section.failures(year) that should have brought it.
    if year in section.missing:
        reasons = [s.error["failure_description"] for s in section.failures(year)]
        return f"not reached: {'; '.join(reasons) or 'nobody searched'}"
    # A year that was answered lists its documents, or says nothing was published, naming the sources that answered.
    names = [d["id"] for d in section.documents if d["published"] == year]
    return f"read: {', '.join(names)}" if names else f"nothing published, says the {section.answered_by([year])}"
