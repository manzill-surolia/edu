"""
Which files a pattern such as src/api/**/*.py stands for.

By the rules the Claude Code docs give for `paths`:
    **      any number of folders, also none
    *       any name, inside one folder
    {a,b}   one of these
    ?       one character
    *.md    .md files in every folder
    /*.md   .md files in the project's own folder only
"""

from __future__ import annotations

import posixpath
import re
from functools import lru_cache

#   Good practice: scope a rule with a pattern for a kind of file, such as **/*.test.tsx, so Claude Code applies it wherever such a file sits, in new folders too.

#   Bad practice: listing today's folders, or using * where ** is needed: src/api/*.py skips src/api/handlers/, and a folder added next month never gets the rule.

# Step 4:

# PART finds the special parts of a pattern: **/, **, * and ?.
#   re.compile(...)  makes a regular expression: a pattern for texts
#   r"..."           a raw text: Python leaves every \ in it alone
#   \*\*/            two stars and a slash, as in src/**/x.py
#   \*\*             two stars alone, as at the end of src/**
#   \*               one star, as in *.py (the \ says: a real star)
#   \?               one question mark
#   |                "or": the first of the four that fits here is taken
#   ( )              a group: PART.split() keeps the parts it finds
PART = re.compile(r"(\*\*/|\*\*|\*|\?)")

# MEANS says what each special part stands for, as a regular expression.
#   {"**/": ..., ...}  a dict: each special part -> what it stands for
#   "**/": "(?:.*/)?"  any folders or none: src/**/x.py fits src/x.py
#   "**": ".*"         any characters, slashes too
#   "*": "[^/]*"       any characters but a slash: a name in one folder
#   "?": "[^/]"        one character that is not a slash
MEANS = {"**/": "(?:.*/)?", "**": ".*", "*": "[^/]*", "?": "[^/]"}


def project_path(path: str) -> str:
    """One spelling for a path in the project: ./src\\api/x.py is src/api/x.py. No path at all is an error, because it
    would look like a file that no pattern matches."""
    if not isinstance(path, str) or not path.strip():
        raise ValueError(f"this needs the path of a file, not {path!r}")
    return posixpath.normpath(path.strip().replace("\\", "/"))


def outside(path: str) -> bool:
    return path.startswith(("../", "/", "~"))


def expand(pattern: str) -> list[str]:
    """src/*.{ts,tsx} means src/*.ts and src/*.tsx."""
    group = re.search(r"\{([^{}]*)\}", pattern)
    if not group:
        return [pattern]
    return [p for part in group[1].split(",") for p in expand(pattern[:group.start()] + part + pattern[group.end():])]


@lru_cache(maxsize=None)  # a run asks for the same few patterns thousands of times
def regex_of(pattern: str) -> re.Pattern:
    if "[" in pattern or pattern.startswith("!"):  # better no answer than a wrong one
        raise ValueError(f"this model doesn't know the pattern {pattern!r}")
    if "/" not in pattern:
        pattern = "**/" + pattern
    return re.compile("".join(MEANS.get(part, re.escape(part)) for part in PART.split(pattern.removeprefix("/"))))


def matches(pattern: str, path: str) -> bool:
    """`path` starts from the project's folder and has forward slashes."""
    return regex_of(pattern).fullmatch(path) is not None


def matches_any(patterns: list[str], path: str) -> bool:
    return any(matches(p, path) for pattern in patterns for p in expand(pattern))


def fits(paths: list[str], path: str) -> bool:
    """Does a rule with these `paths` load for this file? It is enough when a pattern stands for a folder on the way to the
    file: src/api and src/api/* are the whole of src/api/, and src/api/*.py is not. Upper and lower case are the same. The docs
    don't say these two things, but Claude Code does them (2.1.357, tried with real rules)."""
    parts = path.lower().split("/")
    on_the_way = ["/".join(parts[:i]) for i in range(1, len(parts) + 1)]
    patterns = [pattern.lower().rstrip("/") for pattern in paths]
    return any(matches_any(patterns, place) for place in on_the_way)
