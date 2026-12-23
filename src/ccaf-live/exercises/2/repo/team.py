"""
Helpers for the five steps: where the sample files are, how to read them, and how to start real Claude Code.

team-project/   the repository the whole team shares. Everything in it is committed.
home-example/   one pretend home folder per person. Yours (~) is never read or changed.
"""

from __future__ import annotations

import json
import os
import shutil
import sys
import tempfile
from pathlib import Path

from claude_env import MODEL, ScriptedClient, require_key

HERE = Path(__file__).resolve().parent
PROJECT = HERE / "team-project"
HOMES = HERE / "home-example"
TEAM = ["alice", "ben", "carla"]  # carla started today: she has no home-example folder, so no personal settings


def check(name: str, ok: bool) -> None:
    print(("PASS " if ok else "FAIL ") + name)


def read_frontmatter(path: Path) -> tuple[dict, str]:
    return split_frontmatter(path.read_text(encoding="utf-8"))


def split_frontmatter(text: str) -> tuple[dict, str]:
    """Split a rule or skill file into its settings (between the --- lines) and its text.
    Handles the YAML these files use: `key: value` and `key: ["a", "b"]`."""
    if not text.startswith("---\n"):
        return {}, text
    head, _, body = text[4:].partition("\n---\n")
    fields = {}
    for line in head.splitlines():
        key, _, value = line.partition(":")
        value = value.strip()
        fields[key.strip()] = json.loads(value) if value[:1] in '["' else value
    return fields, body.strip()


def agent_loop(replies: list, messages: list, use_tool) -> str:
    """The scripted runs' stand-in for Claude Code's own loop. Adds to `messages`, returns the closing answer.
    `use_tool(name, input)` returns (text, went_wrong): that is where each step puts its permission check."""
    client = ScriptedClient(replies)
    while True:
        response = client.messages.create(model=MODEL, max_tokens=16000, messages=messages)
        messages.append({"role": "assistant", "content": response.content})
        if response.stop_reason != "tool_use":
            return "".join(b.text for b in response.content if b.type == "text")
        results = []
        for block in response.content:
            if block.type == "tool_use":
                output, wrong = use_tool(block.name, block.input)
                results.append({"type": "tool_result", "tool_use_id": block.id, "content": output, "is_error": wrong})
        messages.append({"role": "user", "content": results})


# ---------------------------------------------------------------------------
# Only for --live: the Agent SDK runs the real Claude Code on throwaway copies.
# ---------------------------------------------------------------------------
class Session:
    """What one real Claude Code session did."""

    def __init__(self, folder: Path):
        self.project = folder / "team-project"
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


async def claude_code(prompt: str, person: str = "carla", folder: Path | None = None, **options) -> Session:
    """Run one prompt in real Claude Code, as `person`, on a copy of the project. `folder` reuses an earlier copy."""
    from claude_agent_sdk import AssistantMessage, ClaudeAgentOptions, ResultError, ResultMessage, SystemMessage, TextBlock, ToolUseBlock, query

    require_key()
    session = Session(folder or Path(tempfile.mkdtemp(prefix="pinewood-")))
    if folder is None:
        shutil.copytree(PROJECT, session.project)
        session.home.mkdir()
        if (HOMES / person).is_dir():
            shutil.copytree(HOMES / person, session.home, dirs_exist_ok=True)
    os.environ.pop("CLAUDE_CONFIG_DIR", None)  # it would point back at your own settings
    env = {"HOME": str(session.home), "USERPROFILE": str(session.home), "PYTHON": sys.executable,
           "INSTRUCTIONS_LOG": str(session.log), "TRACKER_TOKEN": "example-token",
           # Wait for the MCP servers before the first turn; by default a slow one is left to connect later.
           "MCP_CONNECTION_NONBLOCKING": "0", "MCP_CONNECT_TIMEOUT_MS": "30000"}
    hook = {"type": "command", "command": sys.executable, "args": [str(session.project / "tools" / "log_instructions.py")]}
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
