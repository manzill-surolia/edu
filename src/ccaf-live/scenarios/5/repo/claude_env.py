"""
Shared set-up for every page: your .env file, and the switch between scripted and real Claude.

  python <page>.py          scripted replies: free, offline, the same output every time
  python <page>.py --live   real Claude: uses ANTHROPIC_API_KEY from .env

Both runs go through the same code. Only the client differs: get_client() returns the real
Anthropic client with --live, and a stand-in that plays back a list of replies without it.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path
from types import SimpleNamespace

LIVE = "--live" in sys.argv
ENV_FILE = Path(__file__).resolve().parent / ".env"


def load_env() -> None:
    """Read KEY=value lines from .env. A variable already set in your system wins; blank values are skipped."""
    if not ENV_FILE.is_file():
        return
    for line in ENV_FILE.read_text(encoding="utf-8-sig").splitlines():
        name, eq, value = line.strip().partition("=")
        name, value = name.strip(), value.strip().strip("\"'")
        if eq and value and not name.startswith("#") and not os.environ.get(name):
            os.environ[name] = value


load_env()
MODEL = os.environ.get("CLAUDE_MODEL") or "claude-opus-5-6"


def require_key() -> None:
    """Stop with a clear message when --live has nothing to sign in with."""
    signed_in = [Path.home() / ".config" / "anthropic", Path(os.environ.get("APPDATA") or "-") / "Anthropic"]
    if os.environ.get("ANTHROPIC_API_KEY") or os.environ.get("ANTHROPIC_AUTH_TOKEN") or any(p.is_dir() for p in signed_in):
        return
    sys.exit(
        "--live needs a Claude API key.\n"
        "  1. Copy .env.example to .env   (Windows: copy .env.example .env   Mac/Linux: cp .env.example .env)\n"
        "  2. Open .env and paste your key after ANTHROPIC_API_KEY=\n"
        "  3. Run the same command again.\n"
        "Without --live this page runs free, with scripted replies."
    )


# ---------------------------------------------------------------------------
# Scripted replies: the same shape as the SDK's response objects.
# ---------------------------------------------------------------------------
def text(value: str) -> SimpleNamespace:
    return SimpleNamespace(type="text", text=value)


def tool_use(block_id: str, name: str, tool_input: dict) -> SimpleNamespace:
    return SimpleNamespace(type="tool_use", id=block_id, name=name, input=tool_input)


def reply(stop_reason: str, *blocks: SimpleNamespace) -> SimpleNamespace:
    return SimpleNamespace(stop_reason=stop_reason, content=list(blocks))


class ScriptedClient:
    """Stands in for anthropic.Anthropic(). Each messages.create() returns the next reply in the list.
    An item may be a function: it gets the request's arguments and returns the reply."""

    def __init__(self, replies: list):
        self.requests: list[dict] = []  # what the code sent, so a page can show or check it
        self._replies = iter(replies)
        self.messages = SimpleNamespace(create=self._create)

    def _create(self, **request):
        self.requests.append(request)
        try:
            item = next(self._replies)
        except StopIteration:
            raise RuntimeError("the script has no reply left: the code called Claude more often than expected") from None
        return item(**request) if callable(item) else item


def get_client(replies: list):
    """The real client with --live, else one that plays back `replies`."""
    if not LIVE:
        return ScriptedClient(replies)
    require_key()
    import anthropic  # imported here so the scripted run needs no packages

    return anthropic.Anthropic()
