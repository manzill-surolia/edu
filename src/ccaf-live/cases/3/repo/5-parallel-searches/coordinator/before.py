"""
C3.5 · The team before the fix: one search per reply, and the report goes out as soon as it is written

Kept to compare. The subagents, the sources and the clock are the same. Only the coordinator's instructions are the old
ones, and nobody checks its replies. It runs with scripted replies only: --live starts with the team after the fix.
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
        # Step 1: This is the first problem. A reply with one search is as welcome as one with four. The program can
        # only run what the reply asks for, so every search waits until the one before it has come back.
        return {}

    def not_yet(self) -> str:
        # Step 2: This is the second problem. Synthesis has written down that a region is missing, and the coordinator
        # has that note in its context. Nothing asks for a search before the report goes out.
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
