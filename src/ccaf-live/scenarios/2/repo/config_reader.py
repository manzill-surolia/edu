"""Reads the frontmatter (the part between the --- lines) of a rule, command or skill file.

The pages here read configuration and never call Claude, so they need no key and no YAML package. This reader knows only
the few forms these files use: `key: value`, `key: [a, b]`, and a list with one `- item` per line.
"""

from __future__ import annotations

from pathlib import Path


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
        if line.strip().startswith("- "):
            fields[key] = (fields[key] or []) + [scalar(line.strip()[2:])]
        elif line.strip():
            key, _, value = line.partition(":")
            value = value.strip()
            in_brackets = value.startswith("[") and value.endswith("]")
            fields[key] = [scalar(v) for v in value[1:-1].split(",")] if in_brackets else scalar(value)
    return fields, "\n".join(lines[end + 1:]).strip() + "\n"


def tokens(text: str) -> int:
    return len(text) // 4  # rough: about 4 characters per token
