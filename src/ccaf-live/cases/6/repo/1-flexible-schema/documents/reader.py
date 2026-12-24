"""
Reads the sample claims as text, and the dates a person read in them.

A real project would send the PDF or the photo itself: Claude reads both. Text files keep this project small, the date
problem is the same, and the check in validation/ needs the text anyway.
"""

from __future__ import annotations

import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
SOURCES = ("digital", "scanned", "legacy")  # one folder per source


def read_claims() -> dict[str, str]:
    """{claim id: the form's text}, in a fixed order: by source, then by id."""
    files = [path for source in SOURCES for path in sorted((HERE / source).glob("*.txt"))]
    return {path.stem: path.read_text(encoding="utf-8").strip() for path in files}


def read_labels() -> dict[str, str | None]:
    """{claim id: the claim date a person read, or null when nobody can tell from the form}."""
    return json.loads((HERE / "labels.json").read_text(encoding="utf-8"))
