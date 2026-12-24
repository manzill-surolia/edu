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
    # Step 7: Write under each section what was read, and name every gap.
    #   Why: a reader sees which gap it is, and what a person could do.
    #   - Each gap comes with its reason.
    #   - "Nothing published" and "not reached" are two different lines.
    read = [year for year in YEARS if year not in section.missing]
    names = [d["id"] for d in section.documents]
    lines = ["Answered: no year"]
    if read:
        lines = [f"Answered by the {section.answered_by(read)}: {spans(read)} ({', '.join(names) or 'nothing published'})"]
    if unused := [name for name in names if name not in text]:
        lines.append(f"Read, but not in the text: {', '.join(unused)}")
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
    # Step 8: Answer from the records what happened to each year.
    #   Why: the records know, so the answer is never a guess.
    #   - Read; searched, and nothing was published; or not reached.
    #   - Not reached names the failure and the search that failed.
    if year in section.missing:
        reasons = [s.error["failure_description"] for s in section.failures(year)]
        return f"not reached: {'; '.join(reasons) or 'nobody searched'}"
    names = [d["id"] for d in section.documents if d["published"] == year]
    return f"read: {', '.join(names)}" if names else f"nothing published, says the {section.answered_by([year])}"
