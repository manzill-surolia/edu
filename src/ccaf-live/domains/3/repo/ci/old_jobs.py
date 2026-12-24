"""
The pipeline before: the same jobs, each with one mistake.

  - ci/pipeline.py runs them first, to show what each mistake does.
  - No workflow uses them.
"""

from __future__ import annotations

import json

from ci.claude_cli import review_command
from ci.request import numbered


def command_without_print() -> list[str]:
    """WRONG: no -p. This is the command from the terminal of a developer, where somebody reads the answer and goes on."""
    return ["claude", "Review this pull request."]


def request_without_findings(diff: str) -> str:
    """WRONG: only the diff. On the second push, nothing tells Claude which findings have a comment already."""
    return f"The diff. The number in front is the line in the new file:\n\n{numbered(diff)}\n"


def request_with_paths(path: str, test_path: str) -> str:
    """WRONG: a path says that there are tests, not which cases they cover."""
    return f"The code: {path}\nIts test file: {test_path}\n"


def review_in_the_same_session() -> list[str]:
    """WRONG: it goes on with the session that wrote the code, with all that Claude thought while it wrote."""
    return [*review_command(), "--continue"]


def review_with_its_own_prompt() -> list[str]:
    """WRONG: --system-prompt replaces Claude Code's own prompt, with its rules for tools and safety. A review is the work
    that prompt was written for, so append to it instead."""
    cmd = review_command()
    at = cmd.index("--append-system-prompt")
    return cmd[:at] + ["--system-prompt", "You review pull requests of Quillgate Books."] + cmd[at + 2:]


def gate_that_counts(stdout: str) -> int:
    """WRONG: a run that stopped early has no findings, and gets the same green check as a clean pull request."""
    run = json.loads(stdout)
    return 1 if run.get("structured_output", {}).get("findings") else 0
