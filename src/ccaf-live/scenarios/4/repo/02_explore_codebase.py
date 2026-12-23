"""
S4.2 · Exploring a codebase: entry point first, then follow the names
Scenario 4 · Developer Productivity with Claude

WHAT THE EXAM TESTS
  - Build understanding step by step: Grep for the entry point, Read it, follow its imports. Don't read
    every file up front.
  - A function can have other names. Find what a wrapper module exports, then Grep for each of those names.

EXAM TRAP
  Taking one Grep as the complete list of callers. Searching for shipping_fee finds one file in shop/ that
  uses it: a wrapper. The three files that really depend on it never contain that word.

RUN
  python 02_explore_codebase.py          scripted replies, no key needed
  python 02_explore_codebase.py --live   real Claude, with the key in your .env file
"""

from __future__ import annotations

from claude_env import get_client, reply, text, tool_use
from code_index import find_callers
from codetools import BUILT_IN, Workspace, run_agent, say, show

SYSTEM = """You answer questions about a codebase you have not seen before.
- Start at the entry point: Grep for it, Read it, and see what it imports.
- Read a file only when a search or an import points to it. Never read every file.
- To find who uses a function, Grep its name. If a file only passes it on under other names (an alias, a
  wrapper function, a re-export), collect ALL those names and Grep for each of them too.
- Answer with file names, one per line, and how each one reaches the function."""

TASK = "We want to change shipping_fee in shop/pricing.py. Which files call it, directly or under another name?"

# One call per round, so round 1 prints [1]. The results are real; only Claude's choices are scripted.
SCRIPT = [
    # Step 1: Start where the program starts. The entry point tells you which parts are really used.
    reply("tool_use", text("I'll start at the entry point."),
          tool_use("t1", "Grep", {"pattern": "__main__"})),

    # Step 2: Read that one file. Its imports are the map: invoice, labels and nightly are the features.
    reply("tool_use", tool_use("t2", "Read", {"file_path": "run.py"})),

    # Step 3: Now the function itself. Note what is missing: none of the three features show up, though
    # all of them print prices. Something passes the function on.
    reply("tool_use", tool_use("t3", "Grep", {"pattern": "shipping_fee", "output_mode": "content"})),

    # Step 4: compat.py uses it without being a feature, so read it. It gives the function two more names:
    # calc (an alias) and get_rate (a wrapper).
    reply("tool_use", text("compat.py passes it on. Which names does it export?"),
          tool_use("t4", "Read", {"file_path": "shop/compat.py"})),

    # Step 5: Search for every exported name. Read the hits with care: tax.calc is a different function
    # that happens to share a name, and nightly renames calc once more, to price_it.
    reply("tool_use", tool_use("t5", "Grep", {"pattern": r"\b(get_rate|calc)\b", "output_mode": "content"})),

    reply("end_turn", text("shop/compat.py: calls it, and re-exports it as calc and get_rate\n"
                           "shop/invoice.py: as get_rate\n"
                           "shop/labels.py: as compat.calc\n"
                           "shop/nightly.py: as calc, renamed to price_it\n"
                           "tests.py: directly")),
]


def check(answer: str, ws: Workspace) -> None:
    # Step 6: Check the answer against the code itself. code_index.py reads the syntax tree and follows
    # every alias, so it knows the full list. Page 4 gives Claude that tool. A file too many is a mistake as well.
    callers = sorted({call["file"] for call in find_callers("shipping_fee", ws.root)})
    missed = [name for name in callers if name not in answer]
    others = [name for name in ws.files() if name in answer and name not in (*callers, "shop/pricing.py")]
    print(f"[6] {len(callers) - len(missed)} of {len(callers)} calling files named" + (f", missed: {missed}" if missed else ""))
    print(f"    other files named: {', '.join(others) or 'none'}")


if __name__ == "__main__":
    ws = Workspace()
    opened = set()

    def on_call(round_no: int, name: str, args: dict, output: str) -> None:
        if name == "Read":
            opened.add(args.get("file_path"))
        show(name, args, output, f"[{round_no}]", limit=9)

    allowed = ("Grep", "Glob", "Read")  # exploring needs no tool that can change something
    say(TASK, "task: ")
    print()
    answer = run_agent(get_client(SCRIPT), [{"role": "user", "content": TASK}], SYSTEM,
                       [BUILT_IN[name] for name in allowed], {name: getattr(ws, name) for name in allowed}, on_call)
    print(f"\nanswer:\n{answer}\n")
    check(answer, ws)
    print(f"    files opened with Read: {len(opened)} of {len(ws.files())}")
