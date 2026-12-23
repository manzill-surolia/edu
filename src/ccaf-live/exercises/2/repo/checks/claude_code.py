"""
Only for --live: start the real Claude Code through the Agent SDK, on a throwaway copy of the app.

The copy goes to your temporary folder and gets a pretend home folder, so nothing of yours is read or changed.
"""

from __future__ import annotations

import json
import os
import shutil
import sys
import tempfile
from pathlib import Path

from checks.team import HOMES, PROJECT
from claude_env import MODEL, require_key

# What a session needs. The checks, the scripted replies and your .env stay out of the copy.
SHARED = ["CLAUDE.md", ".claude", ".mcp.json", "package.json", "tsconfig.json", "src", "mcp_servers"]
HOOK = Path(__file__).with_name("log_instructions.py")


class Session:
    """What one real Claude Code session did."""

    def __init__(self, folder: Path):
        self.project = folder / "pinewood"
        self.home = folder / "home"
        self.log = folder / "loaded.jsonl"
        self.start: dict = {}  # the session's first message: its tools, MCP servers and skills
        self.calls: list[tuple[str, dict, bool]] = []  # tool name, input, made by a subagent?
        self.texts: list[str] = []
        self.result = None  # the closing message: answer, cost, turns

    def loaded(self) -> list[tuple[str, str]]:
        """(file, reason) for every CLAUDE.md and rule Claude Code loaded, as written by the hook."""
        lines = self.log.read_text(encoding="utf-8").splitlines() if self.log.exists() else []
        return [(Path(e["file_path"]).name, e["load_reason"]) for e in map(json.loads, lines)]


def copy_for(person: str, folder: Path) -> None:
    """The shared part of the project, and this person's home folder beside it."""
    session = Session(folder)
    session.project.mkdir()
    for name in SHARED:
        if (PROJECT / name).is_dir():
            shutil.copytree(PROJECT / name, session.project / name, ignore=shutil.ignore_patterns("__pycache__"))
        else:
            shutil.copy2(PROJECT / name, session.project / name)
    session.home.mkdir()
    if (HOMES / person).is_dir():
        shutil.copytree(HOMES / person, session.home, dirs_exist_ok=True)


async def claude_code(prompt: str, person: str = "carla", folder: Path | None = None, **options) -> Session:
    """Run one prompt in real Claude Code, as `person`, on a copy of the project. `folder` reuses an earlier copy."""
    from claude_agent_sdk import AssistantMessage, ClaudeAgentOptions, ResultError, ResultMessage, SystemMessage, TextBlock, ToolUseBlock, query

    require_key()
    session = Session(folder or Path(tempfile.mkdtemp(prefix="pinewood-")))
    if folder is None:
        copy_for(person, session.project.parent)
    os.environ.pop("CLAUDE_CONFIG_DIR", None)  # it would point back at your own settings
    env = {"HOME": str(session.home), "USERPROFILE": str(session.home), "PYTHON": sys.executable,
           "INSTRUCTIONS_LOG": str(session.log), "TRACKER_TOKEN": "example-token",
           # Wait for the MCP servers before the first turn; by default a slow one is left to connect later.
           "MCP_CONNECTION_NONBLOCKING": "0", "MCP_CONNECT_TIMEOUT_MS": "30000"}
    hook = {"type": "command", "command": sys.executable, "args": [str(HOOK)]}
    settings = json.dumps({"hooks": {"InstructionsLoaded": [{"hooks": [hook]}]}})

    try:
        async for m in query(prompt=prompt, options=ClaudeAgentOptions(
                cwd=session.project, env=env, settings=settings, model=MODEL, **{"max_turns": 25, **options})):
            if isinstance(m, SystemMessage) and m.subtype == "init":
                session.start = m.data
            elif isinstance(m, AssistantMessage):
                for block in m.content:
                    if isinstance(block, ToolUseBlock):
                        session.calls.append((block.name, block.input, bool(m.parent_tool_use_id)))
                    elif isinstance(block, TextBlock) and not m.parent_tool_use_id:
                        session.texts.append(block.text)
            elif isinstance(m, ResultMessage):
                session.result = m
    except ResultError:
        # The SDK raises after an error result. A session stopped by a limit still has a result to print.
        if session.result is None or not session.result.subtype.startswith("error_max"):
            raise
    return session
