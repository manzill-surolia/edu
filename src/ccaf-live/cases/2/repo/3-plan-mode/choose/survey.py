"""
C2.3 · What the code says about the size of a request: files, routes, and the parts that many files share

  load_shop()                the shop's code as {path: text}: src/**/*.js and package.json
  affected(shop)             {path: why}: the files that a move away from Express touches
  files_with(shop, words)    the files that hold a piece of text, for every other request
  needs(shop, file)          the shared parts that a file can't work without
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
    # Step 1: Measure the request instead of trusting its title. Look in the code for everything that is tied to
    # Express: route files, handlers that many routes share, the set-up, and each test that starts the shop.
    found = {}
    for name, text in shop.items():
        kind = next((kind for kind, pattern in EXPRESS if re.search(pattern, code_of(text))), None)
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
