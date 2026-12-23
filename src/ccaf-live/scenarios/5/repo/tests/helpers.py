"""What the application sends to Claude, so that a test can check it."""

from __future__ import annotations

import contextlib
import io
from collections.abc import Callable
from unittest import mock

from review import headless
from runner.claude_cli import run


def sent_by(work: Callable[[], object]) -> list[tuple[list[str], str]]:
    """The command and the stdin of every `claude` run that `work` starts."""
    calls = []

    def spy(cmd, replay, stdin="", cwd=None):
        calls.append((cmd, stdin))
        return run(cmd, replay, stdin)

    with mock.patch.object(headless, "run", spy), contextlib.redirect_stdout(io.StringIO()):
        work()
    return calls
