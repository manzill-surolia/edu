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

# We define notes(): it writes the lines under the text of one section, as a list (-> list[str]); code writes them, not the model.
def notes(section: Section, text: str) -> list[str]:
    # Step 7:

    # read lists the years of YEARS that some source answered (not in section.missing).
    read = [year for year in YEARS if year not in section.missing]

    # names lists the id of every document the section has, each once.
    names = [d["id"] for d in section.documents]

    # lines starts with "Answered: no year"; the if below replaces it when some years were read.
    lines = ["Answered: no year"]

    # If years were read, section.answered_by(read) names only the sources that answered, so "nothing published" is said only of them; spans() writes the years as ranges.
    if read:
        lines = [f"Answered by the {section.answered_by(read)}: {spans(read)} ({', '.join(names) or 'nothing published'})"]

    # A document that was read but is not in synthesis's text is named (`:=` keeps them in unused), so it isn't lost without a word.
    if unused := [name for name in names if name not in text]:
        lines.append(f"Read, but not in the text: {', '.join(unused)}")

    # gaps(section) groups the missing years by the searches that failed for them.
    for years, failures in gaps(section):
        # Each GAP line gives the years and reason(search) for each failure, or "nobody searched".
        lines.append(f"GAP {spans(years)}: {'; '.join(reason(s) for s in failures) or 'nobody searched'}")

        # The next line gives the coordinator's decision and to_do(failures): what a person can do about it.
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

# We define why(): when somebody finds a document later, it says why its year is not in the report, as text (-> str): not reached, or what was read there.
def why(section: Section, year: int) -> str:
    # Step 8:

    # If the year is missing, no source answered it.
    if year in section.missing:
        # We take the failure_description of each search that failed for that year (section.failures).
        reasons = [s.error["failure_description"] for s in section.failures(year)]

        # We say it was not reached and why, or that nobody searched.
        return f"not reached: {'; '.join(reasons) or 'nobody searched'}"

    # A year that was answered lists the ids of its documents (those "published" that year).
    names = [d["id"] for d in section.documents if d["published"] == year]

    # We name its documents, or say nothing was published, naming the sources that answered (section.answered_by).
    return f"read: {', '.join(names)}" if names else f"nothing published, says the {section.answered_by([year])}"
