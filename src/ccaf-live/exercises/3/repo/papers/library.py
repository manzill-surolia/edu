"""
Loads the nine papers of E3.1 to E3.3 from the text files in this folder. All of them are invented.

Each sub-folder has the papers as Claude sees them (.txt) and a labels.json. "gold" in there is what a careful
person would record from that text. null in gold means the text does not say it, so null is the right answer.
"""

from __future__ import annotations

import json
from pathlib import Path

HERE = Path(__file__).resolve().parent


def load(folder: str) -> list[dict]:
    """The papers of one folder, in the order of its labels.json. Each has an id, the text and its labels."""
    labels = json.loads((HERE / folder / "labels.json").read_text(encoding="utf-8"))
    return [{"id": name, "text": (HERE / folder / f"{name}.txt").read_text(encoding="utf-8").strip(), **label}
            for name, label in labels.items()]


PAPERS = load("gaps")          # E3.1 and E3.2: one complete paper, and two that leave things out
EXAMPLES = load("few_shot")    # E3.3: the two worked examples that go into the prompt
FORMAT_TESTS = load("layouts")  # E3.3: four other papers to test on, one for each mix of the formats
