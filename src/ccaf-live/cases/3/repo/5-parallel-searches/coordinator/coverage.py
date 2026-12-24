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

    # We define take_report(): it keeps synthesis's new draft and turns its gaps back into work in self.open (-> None, it returns nothing).
    def take_report(self, report: dict) -> None:
        # We keep the draft in self.report and count one more draft since the last new finding (self.drafts).
        self.report, self.drafts = report, self.drafts + 1

        # named collects what each gap of the draft says is missing (coverage_gaps), as a set.
        named = {gap["missing"] for gap in report["coverage_gaps"]}

        #   Good practice: turn every gap the model's draft names, and every area with no source, back into work in code, with a cap on searches per area so the loop ends.

        #   Bad practice: trusting synthesis to list every gap: if it forgets one, a region with no source goes out looking covered.

        # Step 5:

        # self.open gets every area or region the draft names as a gap or that has no source (self.sources), while it has had fewer than MAX_SEARCHES searches.
        self.open = [name for name in self.brief.needs
                     if (name in named or not self.sources(name)) and self.searches[name] < MAX_SEARCHES]

    #   Good practice: gate the publish tool in code: refuse it with a reason while a gap still needs a search, or while the draft is older than the newest finding.

    #   Bad practice: letting the model decide alone when the report is ready: it can call publish while its own draft still names a gap.

    # We define not_yet(): it says why the report can't go out now, as text (-> str); "" means publish it.
    def not_yet(self) -> str:
        # Step 6:

        # While self.open names anything, a search is still needed for it.
        if self.open:
            return f"a search is still needed for: {', '.join(self.open)}"

        # With no finding at all there is nothing to publish.
        if not self.findings:
            return "there is no finding, so there is nothing to publish"

        # self.drafts goes back to 0 with each new finding, so a draft older than a finding sends synthesis back to work.
        if not self.report or not self.drafts:
            return "synthesis has not seen all findings: start it again"

        # unused lists every area or region that has sources but none the report uses (self.used).
        unused = [name for name in self.brief.needs if self.sources(name) and not self.used(name)]

        # Synthesis is sent back for them, but only while it has written fewer than MAX_DRAFTS drafts from the same findings.
        if unused and self.drafts < MAX_DRAFTS:
            return f"the report uses no source for: {', '.join(unused)}. Start synthesis again and say so"

        # Nothing stands in the way, so we return an empty text.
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
