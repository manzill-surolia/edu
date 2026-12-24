"""
C5.3 · The standards as Claude gets them: the old three lines, or .claude/CLAUDE.md with some or all of its sections

  BEFORE                      what the team sent first
  standards(["Fixtures"])     the start of .claude/CLAUDE.md and the sections that are named
  standards()                 the whole file, as the CI jobs send it

RULES says which section answers which problem. A person wrote the sections, after reading the tests that failed. The
run only adds them one after the other, so that you can see what each one changes.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

from checks.generated import EDGE_CASE, OWN_DATA, REPEAT

FILE = Path(__file__).resolve().parents[1] / ".claude" / "CLAUDE.md"
BEFORE = """# Testing Standards

Generate comprehensive test suites for all functions.
Include edge cases and error scenarios.
Follow project conventions."""
RULES = {OWN_DATA: ["Fixtures"], REPEAT: ["Existing tests"], EDGE_CASE: ["Edge cases", "Examples"]}


def standards(sections: list[str] | None = None) -> str:
    """The text without the notes for people, which Claude Code leaves out as well."""
    if not FILE.is_file():
        sys.exit("The test standards are missing: .claude/CLAUDE.md. No tests without them.")
    text = re.sub(r"<!--.*?-->\n?", "", FILE.read_text(encoding="utf-8"), flags=re.S)
    start, *parts = re.split(r"^(?=## )", text, flags=re.M)
    wanted = [part for part in parts if sections is None or part.splitlines()[0].removeprefix("## ").strip() in sections]
    return "\n\n".join(part.strip() for part in [start, *wanted])
