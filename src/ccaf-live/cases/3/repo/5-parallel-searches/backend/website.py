"""The pretend website of the research team. What is in PUBLISHED is out: readers can see it."""

from __future__ import annotations

PUBLISHED: list[dict] = []


def publish(report: dict) -> dict:
    """Put a report on the website. Like a real website it takes what it gets: the check comes before this call."""
    PUBLISHED.append(report)
    return report
