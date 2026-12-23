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
COORDINATOR, GENERAL = "research-coordinator", "search-any-domain"


@dataclass(frozen=True)
class Definition:
    """One agent file. The Agent SDK's AgentDefinition has these fields too, except the name, and more of them."""
    name: str
    description: str  # when the coordinator should start it
    tools: tuple[str, ...]  # all it can use
    prompt: str  # its system prompt


def prompt(name: str) -> str:
    """A file of this folder, without the <!-- ... --> comment at its top."""
    text = (PROJECT / "prompts" / f"{name}.md").read_text(encoding="utf-8")
    return re.sub(r"\A<!--.*?-->\s*", "", text, flags=re.S).strip()


def agent(name: str) -> Definition:
    """A file of .claude/agents/: `key: value` lines between two --- lines, then the system prompt."""
    _, top, body = (PROJECT / ".claude" / "agents" / f"{name}.md").read_text(encoding="utf-8").split("---\n", 2)
    fields = dict(line.split(": ", 1) for line in top.splitlines() if line and not line.startswith("#"))
    tools = re.split(r", (?![^(]*\))", fields["tools"])  # not at a comma inside Agent(...)
    return Definition(fields["name"], fields["description"], tuple(tools), body.strip())


def team() -> dict[str, Definition]:
    """The search subagents by name, in a fixed order."""
    found = sorted(p.stem for p in (PROJECT / ".claude" / "agents").glob("search-*.md"))
    return {name: agent(name) for name in found}
