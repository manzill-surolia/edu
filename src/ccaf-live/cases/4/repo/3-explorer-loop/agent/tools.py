"""
Grep, Glob and Read: the agent's three tools, and the code behind a call.

Small versions of Claude Code's built-in tools: same names, main inputs.
  - All three only look, and only inside codebase/boxoffice/.
  - A call that can't run returns {"error": ...},
    so Claude can read it and go on.
"""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / "codebase" / "boxoffice"
TEXT, NUMBER = {"type": "string"}, {"type": "integer"}


def definition(name: str, description: str, properties: dict, required: list[str]) -> dict:
    return {"name": name, "description": description,
            "input_schema": {"type": "object", "properties": properties, "required": required, "additionalProperties": False}}


TOOLS = [
    definition("Grep",
               "Search the CONTENTS of the files with a regular expression. Returns file:line: text for each match. "
               "Use it to find an entry point, who calls a function, or every database call. For file names use Glob.",
               {"pattern": {**TEXT, "description": "Python syntax. Put a backslash before ( ) . [ ] to search for the character"},
                "path": {**TEXT, "description": "Only this file or folder, for example accounts/users.py"}}, ["pattern"]),
    definition("Glob",
               "Find files by NAME, for example **/*.py. The pattern starts at the top folder, so *.py finds nothing in a "
               "sub-folder. It doesn't look inside the files; use Grep for that.",
               {"pattern": TEXT}, ["pattern"]),
    definition("Read",
               "Read one file, with line numbers. In a long file the middle is left out, and the result says which lines "
               "are missing: read the file again with offset to see them.",
               {"file_path": {**TEXT, "description": "As Grep and Glob write it, for example web/login.py"},
                "offset": {**NUMBER, "description": "The first line to read, from 1"},
                "limit": {**NUMBER, "description": "How many lines"}}, ["file_path"]),
]


def files(root: Path) -> dict[str, Path]:
    """{"web/login.py": its path} for every file of the codebase, in the same order on every computer."""
    found = {p.relative_to(root).as_posix(): p for p in root.rglob("*") if p.is_file() and "__pycache__" not in p.parts}
    return {name: found[name] for name in sorted(found) if found[name].resolve().is_relative_to(root.resolve())}


def text_of(path: Path) -> list[str]:
    return path.read_text(encoding="utf-8", errors="replace").splitlines()


def name_inside(root: Path, path: str) -> str:
    """The path as the codebase names it. The .env with your key is two folders up, so nothing outside is read."""
    full = (root / path).resolve()
    if not full.is_relative_to(root.resolve()):
        raise ValueError(f"{path} is outside the codebase. Give a path inside it, such as web/login.py.")
    return full.relative_to(root.resolve()).as_posix()


def grep(root: Path, pattern: str, path: str = ".") -> dict:
    try:
        wanted = re.compile(pattern)
    except re.error as problem:
        raise ValueError(f"{pattern!r} is not a regular expression: {problem}. Put \\ before ( ) . and [ ].") from None
    start, every = name_inside(root, path), files(root)
    chosen = [name for name in every if start in (".", name) or name.startswith(start + "/")]
    if not chosen:  # no such file is an error; a file without a match is an answer
        raise ValueError(f"There is no file or folder {path}. Use Glob to find it.")
    hits = []
    # Go through each chosen file's lines from text_of(), numbered from 1; keep each line wanted.search() finds.
    for name in chosen:
        for number, line in enumerate(text_of(every[name]), 1):
            if wanted.search(line):
                hits.append({"file": name, "line": number, "text": line.strip()})
    return {"matches": hits}


def glob(root: Path, pattern: str) -> dict:
    outside = f"{pattern!r} must be a pattern inside the codebase, such as **/*.py."
    if ".." in Path(pattern).parts:
        raise ValueError(outside)  # an empty list would say that there is no such file
    if pattern.endswith("**"):  # web/** means every file below web/; before Python 3.13 pathlib finds only its folders
        pattern += "/*"
    try:
        hits = {p.relative_to(root).as_posix() for p in root.glob(pattern)}
    except (NotImplementedError, IndexError):  # an absolute path
        raise ValueError(outside) from None
    return {"files": [name for name in files(root) if name in hits]}


def read(root: Path, file_path: str, offset: int = 1, limit: int | None = None) -> dict:
    name = name_inside(root, file_path)
    path = files(root).get(name)
    if path is None:
        raise ValueError(f"There is no file {file_path}. Use Glob or Grep to find the right path.")
    lines = text_of(path)
    if offset > max(len(lines), 1):
        raise ValueError(f"{name} has only {len(lines)} lines.")
    return {"file": name, "first": offset, "total": len(lines), "lines": lines[offset - 1:][:limit]}


RUN = {"Grep": grep, "Glob": glob, "Read": read}


def check_input(name: str, args: object) -> dict:
    """The inputs that were given, or a ValueError that says what is wrong with them."""
    schema = next(tool for tool in TOOLS if tool["name"] == name)["input_schema"]
    given = {key: value for key, value in args.items() if value is not None} if isinstance(args, dict) else {}
    for key in schema["required"]:
        if not isinstance(given.get(key), str) or not given[key].strip():
            raise ValueError(f"{name} needs {key}: a text that is not empty.")
    for key, value in given.items():
        kind = schema["properties"].get(key, {}).get("type")
        if kind is None:
            raise ValueError(f"{name} has no input {key}. It takes: {', '.join(schema['properties'])}.")
        if kind == "integer" and (type(value) is not int or value < 1):
            raise ValueError(f"{key} must be a whole number from 1.")
        if kind == "string" and not isinstance(value, str):
            raise ValueError(f"{key} must be a text.")
    return given


def call_tool(name: str, args: object, root: Path = ROOT) -> dict:
    """Run one call. A failure is a result too: {"error": what went wrong and what to do instead}."""
    if name not in RUN:
        return {"error": f"There is no tool {name}. Use {', '.join(RUN)}."}
    try:
        return RUN[name](root, **check_input(name, args))
    except (OSError, ValueError) as problem:
        return {"error": str(problem)}
