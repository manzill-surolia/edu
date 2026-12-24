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


def affected(shop: dict[str, str]) -> dict[str, str]:
    # Step 1: Check the request in the code: the migration affects 47 files, 12 API routes, middleware stack, error handling.
    #
    #   The title "Migrate our codebase from Express.js to Fastify" says nothing about size; only the code shows that 47 of the shop's 54 files are tied to Express: 8 route files, 6 shared handlers, 4 set-up files and 29 tests.
    #
    #   Good practice: before you choose how to work with Claude on a request, measure how many files it touches; a short title can hide a change to most of the code.
    #   Bad practice: judging the size from the title: 'migrate to Fastify' sounds like one job, and Claude starts editing a 47-file change directly.
    #
    #   So the size is measured, not guessed, by reading every file for what ties it to Express: affected(shop) returns each such file with its kind.
    found = {}
    # code_of(text) leaves out the comments; the first pattern of EXPRESS that matches gives the kind: tests, set-up, route files or shared handlers.
    for name, text in shop.items():
        kind = next((kind for kind, pattern in EXPRESS if re.search(pattern, code_of(text))), None)
        # A file that matches no pattern has nothing of Express in it, so the migration leaves it alone.
        if kind:
            found[name] = kind
    return found


def files_with(shop: dict[str, str], words: str) -> list[str]:
    return [name for name, text in shop.items() if re.search(words, text)]


def needs(shop: dict[str, str], file: str) -> list[str]:
    """The shared parts a route or a handler uses. One of them no require() line shows: next(err) names no file."""
    code = code_of(shop.get(file, ""))
    named = [f"src/middleware/{name}.js" for name in re.findall(r'require\("(?:\.\./middleware|\.)/([\w-]+)"\)', code)]
    hidden = [ERROR_HANDLER] if re.search(r"\bnext\((?!\))", code) and file != ERROR_HANDLER else []
    return [part for part in [*named, *hidden] if part in shop]
