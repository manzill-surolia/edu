"""
Loads a system prompt from this folder, without the comments that are for people.
"""

from __future__ import annotations

import re
from pathlib import Path

HERE = Path(__file__).resolve().parent


def load(name: str) -> str:
    """The prompt as Claude gets it: every <!-- comment --> is cut off."""
    text = (HERE / f"{name}.md").read_text(encoding="utf-8")
    return re.sub(r"<!--.*?-->\n?", "", text, flags=re.S).strip()


def date_rules(prompt: str) -> list[list[str]]:
    """The rows of the prompt's date table: what the form prints, the ISO date, the confidence, the reason."""
    rows = [[cell.strip() for cell in line.strip("| ").split("|")] for line in prompt.splitlines() if line.startswith("|")]
    return rows[2:]  # without the headings and the line under them
