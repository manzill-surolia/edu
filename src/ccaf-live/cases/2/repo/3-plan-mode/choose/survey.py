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

# affected(): finds every file of the shop that Express touches, and what kind of file it is.
#   def affected(...)     makes a function with this name; check_plan(),
#                         size_of() and session/migrate.py run it
#   shop: dict[str, str]  input: each file's path -> its text,
#                         "src/api/orders.js" -> "const express = ..."
#   -> dict[str, str]     returns each touched file -> its kind,
#                         "src/api/orders.js" -> "route files"
def affected(shop: dict[str, str]) -> dict[str, str]:
    # Step 1:

    # We start with an empty dict, found.
    found = {}

    # We go through every file of the shop: its name and its text.
    for name, text in shop.items():
        # We start with no kind: a file that matches no pattern keeps None.
        kind = None

        # We go through the patterns of EXPRESS in their order: tests, set-up, route files, shared handlers.
        for kind_of_file, pattern in EXPRESS:
            # code_of(text) leaves out the comments, so a line that is commented out ties nothing to Express.
            code = code_of(text)

            # The first pattern that matches gives the kind; a file can match several, so we stop at the first with break.
            if re.search(pattern, code):
                # We keep that kind.
                kind = kind_of_file

                # break leaves the loop over the patterns.
                break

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
