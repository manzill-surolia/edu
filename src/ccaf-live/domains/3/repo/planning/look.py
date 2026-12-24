"""
What the code says about a ticket.

The files it touches, the values they share, the functions without a test.
  - A title doesn't tell how big a ticket is: these functions count.
  - They run before somebody decides how to start,
    and again after a change, to see what it broke.
  - They look at names and imports, and run nothing.
"""

from __future__ import annotations

import posixpath
import re

from claude_code.globs import matches_any

IMPORTED = re.compile(r'\bfrom "([^"]+)"')
SHARED_VALUE = re.compile(r"\bstate\.(\w+)(\s*(?:[-+]=|=(?!=)))?")  # the object that the payment checks share is called `state`
EXPORTED = re.compile(r"^export (?:async )?function (\w+)", re.M)


def is_test(path: str) -> bool:
    return ".test." in path


def code_of(text: str) -> str:
    """The text without its comments, so that a name in a comment doesn't count."""
    return re.sub(r"/\*.*?\*/|(?<![:\"'])//[^\n]*", "", text, flags=re.S)


def needs_package(files: dict[str, str], package: str) -> dict[str, str]:
    """Every file that needs a package, and how: it imports the package, a part of it, or a file that needs it."""
    how: dict[str, str] = {}
    while True:
        before = len(how)
        for path, text in files.items():
            for name in IMPORTED.findall(code_of(text)) if path not in how and not is_test(path) else ():
                if name == package:
                    how[path] = "directly"
                elif name.startswith((package + "-", package + "/")):
                    how[path] = f"with {name}"
                elif (wrapper := imported_file(files, path, name)) in how:
                    how[path] = f"through {posixpath.basename(wrapper)}"
        if len(how) == before:
            return how


def imported_file(files: dict[str, str], path: str, name: str) -> str | None:
    """../shared/dates in src/orders/OrderCard.tsx is src/shared/dates.ts. A package gives None."""
    if not name.startswith("."):
        return None
    place = posixpath.normpath(posixpath.join(posixpath.dirname(path), name))
    return next((place + end for end in ("", ".ts", ".tsx") if place + end in files), place)


def touched(ticket: dict, files: dict[str, str]) -> list[str]:
    """The files that a ticket is about, without their tests. Nothing found is an error: it is not a small ticket, it is one
    where nobody knows the place yet."""
    found = needs_package(files, ticket["imports"]) if "imports" in ticket else [
        path for path in files if matches_any([ticket["in"]], path) and not is_test(path)]
    if not found:
        raise ValueError(f"{ticket['id']}: no file fits {ticket.get('imports') or ticket.get('in')}. Find the place first")
    return sorted(found)


def shared_values(files: dict[str, str]) -> dict[str, tuple[set[str], set[str]]]:
    """{value: (the files that write it, the files that read it)}. `-=` does both."""
    found: dict[str, tuple[set[str], set[str]]] = {}
    for path, text in files.items():
        for name, writes in SHARED_VALUE.findall(code_of(text)):
            writers, readers = found.setdefault(name, (set(), set()))
            if writes:
                writers.add(path)
            if writes.strip() != "=":
                readers.add(path)
    return found


def used_together(files: dict[str, str]) -> list[str]:
    """The values that more than one of these files uses."""
    return [name for name, (writers, readers) in shared_values(files).items() if len(writers | readers) > 1]


def short(paths) -> str:
    return ", ".join(sorted(map(posixpath.basename, paths)))


def loose_ends(before: dict[str, str], after: dict[str, str]) -> list[str]:
    # Step 1: Find the costly rework of an edit-first start: compare who writes each shared value before and after.
    #
    #   Tomas starts QB-252 the old way, with one file: "Start with card.ts: checkCard gives its result back. The other files come later." card.ts is right on its own, but it no longer writes cardOk and cardType, which postcode.ts and problem.ts still read, so they now get an old value. The type check can't see it, because the value is still there.
    #
    #   Good practice: check a change by reading the files it touched and the files that still read each shared value, not by Claude's summary of what it did.
    #   Bad practice: starting a change that spans files with one file "for now": that file looks right, while files reading its old values break, and the type check can miss it.
    #
    #   So code looks at the files, not at what Claude says it did: loose_ends(before, after) compares the files that write each shared value before and after the change, and names every reader left behind.
    # shared_values(files) gives, for each value of `state`, the files that write it and the files that read it.
    old, found = shared_values(before), []
    # A value that is still read, and that a file wrote before but doesn't any more, is a loose end.
    for name, (writers, readers) in shared_values(after).items():
        if readers and (gone := old.get(name, (set(), set()))[0] - writers):
            found.append(f"{name} is still read in {short(readers)}, and {short(gone)} no longer writes it")
    # An import of a file that isn't there any more is a loose end too: imported_file(after, path, name) says where it leads.
    for path, text in after.items():
        for name in IMPORTED.findall(code_of(text)):
            if (target := imported_file(after, path, name)) and target not in after:
                found.append(f"{short([path])} imports {name}, and there is no such file")
    return found


def without_test(files: dict[str, str], paths: list[str]) -> list[str]:
    """The functions of these files that no test calls. A component counts when a test shows it: <PaymentForm ... />."""
    tests = "\n".join(code_of(text) for path, text in files.items() if is_test(path))
    return [name for path in paths for name in EXPORTED.findall(files[path]) if not re.search(rf"\b{name}\(|<{name}\b", tests)]


def names(plan: str, word: str) -> bool:
    """Does the plan name this file or function? gift-card.ts is not card.ts."""
    return re.search(rf"(?<![\w.-]){re.escape(posixpath.basename(word))}(?![\w-]|\.\w)", plan) is not None
