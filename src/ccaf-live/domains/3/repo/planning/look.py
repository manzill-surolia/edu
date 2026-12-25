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

# Names for the types below, from the inside out.
# The paths of some files, each one once: {"src/checkout/payment/card.ts"}
Paths = set[str]

# For one value: (the files that write it, the files that read it)
WritersReaders = tuple[Paths, Paths]

# Each shared value -> its two sets: {"cardOk": ({...}, {...})}
SharedValues = dict[str, WritersReaders]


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


def shared_values(files: dict[str, str]) -> SharedValues:
    """{value: (the files that write it, the files that read it)}. `-=` does both."""
    found: SharedValues = {}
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


#   Good practice: check a change by reading the files it touched and the files that still read each shared value, not by the model's summary of what it did.

#   Bad practice: starting a change that spans files with one file "for now": that file looks right, while files reading its old values break, and the type check can miss it.

# loose_ends(): lists what a change left behind in the other files.
#   def loose_ends(...)     makes a function with this name
#   before: dict[str, str]  input: each file's path -> its text, before
#   after: dict[str, str]   input: the same files after the change
#   -> list[str]            returns a list of texts, one line per loose end
def loose_ends(before: dict[str, str], after: dict[str, str]) -> list[str]:
    # Step 1:

    # We take the shared values as they were before the change, from shared_values(): each value -> the files that wrote it and the files that read it.
    old = shared_values(before)

    # We start found as an empty list: no loose end is found yet.
    found = []

    # We go through each shared value as it is after the change.
    #   shared_values(after)  the same look at the files after the change
    #   .items()              pairs: a value's name and its two sets
    #   name                  the value's name: "cardOk"
    #   (writers, readers)    takes the two sets apart: the files that write
    #                         the value now, and the files that read it now
    for name, (writers, readers) in shared_values(after).items():
        # If no file reads the value now, nothing can break on it, so we go on (continue) to the next value.
        if not readers:
            continue

        # We take the value's two sets from before the change with old.get(); a value that is new gets two empty sets.
        #   old.get(name, (...))  the value's (writers, readers) before
        #   (set(), set())        two empty sets, when it wasn't there
        old_sets = old.get(name, (set(), set()))

        # We take the first of the two sets ([0]): the files that wrote the value before.
        old_writers = old_sets[0]

        # gone is the set of files that wrote the value before and no longer write it (the - takes one set away from the other).
        gone = old_writers - writers

        # The mistake we look for: a value that is still read, and that a file no longer writes, is a loose end; we add a line about it to found.
        #   short(readers)     the readers as one text: "postcode.ts"
        #   found.append(...)  adds the line at the end of the list
        if gone:
            found.append(f"{name} is still read in {short(readers)}, and {short(gone)} no longer writes it")

    # We go through every file after the change.
    #   after.items()  pairs: a file's path and its text
    #   path, text     takes each pair apart into two names
    for path, text in after.items():
        # We go through each name that the file imports.
        #   code_of(text)          the file's text without its comments
        #   IMPORTED.findall(...)  every imported name: "./state"
        for name in IMPORTED.findall(code_of(text)):
            # imported_file() gives the path the name leads to, such as "src/checkout/payment/state.ts", or None for a package such as "moment".
            target = imported_file(after, path, name)

            # An import of a file that isn't there any more is a loose end too; a package (None) is never one.
            #   target and ...       false for None: a package is skipped
            #   target not in after  true when no file has that path
            #   short([path])        the file's name without its folders
            if target and target not in after:
                found.append(f"{short([path])} imports {name}, and there is no such file")

    # We return the loose ends; an empty list means the change left none.
    return found


def without_test(files: dict[str, str], paths: list[str]) -> list[str]:
    """The functions of these files that no test calls. A component counts when a test shows it: <PaymentForm ... />."""
    tests = "\n".join(code_of(text) for path, text in files.items() if is_test(path))
    return [name for path in paths for name in EXPORTED.findall(files[path]) if not re.search(rf"\b{name}\(|<{name}\b", tests)]


def names(plan: str, word: str) -> bool:
    """Does the plan name this file or function? gift-card.ts is not card.ts."""
    return re.search(rf"(?<![\w.-]){re.escape(posixpath.basename(word))}(?![\w-]|\.\w)", plan) is not None
