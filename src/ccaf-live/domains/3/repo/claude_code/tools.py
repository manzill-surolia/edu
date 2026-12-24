"""
The tools Claude gets in a run: Claude Code's names, on a copy of the code.

The copy is a dict in memory, {path: text}.
  - A run can change and delete files; the repository stays as it is.
  - verdict() in claude_code/skills.py decides first if a call may run.
  - A call that can't work returns an error Claude can read, no crash.
"""

from __future__ import annotations

import re
import shlex
from fnmatch import fnmatchcase

from claude_code.files import PROJECT
from claude_code.globs import matches_any, project_path

CODE = (".py", ".ts", ".tsx", ".sql")


def tool(name: str, description: str, /, **properties: str) -> dict:
    return {"name": name, "description": description, "input_schema": {
        "type": "object", "properties": {p: {"type": "string", "description": d} for p, d in properties.items()},
        "required": [p for p in properties if p != "path"], "additionalProperties": False}}


TOOLS = [
    tool("Read", "Read one file.", file_path="For example src/api/clients/payments.py"),
    tool("Glob", "List the files that a pattern stands for.", pattern="For example src/api/**/*.py"),
    tool("Grep", "Find the lines that match a regular expression. Answers path:line:text.",
         pattern="A regular expression", path="A file or folder. Leave it out to search all files."),
    tool("Edit", "Replace one piece of text in a file.", file_path="The file",
         old_string="The text to replace. It must be in the file exactly once.", new_string="The new text"),
    tool("Write", "Create a file, or replace all of its text.", file_path="The file", content="All of its text"),
    tool("Bash", "Run a shell command. This copy of the shop knows three: git grep, mv and rm.", command="The command"),
]
MAY_BE_EMPTY = {"new_string", "content"}

# The built-in subagents that a skill can name in `agent`.
# Explore and Plan can't change a file with a tool of their own.
AGENT_TOOLS = {"general-purpose": TOOLS} | {a: [t for t in TOOLS if t["name"] not in ("Edit", "Write")] for a in ("Explore", "Plan")}


def copy_of_the_shop() -> dict[str, str]:
    """The code in src/. No .env, no settings and no instruction files, so no run can reach them."""
    return {path.relative_to(PROJECT).as_posix(): path.read_text(encoding="utf-8")
            for path in sorted((PROJECT / "src").rglob("*")) if path.suffix in CODE and "node_modules" not in path.parts}


def use_tool(name: str, given: dict, files: dict[str, str]) -> tuple[str, bool]:
    """Runs one call on the copy. Returns the text for Claude, and whether it is an error."""
    definition = next((t for t in TOOLS if t["name"] == name), None)
    if definition is None:
        return f"No such tool available: {name}.", True
    for field in definition["input_schema"]["required"]:
        value = given.get(field)
        if not isinstance(value, str) or (not value.strip() and field not in MAY_BE_EMPTY):
            return f"{name} needs {field}, not {value!r}.", True
    try:
        return RUN[name](files, **{k: v for k, v in given.items() if k in definition["input_schema"]["properties"]}), False
    except (LookupError, ValueError, re.error) as problem:
        return f"{name}: {problem.args[0] if problem.args else problem}", True


def the_file(files: dict[str, str], path: str) -> str:
    path = project_path(path)
    if path not in files:
        raise LookupError(f"there is no file {path}")
    return path


def read(files, file_path):
    return files[the_file(files, file_path)]


def list_files(files, pattern):
    return "\n".join(p for p in sorted(files) if matches_any([pattern], p)) or "No files found"


def search(files, pattern, path=None):
    where = [project_path(path)] if path else ["*"]
    found = []
    for p in sorted(files):
        # Only the files in a folder of `where`, or whose path fnmatchcase() fits.
        if not any(p.startswith(w + "/") or fnmatchcase(p, w) for w in where):
            continue
        # Each line that re.search(pattern, line) matches, as "file:number:line".
        for n, line in enumerate(files[p].splitlines(), 1):
            if re.search(pattern, line):
                found.append(f"{p}:{n}:{line}")
    return "\n".join(found) or "No matches found"


def edit(files, file_path, old_string, new_string):
    path = the_file(files, file_path)
    if (times := files[path].count(old_string)) != 1:
        raise ValueError(f"old_string is {times} times in {path}, and it has to be there once")
    files[path] = files[path].replace(old_string, new_string)
    return f"{path} has been updated."


def write(files, file_path, content):
    files[project_path(file_path)] = content
    return f"{project_path(file_path)} has been written."


def bash(files, command):
    words = shlex.split(command)
    if words[:2] == ["git", "grep"]:
        pattern, *paths = [w for w in words[2:] if not w.startswith("-")] or [""]
        return search(files, pattern, *paths[:1])
    if words[0] == "rm":
        for path in [the_file(files, w) for w in words[1:] if not w.startswith("-")]:
            del files[path]
        return "(Bash completed with no output)"
    if words[0] == "mv" and len(words) == 3:
        path, target = the_file(files, words[1]), project_path(words[2])
        files[target] = files.pop(path)
        return "(Bash completed with no output)"
    raise ValueError(f"this copy of the shop knows only git grep, rm and mv with two files, not {command}")


RUN = {"Read": read, "Glob": list_files, "Grep": search, "Edit": edit, "Write": write, "Bash": bash}
