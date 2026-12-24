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

    #   Good practice: ask the model to start independent subagents in one reply, because Agent calls sent in the same message can run at the same time.

    #   Bad practice: Before.held_back in coordinator/before.py accepts one search per reply, so four independent searches run one after another: 8 minutes instead of 2:30.

    # We define held_back(): before the fix it holds back no call of a reply, so it returns an empty dict of call id -> why (-> dict[str, str]).
    def held_back(self, calls: list) -> dict[str, str]:
        # Step 1:

        # An empty dict: every call starts, even when a reply sends only one search.
        return {}

    #   Good practice: read the gaps that synthesis reports before publishing, and turn each one into work, because a note in the draft does nothing by itself.

    #   Bad practice: Before.not_yet in coordinator/before.py never waits, so the report goes out as soon as synthesis returns, with its own note about missing sources unread.

    # We define not_yet(): before the fix it never finds a reason to wait, as text (-> str).
    def not_yet(self) -> str:
        # Step 2:

        # An empty text means "publish it", whatever gaps the draft names.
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
