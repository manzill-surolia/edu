"""
What goes wrong next, so that a run or a test can have an outage exactly when it needs one.

NEXT["bank"] = ["no answer", "503"] makes the bank fail twice, and then it works again. Nothing here is random.
"""

from __future__ import annotations

NEXT: dict[str, list[str]] = {"bank": [], "claims": []}  # one entry per request to that system


def reset() -> None:
    for planned in NEXT.values():
        planned.clear()


def next_for(system: str) -> str:
    """The trouble of this request, or "" when the system works."""
    return NEXT[system].pop(0) if NEXT[system] else ""
