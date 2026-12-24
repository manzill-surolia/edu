"""
The systems after the extraction, held in memory: the figures that were saved, and the reports that wait for a person.

save() takes only a complete record. It doesn't check a sum: that is done before (validation/figures.py), while the
report is still at hand and Claude can look again.
"""

from __future__ import annotations

from schemas.financial_tool import FIGURES

SAVED: dict[str, dict] = {}  # report id -> the three figures
WAITING: dict[str, dict] = {}  # report id -> what a person needs to decide


def reset() -> None:
    """Empty again, so every run and every test begins the same."""
    SAVED.clear()
    WAITING.clear()


def save(report_id: str, record: dict) -> None:
    """Keep the three figures as printed. Claude's own sum, its flags and its confidence have done their work by now."""
    figures = {name: record[name] for name in FIGURES}
    if None in figures.values():
        raise ValueError(f"{report_id}: a figure is missing")
    SAVED[report_id] = figures


def hand_over(report_id: str, why: str, problems: list[str], record: dict | None, retries: int) -> None:
    """Put a report in a person's queue, with everything that is known, so nobody starts from zero."""
    WAITING[report_id] = {"why": why, "problems": list(problems), "claude_read": record, "retries": retries}
