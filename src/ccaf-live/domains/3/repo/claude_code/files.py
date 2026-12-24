"""
The files Claude Code takes instructions from: which ones a clone has, and what of each one reaches Claude.

Everything here works on {path: text}. A path in the repository starts from the project's folder (src/api/CLAUDE.md),
a path in somebody's home folder starts with ~/ (~/.claude/CLAUDE.md). So a set-up can be real files, or a few lines
in a test.
"""

from __future__ import annotations

import posixpath
import re
from fnmatch import fnmatchcase
from functools import lru_cache
from pathlib import Path

PROJECT = Path(__file__).resolve().parents[1]
HOMES = PROJECT / "home-example"
FENCE = re.compile(r"(^```.*?^```[^\n]*$)", re.S | re.M)
IMPORT = re.compile(r"(?:^|(?<=\s))@((?:\\ |[^\s\\])+)", re.M)


def file_names(root: Path = PROJECT) -> list[str]:
    """Every file that a clone of the repository has. What .gitignore names stays on the laptop it is on: your own
    CLAUDE.local.md is not in here, so it can't hide that a teammate lacks something."""
    ignored = [line.strip().strip("/") for line in (root / ".gitignore").read_text(encoding="utf-8").splitlines()
               if line.strip() and not line.startswith("#")] + [HOMES.name, ".git"]
    names = [path.relative_to(root) for path in sorted(root.rglob("*")) if path.is_file()]
    kept = []
    for name in names:
        # A file stays out when fnmatchcase() finds that its path, or a folder on it, fits a line of .gitignore.
        hidden = False
        for part in (name.as_posix(), *name.parts):
            for pattern in ignored:
                if fnmatchcase(part, pattern):
                    hidden = True
        if not hidden:
            kept.append(name.as_posix())
    return kept


def in_git(root: Path = PROJECT) -> dict[str, str]:
    """Every Markdown file that a clone of the repository has, with its text."""
    return {name: (root / name).read_text(encoding="utf-8") for name in file_names(root) if name.endswith(".md")}


def home_of(who: str) -> dict[str, str]:
    """The Markdown files in one developer's home folder. A new laptop has none."""
    return {f"~/{path.relative_to(HOMES / who).as_posix()}": path.read_text(encoding="utf-8")
            for path in sorted((HOMES / who).rglob("*.md"))}


def value(raw: str) -> str | bool:
    raw = raw.strip()
    if raw.startswith("*"):  # in YAML an unquoted * starts an alias, not a pattern
        raise ValueError(f"put quotes around {raw}")
    if len(raw) > 1 and raw[0] in "\"'" and raw[-1] == raw[0]:
        return raw[1:-1]
    return {"true": True, "false": False}.get(raw.lower(), raw)


def split_frontmatter(text: str) -> tuple[dict, str]:
    """(fields, body) of a rule, command or skill file. Knows only the YAML these files use: `key: value`, `key: [a, b]`,
    a list with one `- item` per line, and # comments. A text without frontmatter gives ({}, the whole text)."""
    lines = text.splitlines()
    if not lines or lines[0] != "---" or "---" not in lines[1:]:
        return {}, text
    end = lines.index("---", 1)
    fields: dict = {}
    key = ""
    for line in map(str.strip, lines[1:end]):
        if not line or line.startswith("#"):
            continue
        if line.startswith("- "):
            fields[key] = [*(fields[key] or []), value(line[2:])]
        else:
            key, _, rest = line.partition(":")
            rest = rest.strip()
            in_brackets = rest.startswith("[") and rest.endswith("]")
            fields[key] = [value(v) for v in rest[1:-1].split(",") if v.strip()] if in_brackets else value(rest)
    return fields, "\n".join(lines[end + 1:]).strip() + "\n"


def rule_paths(text: str) -> list[str]:
    """The patterns of a rule. `paths` can be a list or one string with commas. No paths: the rule loads at launch."""
    paths = split_frontmatter(text)[0].get("paths") or []
    if isinstance(paths, str):  # a comma inside braces belongs to the pattern: src/*.{ts,tsx}
        return [p.strip() for p in re.split(r",(?![^{}]*\})", paths) if p.strip()]
    return paths


def is_rule(name: str) -> bool:
    return ".claude/rules/" in name


@lru_cache(maxsize=None)  # each session reads the same files again
def visible_text(name: str, text: str) -> str:
    """What of a file reaches Claude. The memory docs say that Claude Code takes the frontmatter off a rule and block
    comments (<!-- -->) out of a CLAUDE.md, except inside a code block. They promise it for no other file."""
    if is_rule(name):
        return split_frontmatter(text)[1]
    if posixpath.basename(name) != "CLAUDE.md":
        return text
    return "".join(part if FENCE.fullmatch(part) else re.sub(r"^<!--.*?-->[ \t]*\n?", "", part, flags=re.S | re.M)
                   for part in FENCE.split(text))


def lines_of(name: str, text: str) -> set[str]:
    """Every line of a file that reaches Claude, without its list mark."""
    return {line.strip().removeprefix("- ") for line in visible_text(name, text).splitlines()}


def imports(name: str, text: str) -> list[str]:
    """The files that this one imports with @path. A path starts from the folder of the file that names it, and ~ is
    the home folder of whoever runs Claude Code. In backticks or a code block a path is only text."""
    body = re.sub(r"`[^`\n]*`", "", FENCE.sub("", visible_text(name, text)))
    targets = [t.replace("\\ ", " ") for t in IMPORT.findall(body)]
    return [t if t.startswith("~/") else posixpath.normpath(posixpath.join(posixpath.dirname(name), t)) for t in targets]
