"""
Reads the prompts: the Markdown files in this folder, and the agent files in .claude/agents/.

An agent file is data: a few fields at the top, the system prompt below them. The program and Claude Code read the same
files, so a subagent is described in one place only. The comments in the files stay here: Claude doesn't get them.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

PROJECT = Path(__file__).resolve().parents[1]


@dataclass(frozen=True)
class Definition:
    """A subagent: its name and its system prompt. The tools come from subagents/tools.py, by name."""
    name: str
    prompt: str


def sections(file: str) -> dict[str, str]:
    """A file of this folder without its comment, cut at the ## headings: heading -> the text under it."""
    text = (PROJECT / "prompts" / file).read_text(encoding="utf-8")
    text = re.sub(r"<!--.*?-->", "", text, flags=re.S)
    parts = re.split(r"^## (.+)$", text, flags=re.M)[1:]
    return {name.strip(): body.strip() for name, body in zip(parts[::2], parts[1::2])}


def fill(text: str, values: dict[str, str]) -> str:
    """Put the values in for the {words in braces}. In one pass, so braces inside a value stay as they are."""
    return re.sub(r"\{(\w+)\}", lambda match: values[match[1]], text)


def agent(name: str) -> Definition:
    """A file of .claude/agents/: `key: value` lines between two --- lines, then the system prompt."""
    text = (PROJECT / ".claude" / "agents" / f"{name}.md").read_text(encoding="utf-8")
    return Definition(name, text.split("---\n", 2)[2].strip())
