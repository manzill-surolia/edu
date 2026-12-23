"""
The system prompt: who Claude is here, how the two modes work, and the project's own rules from CLAUDE.md.

Claude Code loads CLAUDE.md by itself in every mode. This small copy of it does the same, so the plan and the edits
follow the same rules.
"""

from __future__ import annotations

import re

from choose.survey import PROJECT

ROLE = """You work on the code of a small web shop (Node.js, CommonJS) with a developer. You have the tools Glob, Grep, Read, Write and present_plan.

Plan mode: look at the code first, above all at what many files share. Then show your plan with present_plan. Writes are blocked until the developer approves it. If the plan isn't approved, the tool's result says why: improve the plan and present it again.
After the approval: do only the phase you are asked for. Write whole files, change only the files of that phase, and end your turn when they are written. Then a check runs, and you get what it finds."""


def project_rules() -> str:
    """CLAUDE.md without the comment at its top, as Claude Code sends it."""
    return re.sub(r"(?s)<!--.*?-->\s*", "", (PROJECT / "CLAUDE.md").read_text(encoding="utf-8")).strip()


def system_prompt() -> str:
    return f"{ROLE}\n\n{project_rules()}"
