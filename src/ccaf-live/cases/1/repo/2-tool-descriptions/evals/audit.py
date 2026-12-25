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


#   Good practice: Before rewriting tool descriptions, list what each lacks (input, result, when to use it, which tool instead) and which two read alike, because the model picks by them.

#   Bad practice: Rewriting descriptions by feel, with no written list of what is missing: the new words can still read alike, and the model keeps picking the wrong tool.

# audit(): lists every finding about the tool descriptions, in words; an empty list means the descriptions passed.
#   def audit(...)     makes a function with this name; main() here and
#                      main() in evals/compare.py call it
#   tools: list[dict]  input: the tool definitions, BEFORE or AFTER from
#                      mcp_server/order_tools.py
#   -> list[str]       returns the findings, "lookup_order lacks: input,
#                      result, ..."
def audit(tools: list[dict]) -> list[str]:
    # Step 1:

    # We start with an empty list of findings.
    findings = []

    # We check the description of each tool in turn.
    for tool in tools:
        # We start an empty list for the names of the other tools: a good description says when one of them is right instead.
        others = []

        # We go through all the tools once more, to find the other ones.
        for other_tool in tools:
            # If it is not the tool we are checking (`is not` compares the objects themselves), we append its name.
            if other_tool is not tool:
                others.append(other_tool["name"])

        # We start an empty list for the parts this description lacks.
        missing = []

        # We go through PARTS: each part's name and the check that sees whether the description has it.
        for part, is_there in PARTS.items():
            # The check gets (tool, others); if it says the part is not there, we append the part's name.
            if not is_there(tool, others):
                missing.append(part)

        # If any parts are missing, we write one finding that names them.
        if missing:
            # join() puts the missing parts in one text with commas: "input, result".
            missing_text = ", ".join(missing)

            # We append the finding, with the tool's name and the missing parts, as an f-string.
            findings.append(f"{tool['name']} lacks: {missing_text}")

    # We compare every pair of tools once: combinations(tools, 2) gives each pair (a, b).
    for a, b in combinations(tools, 2):
        # shared(a, b) counts the words the two descriptions have in common (same) and all the different words they use together (total).
        #   same, total = ...  fills two names from the two numbers it gives
        same, total = shared(a, b)

        # ALIKE (0.4) of all their words is too many: then we append a finding that says how many words they share.
        if same >= ALIKE * total:
            findings.append(f"{a['name']} and {b['name']} are too alike: they share {same} of {total} words")

    # We return the list of findings.
    return findings


def main() -> None:
    from mcp_server.order_tools import AFTER

    findings = audit(AFTER)
    print("The new descriptions in mcp_server/order_tools.py:", *(findings or ["no findings"]), sep="\n  ")
    sys.exit(1 if findings else 0)


if __name__ == "__main__":
    main()
