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

# Step 4: Use glob patterns in path-specific rules that match files by type, regardless of directory location.
#
#   A glob pattern is a path with wildcards in it. In a pattern, * stays inside one folder and ** goes through any number of them. So src/api/*.py finds nothing in src/api/handlers/, and a list of today's folders such as src/{checkout,components,orders,shared,signin}/ misses src/gift-cards/, which somebody adds next month. A kind of file in many folders needs **/*.test.tsx, which finds every test wherever it sits.
#
#   Good practice: scope a rule with a pattern for a kind of file, such as **/*.test.tsx, so Claude Code applies it wherever such a file sits, in new folders too.
#   Bad practice: listing today's folders, or using * where ** is needed: src/api/*.py skips src/api/handlers/, and a folder added next month never gets the rule.
#
#   So this model reads a pattern the way the Claude Code docs do, and the check in Step 3 catches a pattern that is too narrow or too wide: regex_of(pattern) turns it into a regular expression, with PART and MEANS.
# PART splits a pattern at its wildcards: **/ first, then **, * and ?.
PART = re.compile(r"(\*\*/|\*\*|\*|\?)")
# MEANS says what each one stands for: **/ any folders or none, ** anything, * a name inside one folder, ? one character.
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
