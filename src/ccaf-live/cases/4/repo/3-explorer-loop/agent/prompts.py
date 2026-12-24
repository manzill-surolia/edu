"""
The system prompt: how to explore, from the rule codebase-exploration.md.

It is read from .claude/rules/codebase-exploration.md.
The Claude API reads no file of yours, so this code sends the text.
  - Claude Code loads the same file as a rule.
  - The prompt doesn't say when to stop; no word of the answer ends
    the loop: agent/explorer.py reads stop_reason.
"""

from __future__ import annotations

import re
from pathlib import Path

RULE = Path(__file__).resolve().parents[1] / ".claude" / "rules" / "codebase-exploration.md"


def without_frontmatter(text: str) -> str:
    """The part under the --- lines. The lines between them are for Claude Code and for people."""
    return re.sub(r"\A---\n.*?\n---\n", "", text, flags=re.S).strip()


SYSTEM = without_frontmatter(RULE.read_text(encoding="utf-8"))
