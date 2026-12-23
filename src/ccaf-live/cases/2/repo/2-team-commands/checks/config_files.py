"""
Reads the files that Claude Code reads: the part between the --- lines of a command or skill, and .gitignore.

It knows only the forms these files use: `key: value`, `key: [a, b]`, a list with one `- item` per line, and # comments.
"""

from __future__ import annotations

import re
from pathlib import Path

YES = {"true", "yes", "on", "1"}  # the ways to say yes in a field such as disable-model-invocation


def scalar(raw: str) -> str:
    raw = raw.strip()
    return raw[1:-1] if len(raw) > 1 and raw[0] in "\"'" and raw[-1] == raw[0] else raw


def is_true(value: object) -> bool:
    return str(value).strip().lower() in YES


def read(path: Path) -> tuple[dict, str]:
    """(fields, text). Only a --- in the very first line starts the fields. Without it the whole file is the prompt."""
    source = path.read_text(encoding="utf-8")
    lines = source.splitlines()
    if not lines or lines[0].rstrip() != "---" or "---" not in lines[1:]:
        return {}, source
    end, fields, key = lines.index("---", 1), {}, ""
    for line in lines[1:end]:
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        if line.lstrip().startswith("- ") and key:
            fields[key] = (fields[key] or []) + [scalar(line.lstrip()[2:])]
            continue
        key, _, value = (part.strip() for part in line.partition(":"))
        in_brackets = value.startswith("[") and value.endswith("]")
        fields[key] = [scalar(item) for item in value[1:-1].split(",")] if in_brackets else scalar(value)
    return fields, "\n".join(lines[end + 1:]).strip() + "\n"


def matches(pattern: str, path: str) -> bool:
    """One pattern with * (in one folder), ** (across folders) and {ts,tsx}, against a path with forward slashes."""
    if group := re.search(r"\{([^{}]*)\}", pattern):
        return any(matches(pattern[:group.start()] + part + pattern[group.end():], path) for part in group[1].split(","))
    parts = re.split(r"(\*\*/|\*\*|\*|\?)", pattern)
    signs = {"**/": "(?:.*/)?", "**": ".*", "*": "[^/]*", "?": "[^/]"}
    return re.fullmatch("".join(signs.get(part, re.escape(part)) for part in parts), path) is not None


def hidden_by(lines: tuple[str, ...], name: str) -> bool:
    """Does git leave this file out? As git does it: from the top folder down, the last line that matches decides, and
    a line with ! takes something back in, but nothing inside a folder that is left out."""
    steps = name.split("/")
    for depth in range(1, len(steps) + 1):
        place, is_folder, hidden = "/".join(steps[:depth]), depth < len(steps), False
        for line in lines:
            pattern = line.removeprefix("!")
            only_folders, pattern = pattern.endswith("/"), pattern.rstrip("/")
            pattern = pattern.removeprefix("/") if "/" in pattern else f"**/{pattern}"  # a bare name counts in every folder
            if matches(pattern, place) and (is_folder or not only_folders):
                hidden = not line.startswith("!")
        if hidden:
            return True
    return False


def git_ignore(project: Path) -> tuple[str, ...]:
    """The lines of .gitignore that say something."""
    file = project / ".gitignore"
    lines = file.read_text(encoding="utf-8").splitlines() if file.is_file() else []
    return tuple(line.strip() for line in lines if line.strip() and not line.startswith("#"))
