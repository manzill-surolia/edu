"""
What the report must cover, what is still open, and the publish check.

`open` holds the names that need a search now.
  - At the start: every area. Later: every gap.
  - The state comes from the sources found and those the report uses.
  - What the coordinator says about the report doesn't count.
"""

from __future__ import annotations

from dataclasses import dataclass

MAX_SEARCHES = 2  # for one area or region, so that a gap nobody can close can't stop the report
MAX_DRAFTS = 2  # from the same findings, when a draft leaves out new sources


@dataclass(frozen=True)
class Brief:
    """What the report is about, and what it has to cover."""
    topic: str
    areas: dict[str, str]  # name -> what it is about. Each one gets a search at the start
    regions: tuple[str, ...]  # the report needs a source from each one

    @property
    def needs(self) -> tuple[str, ...]:
        return (*self.areas, *self.regions)


class Coverage:
    """The state of one report."""

    def __init__(self, brief: Brief):
        self.brief = brief
        self.open = list(brief.areas)  # what needs a search now
        self.searches = dict.fromkeys(brief.needs, 0)  # how many each one had
        self.stopped: dict[str, str] = {}  # name -> why its last search gave no result
        self.findings: list[dict] = []  # claim, source_id, region, and `covers`: the search that found it
        self.report: dict | None = None  # synthesis's last draft
        self.drafts = 0  # drafts since the last new finding. 0 means: no draft knows all findings

    def sources(self, name: str) -> set[str]:
        """The sources for an area, or from a region. A search for the EU that brings US sources doesn't cover the EU."""
        field = "region" if name in self.brief.regions else "covers"
        return {f["source_id"] for f in self.findings if f[field] == name}

    def used(self, name: str) -> set[str]:
        """The ones that the report really uses."""
        statements = self.report["statements"] if self.report else []
        return self.sources(name) & {source for s in statements for source in s["source_ids"]}

    def take_findings(self, name: str, findings: list[dict], stopped: str) -> None:
        """One search has ended. If it stopped early it says nothing about the gap, so the gap stays open for one more."""
        self.searches[name] += 1
        self.stopped.pop(name, None)
        if stopped:
            self.stopped[name] = stopped
        if findings:
            self.findings += findings
            self.drafts = 0
        if name in self.open and (not stopped or self.searches[name] >= MAX_SEARCHES):
            self.open.remove(name)

    def take_report(self, report: dict) -> None:
        self.report, self.drafts = report, self.drafts + 1
        named = {gap["missing"] for gap in report["coverage_gaps"]}
        # Step 5: Read synthesis output for gaps: open again each area or region that synthesis names as a gap.
        #
        #   The draft said "I found no EU sources" in its coverage_gaps; that note is the signal that more work is needed, and if synthesis forgot to write it, a region without a source would still be a gap.
        #
        #   Good practice: turn every gap Claude's draft names, and every area with no source, back into work in code, with a cap on searches per area so the loop ends.
        #   Bad practice: trusting synthesis to list every gap: if it forgets one, a region with no source goes out looking covered.
        #
        #   The fix turns every named gap, and every area or region without a source, into work again: Coverage.take_report(report) sets self.open.
        # A name goes back into self.open when synthesis named it or self.sources(name) is empty, while self.searches[name] is below MAX_SEARCHES.
        self.open = [name for name in self.brief.needs
                     if (name in named or not self.sources(name)) and self.searches[name] < MAX_SEARCHES]

    def not_yet(self) -> str:
        """Why the report can't go out now. "" means: publish it."""
        # Step 6: Publish nothing until coverage is sufficient: no report while a gap still needs a search.
        #
        #   With "I found no EU sources" in the draft, one more search may close the gap, so publishing now would be too early; so would a report that is older than the newest finding.
        #
        #   Good practice: gate the publish tool in code: refuse it with a reason while a gap still needs a search, or while the draft is older than the newest finding.
        #   Bad practice: letting Claude decide alone when the report is ready: it can call publish while its own draft still names a gap.
        #
        #   The fix is the check that publish_report runs first, which gives the reason to wait, or "" to publish: Coverage.not_yet().
        # A name in self.open still needs a search, and the reason names it.
        if self.open:
            return f"a search is still needed for: {', '.join(self.open)}"
        # With no finding at all there is nothing to publish.
        if not self.findings:
            return "there is no finding, so there is nothing to publish"
        # self.drafts goes back to 0 with each new finding, so a draft older than a finding sends synthesis back to work.
        if not self.report or not self.drafts:
            return "synthesis has not seen all findings: start it again"

        unused = [name for name in self.brief.needs if self.sources(name) and not self.used(name)]
        if unused and self.drafts < MAX_DRAFTS:
            return f"the report uses no source for: {', '.join(unused)}. Start synthesis again and say so"
        return ""

    def state(self, name: str) -> str:
        """One line for the reader. Nothing found and never looked for are two different things."""
        if used := self.used(name):
            last = f", but its last search stopped early ({self.stopped[name]})" if name in self.stopped else ""
            return f"{len(used)} source{'s' if len(used) > 1 else ''}{last}"
        if self.sources(name):
            return "sources found, but the report uses none"
        if name in self.stopped:
            return f"no source, the search stopped early ({self.stopped[name]})"
        return "searched, nothing found" if self.searches[name] else "no source, and nobody looked for one"
