"""
The three tools the skill works with: Glob finds files, Grep searches in them, Read shows one.

They have the names and the main inputs of Claude Code's own tools, but they are small copies that see src/ only. So the
skill can't change a file, and it can't reach .env or anything outside this project.
"""

from __future__ import annotations

import re

from checks.config_files import matches
from checks.discovery import PROJECT


def tool(name: str, description: str, **fields: str) -> dict:
    """A tool definition whose inputs are all required strings."""
    return {"name": name, "description": description, "input_schema": {
        "type": "object", "properties": {key: {"type": "string", "description": text} for key, text in fields.items()},
        "required": list(fields), "additionalProperties": False}}


TOOLS = [
    tool("Glob", "Lists the files whose path matches a pattern, one per line. Use it first, to see what is there.",
         pattern="A pattern such as src/**/*.ts or src/**/*.{ts,tsx}"),
    tool("Grep", "Searches every file under src/ for a regular expression. Returns path:line: text for each hit.",
         pattern="A regular expression, for one line of code"),
    tool("Read", "Returns one file with line numbers.", file_path="The path from the project's folder: src/server.ts"),
]


def source_files() -> list[str]:
    return sorted(p.relative_to(PROJECT).as_posix() for p in (PROJECT / "src").rglob("*.ts*") if p.is_file())


def lines_of(name: str) -> list[str]:
    return (PROJECT / name).read_text(encoding="utf-8").splitlines()


def run_tool(name: str, args: object) -> tuple[str, bool]:
    """(what the tool returns, did it go wrong?). A bad input is an error that Claude can read, never a crash."""
    wanted = {t["name"]: t["input_schema"]["required"][0] for t in TOOLS}.get(name)
    if wanted is None:
        return f"There is no tool {name}. Use Glob, Grep or Read.", True
    value = args.get(wanted) if isinstance(args, dict) else None
    if not isinstance(value, str) or not value.strip():
        return f"{name} needs {wanted}, a text that isn't empty.", True
    files = source_files()
    if name == "Read":
        path = value.strip().removeprefix("./")
        if path not in files:
            return f"There is no file {value} in src/. Use Glob to see the files.", True
        return "\n".join(f"{n}\t{line}" for n, line in enumerate(lines_of(path), 1)), False
    if name == "Glob":
        return "\n".join(f for f in files if matches(value.strip().removeprefix("./"), f)) or "no files", False
    try:
        pattern = re.compile(value)
    except re.error as problem:
        return f"This is not a regular expression: {problem}", True
    hits = [f"{file}:{n}: {line.strip()}" for file in files for n, line in enumerate(lines_of(file), 1) if pattern.search(line)]
    return "\n".join(hits) or "no hits", False
