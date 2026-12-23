"""
C1.2 · The audit: are the tool descriptions clear enough to choose by?

  python -m evals.audit     checks the new descriptions; exit code 1 if it finds something

It needs no Claude and no key, so it can run in CI on every change. It checks that the parts are there, in the words
this team agreed on ("Returns", "Use it when"). It can't tell whether they are true, whether two different words mean
the same, or whether Claude picks right: evals/compare.py is for that.
"""

from __future__ import annotations

import re
import sys
from itertools import combinations

ALIKE = 0.4  # two descriptions are too alike when they share this much of all the different words they use
# Words that say nothing about a tool: small ones, and the labels every description here has.
SMALL = set("all and are but for has not one that the they this when with example input returns use".split())


def names(text: str, tool_name: str) -> bool:
    return re.search(rf"\b{tool_name}\b", text) is not None


# What a description must say -> how to see that it does, given the tool and the names of the other tools.
PARTS = {
    "input": lambda tool, others: all(names(tool["description"], field) for field in tool["input_schema"]["required"]),
    "result": lambda tool, others: "Returns " in tool["description"],
    "when to use it": lambda tool, others: "Use it when " in tool["description"],
    "an example": lambda tool, others: re.search(r'for example "[^"]+"', tool["description"]),
    "when another tool is right": lambda tool, others: any(names(tool["description"], other) for other in others),
}


def words(tool: dict, other: dict) -> set[str]:
    """The words a description uses for its own tool. A sentence about the other tool doesn't count."""
    own = [s for s in re.split(r"(?<=[.?!])\s+", tool["description"]) if not names(s, other["name"])]
    return set(re.findall(r"[a-z]{3,}", " ".join(own).lower())) - SMALL


def shared(a: dict, b: dict) -> tuple[int, int]:
    """How many words the two have in common, and how many different words they use together."""
    first, second = words(a, b), words(b, a)
    return len(first & second), len(first | second)


def audit(tools: list[dict]) -> list[str]:
    """Every finding, in words. An empty list means the descriptions passed."""
    # Step 1: Audit the descriptions before changing anything. Two questions: does each one say its input,
    # its result, when to use it and when another tool is right? And do any two say the same thing?
    findings = []
    for tool in tools:
        others = [t["name"] for t in tools if t is not tool]
        if missing := [part for part, is_there in PARTS.items() if not is_there(tool, others)]:
            findings.append(f"{tool['name']} lacks: {', '.join(missing)}")
    for a, b in combinations(tools, 2):
        same, total = shared(a, b)
        if same >= ALIKE * total:
            findings.append(f"{a['name']} and {b['name']} are too alike: they share {same} of {total} words")
    return findings


def main() -> None:
    from mcp_server.order_tools import AFTER

    findings = audit(AFTER)
    print("The new descriptions in mcp_server/order_tools.py:", *(findings or ["no findings"]), sep="\n  ")
    sys.exit(1 if findings else 0)


if __name__ == "__main__":
    main()
