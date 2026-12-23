"""What the application sends to Claude, so that a test can check it."""

from __future__ import annotations

import contextlib
import io
from collections.abc import Callable
from pathlib import Path
from unittest import mock

from review import headless
from runner.claude_cli import ROOT, run


def sent_by(work: Callable[[], object]) -> list[tuple[list[str], str, Path]]:
    """The command, the stdin and the working folder of every `claude` run that `work` starts. The folder decides
    which CLAUDE.md Claude Code loads."""
    calls = []

    def spy(cmd, replay, stdin="", cwd=ROOT):
        calls.append((cmd, stdin, cwd))
        return run(cmd, replay, stdin, cwd)

    with mock.patch.object(headless, "run", spy), contextlib.redirect_stdout(io.StringIO()):
        work()
    return calls
