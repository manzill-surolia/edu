"""
What every check needs: who is on the team, where the files are, how to read a rule's or skill's settings.

  the project's root   what the whole team shares. Everything in it is committed.
  home-example/        one pretend home folder per person. Yours (~) is never read or changed.
"""

from __future__ import annotations

import re
from pathlib import Path

PROJECT = Path(__file__).resolve().parents[1]
HOMES = PROJECT / "home-example"
TEAM = ["alice", "ben", "carla"]  # carla started today: she has no home-example folder, so no personal settings
COMMA = re.compile(r",(?![^{}]*\})")  # between two items, not the one inside {ts,tsx}


def check(name: str, ok: bool) -> None:
    print(("PASS " if ok else "FAIL ") + name)


def read_frontmatter(path: Path) -> tuple[dict, str]:
    return split_frontmatter(path.read_text(encoding="utf-8"))


def split_frontmatter(text: str) -> tuple[dict, str]:
    """Split a rule or skill file into its settings (between the --- lines) and its text.
    Handles the YAML these files need: `key: value`, `# comment`, and a list as ["a", "b"] or one `- item` per line.
    `paths` may also be one string with commas."""
    if not text.startswith("---\n"):
        return {}, text
    head, _, body = text[4:].partition("\n---\n")
    fields, key = {}, ""
    for line in map(str.strip, head.splitlines()):
        if not line or line.startswith("#"):
            continue
        if line.startswith("- "):  # one item of the list that the last `key:` started
            fields[key] = [*fields[key], unquote(line[2:])]
            continue
        key, _, value = line.partition(":")
        key, value = key.strip(), value.strip()
        in_brackets = value.startswith("[")
        items = COMMA.split(value[1:-1] if in_brackets else value)
        fields[key] = [unquote(i) for i in items if i.strip()] if in_brackets or key == "paths" else unquote(value)
    return fields, body.strip()


def unquote(value: str) -> str:
    return value.strip().strip("\"'")
