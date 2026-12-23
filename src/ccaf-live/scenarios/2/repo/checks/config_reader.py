"""
Finds and reads the project's configuration files. The programs in this folder share it.

They read configuration and never call Claude, so they need no key and no YAML package. read() knows only the forms
these files use in their frontmatter (the part between the --- lines): `key: value`, `key: [a, b]`, a list with one
`- item` per line, and # comments.
"""

from __future__ import annotations

import re
from pathlib import Path

PROJECT = Path(__file__).resolve().parents[1]


def scalar(raw: str) -> str | bool:
    raw = raw.strip()
    if raw.startswith("*"):
        raise ValueError(f"put quotes around {raw}")  # in YAML an unquoted * starts an alias, not a pattern
    if len(raw) > 1 and raw[0] in "\"'" and raw[-1] == raw[0]:
        return raw[1:-1]
    return {"true": True, "false": False}.get(raw.lower(), raw)


def read(path: Path) -> tuple[dict, str]:
    """Returns (fields, body). A file without frontmatter gives ({}, the whole text)."""
    source = path.read_text(encoding="utf-8")
    lines = source.splitlines()
    if not lines or lines[0] != "---":
        return {}, source
    end = lines.index("---", 1)
    fields: dict = {}
    key = ""
    for line in lines[1:end]:
        if not line.strip() or line.strip().startswith("#"):
            continue
        if line.strip().startswith("- "):
            fields[key] = (fields[key] or []) + [scalar(line.strip()[2:])]
        else:
            key, _, value = line.partition(":")
            value = value.strip()
            in_brackets = value.startswith("[") and value.endswith("]")
            fields[key] = [scalar(v) for v in value[1:-1].split(",")] if in_brackets else scalar(value)
    return fields, "\n".join(lines[end + 1:]).strip() + "\n"


def visible_text(path: Path) -> str:
    """A memory file as Claude gets it. The memory docs say Claude Code strips block HTML comments from CLAUDE.md
    files and removes a rule's frontmatter. They don't say it strips comments anywhere else (CLAUDE.local.md, an
    imported file, a rule's text), so there a comment counts as context."""
    if ".claude" in path.parts and "rules" in path.parts:
        return read(path)[1]
    text = path.read_text(encoding="utf-8")
    if path.name != "CLAUDE.md":
        return text
    return re.sub(r"^<!--.*?-->\n?", "", text, flags=re.S | re.M)


def tokens(text: str) -> int:
    return len(text) // 4  # rough: about 4 characters per token
