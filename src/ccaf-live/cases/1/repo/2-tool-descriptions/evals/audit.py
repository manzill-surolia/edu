"""
The audit: are the tool descriptions clear enough to choose by?

It needs no Claude and no key, so it can run in CI on every change.
  - It checks the parts are there, in the team's words ("Returns").
  - It can't tell if they are true, or if two words mean the same.
  - Whether Claude picks right is for evals/compare.py.

Run:
  python -m evals.audit     checks the new descriptions; exit 1 on a finding
"""

from __future__ import annotations

import re
import sys
from itertools import combinations

ALIKE = 0.4  # two descriptions are too alike when they share this much of all the different words they use
# Words that say nothing about a tool:
# small ones, and the labels every description here has.
SMALL = set("all and are but for has not one that the they this when with example input returns use".split())


def names(text: str, tool_name: str) -> bool:
    return re.search(rf"\b{tool_name}\b", text) is not None


# What a description must say -> how to see that it does.
# Each check gets the tool and the names of the other tools.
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
    # Step 1: Audit current tool descriptions: does each say enough, and are any two too alike?
    #
    #   Claude picks a tool by reading its description. Production had lookup_order "Retrieves order details" and lookup_customer_order_history "Retrieves order information": two lines that say the same thing, so for "check my order O-13072" Claude had nothing to choose by and often fetched the whole history. Before rewriting, write down what each description lacks.
    #
    #   Good practice: Before rewriting tool descriptions, list what each lacks (input, result, when to use it, which tool instead) and which two read alike, because Claude picks by them.
    #   Bad practice: Rewriting descriptions by feel, with no written list of what is missing: the new words can still read alike, and Claude keeps picking the wrong tool.
    #
    #   So the audit checks every description for its input, its result, when to use it, an example and the other tool's name, and compares each pair's words: audit(tools).
    findings = []
    for tool in tools:
        # The names of the other tools: a good description says when one of them is right instead.
        others = [t["name"] for t in tools if t is not tool]
        # Each check in PARTS gets (tool, others) and says whether that part is in the description.
        if missing := [part for part, is_there in PARTS.items() if not is_there(tool, others)]:
            findings.append(f"{tool['name']} lacks: {', '.join(missing)}")
    # shared(a, b) counts the words two descriptions have in common; ALIKE (0.4) of all their words is too many.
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
