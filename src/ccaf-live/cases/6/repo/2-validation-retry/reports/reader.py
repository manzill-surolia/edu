"""
Reads the sample reports as text, and the figures a person read in them.

A real project would send the PDF itself: Claude reads those too. Text files keep this project small, and the checks
need the text anyway.
"""

from __future__ import annotations

import json
from pathlib import Path

HERE = Path(__file__).resolve().parent


def read_reports() -> dict[str, str]:
    """{report id: its text}, in the order of the ids."""
    return {path.stem: path.read_text(encoding="utf-8").strip() for path in sorted(HERE.glob("*.txt"))}


def read_labels() -> dict[str, dict]:
    """{report id: the three figures as the report prints them, in dollars, or null where it gives none}."""
    return json.loads((HERE / "labels.json").read_text(encoding="utf-8"))
