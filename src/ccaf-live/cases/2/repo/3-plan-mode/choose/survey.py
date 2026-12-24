"""
How big a request really is, read from the code.

Counts the files, the routes, and the parts that many files share.

  load_shop()              the shop's code: src/**/*.js and package.json
  affected(shop)           {path: why} for every file Express touches
  files_with(shop, words)  the files that hold a piece of text
  needs(shop, file)        the shared parts a file can't work without
"""

from __future__ import annotations

import re
from pathlib import Path

from checks.contract import code_of

PROJECT = Path(__file__).resolve().parents[1]
ERROR_HANDLER = "src/middleware/error-handler.js"
# What ties a file to Express, and what the file is then. The first match counts.
EXPRESS = [
    ("tests", r'require\("(?:\./|\.\./)testing/shop"\)'),  # a test of the running shop
    ("set-up", r'"express":|require\("supertest"\)|app\.listen\(|= express\(\)'),
    ("route files", r"express\.Router\(\)"),
    ("shared handlers", r'\((?:err, )?req, res, next\) =>|require\("cors"\)'),  # middleware: runs for many routes
]


def load_shop() -> dict[str, str]:
    files = [*sorted((PROJECT / "src").rglob("*.js")), PROJECT / "package.json"]
    return {f.relative_to(PROJECT).as_posix(): f.read_text(encoding="utf-8") for f in files}


#   Good practice: before you choose how to work with the model on a request, measure how many files it touches; a short title can hide a change to most of the code.

#   Bad practice: judging the size from the title: 'migrate to Fastify' sounds like one job, and the model starts editing a 47-file change directly.

# We define affected(): it returns a dict {path: kind} for every file of the shop that Express touches.
def affected(shop: dict[str, str]) -> dict[str, str]:
    # Step 1:

    # We start with an empty dict, found.
    found = {}

    # We go through every file of the shop: its name and its text.
    for name, text in shop.items():
        # code_of(text) leaves out the comments; next() gives the kind of the first pattern of EXPRESS that matches (tests, set-up, route files or shared handlers), or None.
        kind = next((kind for kind, pattern in EXPRESS if re.search(pattern, code_of(text))), None)

        # A file that matches no pattern has nothing of Express in it, so the migration leaves it alone; any other file is kept with its kind.
        if kind:
            found[name] = kind

    # We return every file Express touches, with its kind.
    return found


def files_with(shop: dict[str, str], words: str) -> list[str]:
    return [name for name, text in shop.items() if re.search(words, text)]


def needs(shop: dict[str, str], file: str) -> list[str]:
    """The shared parts a route or a handler uses. One of them no require() line shows: next(err) names no file."""
    code = code_of(shop.get(file, ""))
    named = [f"src/middleware/{name}.js" for name in re.findall(r'require\("(?:\.\./middleware|\.)/([\w-]+)"\)', code)]
    hidden = [ERROR_HANDLER] if re.search(r"\bnext\((?!\))", code) and file != ERROR_HANDLER else []
    return [part for part in [*named, *hidden] if part in shop]
