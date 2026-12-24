"""
The team before the fix: one search per reply, and no check on gaps.

Kept to compare. The subagents, sources and clock are the same.
  - Only the coordinator's instructions are the old ones.
  - Nobody checks its replies; the report goes out once written.
It runs with scripted replies only: --live starts with the fix.
"""

from __future__ import annotations

from coordinator.clock import Row
from coordinator.research import Research

OLD_INSTRUCTIONS = """You coordinate a research team. Have each area of the request researched by a web-search subagent.
Read its result, then go on with the next area. When all areas are done, have synthesis write the report and publish it."""


class Before(Research):
    def instructions(self) -> str:
        return OLD_INSTRUCTIONS

    def held_back(self, calls: list) -> dict[str, str]:
        # Step 1: Show the first problem: a reply with one search is accepted.
        #   Why: then every search waits for the one before it to come back.
        #   - The program can only run what the reply asks for.
        #   - This is the old code, kept to compare with the fix.
        return {}

    def not_yet(self) -> str:
        # Step 2: Show the second problem: a noted gap asks for no search.
        #   Why: the report goes out with the gap still in it.
        #   - Synthesis wrote that a region is missing.
        #   - The coordinator has that note, but nothing asks for a search.
        return ""

    def report_start(self, calls: list, reasons: dict[str, str]) -> None:
        pass  # nothing is held back, so there is nothing to say

    def report_time(self, rows: list[Row]) -> None:
        for row in rows:
            self.log(f"[1] {self.clock.bar(row)}")

    def report_draft(self, report: dict) -> None:
        for gap in report["coverage_gaps"]:
            self.log(f"[2] the report's own note: {gap['note']}")

    def report_published(self) -> None:
        self.log(f"[2] publish_report: published at {self.published['minutes']}")
