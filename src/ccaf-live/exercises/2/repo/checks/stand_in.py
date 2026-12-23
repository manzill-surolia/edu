"""
Scripted runs only: a small stand-in for Claude Code, with its loop and its file tools.

The tools work on the project's real code, but on a copy in memory, so no run changes a file. With --live,
checks/claude_code.py starts the real thing. Only project_files() is used then, to see which files changed.
"""

from __future__ import annotations

from pathlib import Path

from checks.team import PROJECT
from claude_env import MODEL, ScriptedClient


def project_files(root: Path = PROJECT) -> dict[str, str]:
    """The app's code, by path. package.json is part of it: it names the libraries."""
    paths = [root / "package.json", *sorted((root / "src").rglob("*.ts*"))]
    return {p.relative_to(root).as_posix(): p.read_text(encoding="utf-8") for p in paths}


def grep(word: str, files: dict[str, str]) -> str:
    hits = [f"{path}:{n}: {line.strip()}" for path, body in files.items() for n, line in enumerate(body.splitlines(), 1) if word in line]
    return "\n".join(hits) or "no matches"


def run_tool(name: str, args: dict, files: dict[str, str]) -> tuple[str, bool]:
    """Grep, Read, Edit and Write on `files`. Returns (text, went_wrong)."""
    if name == "Grep":
        return grep(args["pattern"], files), False
    path = args["file_path"]
    if name == "Read":
        return (files[path], False) if path in files else (f"There is no file {path}.", True)
    if name == "Write":
        files[path] = args["content"]
    elif files.get(path, "").count(args["old_string"]) != 1:
        return "old_string must match exactly once.", True
    else:
        files[path] = files[path].replace(args["old_string"], args["new_string"])
    return "done", False


def agent_loop(replies: list, messages: list, use_tool) -> str:
    """Play the replies back. Adds to `messages`, returns the closing answer.
    `use_tool(name, input)` returns (text, went_wrong): that is where a check puts its permission rule."""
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
