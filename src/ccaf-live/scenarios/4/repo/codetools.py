"""
The coding tools and the agent loop, shared by the pages.

Read, Write, Edit, Grep, Glob and Bash here are small versions of Claude Code's built-in tools: same
names, same main arguments, same rules (Edit's text must match exactly once). With the Agent SDK you
get the real ones and write none of this; here you can read what they do.

Every tool works on a throwaway copy of legacy/, so no page changes the sample code.
"""

from __future__ import annotations

import json
import re
import shutil
import sys
import tempfile
import textwrap
from pathlib import Path

from claude_env import LIVE, MODEL

HERE = Path(__file__).resolve().parent
LEGACY = HERE / "legacy"
TEST_COMMAND = "python tests.py"


class ToolError(Exception):
    """A failure Claude should read and react to."""


class Workspace:
    """A temporary copy of the legacy code, and the tools that work on it."""

    def __init__(self, source: Path = LEGACY):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name).resolve() / "depot"
        shutil.copytree(source, self.root, ignore=shutil.ignore_patterns("__pycache__"))

    def files(self) -> list[str]:
        """All text files, as paths from the project root."""
        return sorted(p.relative_to(self.root).as_posix() for p in self.root.rglob("*")
                      if p.is_file() and "__pycache__" not in p.parts)

    def path(self, name: str) -> Path:
        full = (self.root / name).resolve()  # an absolute name replaces root, so it is checked too
        if full != self.root and self.root not in full.parents:
            raise ToolError(f"{name} is outside the project")
        return full

    def text(self, name: str) -> str:
        path = self.path(name)
        if not path.is_file():
            raise ToolError(f"{name} does not exist")
        return path.read_text(encoding="utf-8")

    # -- the tools ---------------------------------------------------------
    def Glob(self, pattern: str) -> str:
        """File NAMES that match. Never opens a file."""
        hits = sorted(p.relative_to(self.root).as_posix() for p in self.root.glob(pattern)
                      if p.is_file() and "__pycache__" not in p.parts)
        return "\n".join(hits) or "No files found"

    def Grep(self, pattern: str, path: str = ".", output_mode: str = "files_with_matches") -> str:
        """File CONTENTS that match a regular expression. By default it returns only the file names."""
        try:
            wanted = re.compile(pattern)
        except re.error as exc:
            raise ToolError(f"bad pattern: {exc}") from None
        start, lines, names = self.path(path), [], []
        for name in self.files():
            full = self.root / name
            if start not in (full, *full.parents):
                continue
            hits = [f"{name}:{n}: {line.strip()}" for n, line in enumerate(self.text(name).splitlines(), 1) if wanted.search(line)]
            lines += hits
            names += [name] if hits else []
        return "\n".join(lines if output_mode == "content" else names) or "No matches found"

    def Read(self, file_path: str) -> str:
        """The whole file, with line numbers."""
        return "\n".join(f"{n}\t{line}" for n, line in enumerate(self.text(file_path).splitlines(), 1))

    def Edit(self, file_path: str, old_string: str, new_string: str, replace_all: bool = False) -> str:
        """Swap one exact piece of text. It must occur once, or the tool can't know which one you mean."""
        body = self.text(file_path)
        count = body.count(old_string) if old_string else 0
        if count == 0:
            raise ToolError("old_string was not found in the file")
        if count > 1 and not replace_all:
            raise ToolError(f"{count} matches of old_string, and replace_all is false.\n"
                            "Add surrounding lines so it matches once,\nor set replace_all to change every match.")
        self.path(file_path).write_text(body.replace(old_string, new_string), encoding="utf-8")
        return f"{file_path} updated, places changed: {count}"

    def Write(self, file_path: str, content: str) -> str:
        """Create a file, or replace ALL of an existing one."""
        path = self.path(file_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
        return f"{file_path} written"

    def Bash(self, command: str) -> str:
        """Runs one allowed command. A real agent needs Bash to run things; this one needs only the tests."""
        if command.strip() != TEST_COMMAND:
            raise ToolError(f"only `{TEST_COMMAND}` is allowed here")
        code, output = self._run_tests()
        if code:
            raise ToolError(f"exit code {code}\n{output}")
        return output

    def _run_tests(self) -> tuple[int, str]:
        if LIVE:  # Claude has edited this code, so run it in a separate process with a time limit
            import subprocess
            done = subprocess.run([sys.executable, "-B", "tests.py"], cwd=self.root, capture_output=True, text=True, timeout=30)
            return done.returncode, (done.stdout + done.stderr[-800:]).strip()
        # A browser can't start a second process, so the scripted run executes the same file in this one.
        import contextlib
        import io
        import runpy

        def forget() -> None:
            for name in [m for m in sys.modules if m == "shop" or m.startswith("shop.")]:
                del sys.modules[name]

        out, code, keep = io.StringIO(), 0, sys.dont_write_bytecode
        sys.path.insert(0, str(self.root))
        sys.dont_write_bytecode = True
        forget()
        try:
            with contextlib.redirect_stdout(out):
                runpy.run_path(str(self.root / "tests.py"), run_name="__main__")
        except SystemExit as exc:
            code = int(exc.code or 0)
        finally:
            sys.path.remove(str(self.root))
            sys.dont_write_bytecode = keep
            forget()
        return code, out.getvalue().strip()


def schema(name: str, description: str, required: dict, optional: dict | None = None) -> dict:
    """One tool definition for the Messages API."""
    return {"name": name, "description": description,
            "input_schema": {"type": "object", "properties": {**required, **(optional or {})},
                             "required": list(required), "additionalProperties": False}}


STR = {"type": "string"}
BUILT_IN = {
    "Glob": schema("Glob", "Find files by NAME pattern, e.g. **/*.py. Does not look inside files; use Grep for that.", {"pattern": STR}),
    "Grep": schema("Grep", "Search file CONTENTS with a regular expression. Returns file names, or file:line: text with "
                           "output_mode 'content'. Use Glob to find files by name.",
                   {"pattern": STR}, {"path": STR, "output_mode": {"type": "string", "enum": ["files_with_matches", "content"]}}),
    "Read": schema("Read", "Read one whole file. Find the right file with Grep or Glob first.", {"file_path": STR}),
    "Edit": schema("Edit", "Replace an exact piece of text in a file. old_string must occur exactly once, unless "
                           "replace_all is true, which changes every match.",
                   {"file_path": STR, "old_string": STR, "new_string": STR}, {"replace_all": {"type": "boolean"}}),
    "Write": schema("Write", "Create a file, or replace the whole content of an existing one. To change part of a file use Edit.",
                    {"file_path": STR, "content": STR}),
    "Bash": schema("Bash", f"Run a command. Only `{TEST_COMMAND}` is allowed.", {"command": STR}),
}


def say(words: str, first: str = "", indent: str = "      ") -> None:
    """Print text wrapped to a narrow terminal, keeping its line breaks."""
    for line in words.splitlines() or [""]:
        print(textwrap.fill(line, 58, initial_indent=first, subsequent_indent=indent, break_on_hyphens=False))
        first = indent


def show(name: str, tool_input: dict, output: str, tag: str, limit: int = 6) -> None:
    """Print one tool call and the first lines of its result."""
    call = f"{tag} {name}({', '.join(f'{k}={v!r}' for k, v in tool_input.items())})"
    if len(call) <= 58:
        print(call)
    else:  # one argument per line, with multi-line text shown as text
        print(f"{tag} {name}")
        for key, value in tool_input.items():
            print(f"      {key}: " + str(value).replace("\n", "\n" + " " * (len(key) + 8)))
    lines = output.splitlines() or [""]
    for n, line in enumerate(lines[:limit]):
        print(("   -> " if n == 0 else "      ") + line)
    if len(lines) > limit:
        print(f"      ... {len(lines) - limit} more lines")


def run_agent(client, messages: list, system: str, tools: list[dict], functions: dict, on_call=None, max_rounds: int = 25) -> str:
    """The loop from scenario 1: run what Claude asks for until stop_reason is end_turn.

    `messages` is changed in place, so the caller keeps the history. `functions` maps a tool name to the
    function that runs it. on_call(round, name, input, output) prints or records each call."""
    for round_no in range(1, max_rounds + 1):
        response = client.messages.create(model=MODEL, max_tokens=16000, system=system, tools=tools, messages=messages)
        messages.append({"role": "assistant", "content": response.content})
        if response.stop_reason == "end_turn":
            return "".join(b.text for b in response.content if b.type == "text")
        if response.stop_reason != "tool_use":  # max_tokens, refusal...: a tool call in it may be cut off, so run nothing
            return f"[stopped early: {response.stop_reason}]"
        results = []
        for block in response.content:
            if block.type != "tool_use":
                continue
            try:
                output, failed = functions[block.name](**block.input), False
            except Exception as exc:  # noqa: BLE001 - every failure goes back to Claude as a result it can read
                output, failed = f"Error: {exc}", True
            output = output if isinstance(output, str) else json.dumps(output)
            if on_call:
                on_call(round_no, block.name, block.input, output)
            results.append({"type": "tool_result", "tool_use_id": block.id, "content": output, "is_error": failed})
        messages.append({"role": "user", "content": results})
    return "[stopped: round limit reached]"
