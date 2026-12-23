"""
S4.2 · Exploring a codebase: entry point first, then follow the names
Domain 2 · Tool Design & MCP Integration (18%)

WHAT THE EXAM TESTS
  - Build understanding step by step: Grep for the entry point, Read it,
    follow its imports. Don't read every file up front.
  - A function can have other names. Find every name a wrapper module
    exports, then Grep for each of those names.
  - Exploring needs Grep, Glob and Read. Leave out the tools that can
    change something.
  - In a large codebase, give a broad question to a subagent (in Claude
    Code: Explore). Its long search output stays in its own context, and
    only a short answer comes back.
  - In a long session Claude gets vague and talks of "typical patterns"
    instead of the classes it found. Keep key findings in a scratchpad
    file (S4.5), and use /compact when search results fill up the
    context.

KEY IDEAS
  - What a search does NOT show is a clue. Three features print prices,
    but none of them has the word shipping_fee: something passes the
    function on.
  - Distractor: "one Grep for shipping_fee lists every caller". Wrong:
    in shop/ it finds only a wrapper. The three files that depend on it
    never contain that word.
  - Distractor: "Grep for the first other name you find". Wrong: this
    wrapper exports two names. Stop at get_rate and you miss the labels
    and the nightly job.
  - Distractor: "Read all files first, to have the full picture". Wrong:
    it fills the context before you know which files matter.

RUN
  python -m agent.explore          scripted replies, no key needed
  python -m agent.explore --live   real Claude, with the key in .env
  python -m agent.explore --live "Where is the tax rate set?"
                                   your own question about the code
"""

from __future__ import annotations

import sys

from agent.coding_tools import CodingTools
from agent.console import show, wrapped
from agent.loop import run_agent
from claude_env import LIVE
from mcp_server.code_index import find_callers

RULES = [
    # Step 1: Start where the program starts. The entry point tells you which parts are really used.
    "Start at the entry point: Grep for it.",

    # Step 2: Read that one file. Its imports are the map: here invoice, labels and nightly are the features.
    "Read it, and see what it imports. Read a file only when a search or an import points to it. "
    "Never read every file.",

    # Step 3: Now the function itself. Note what is missing in the result: none of the three features show up,
    # though all of them print prices. Something passes the function on.
    "To find who uses a function, Grep its name.",

    # Step 4: compat.py uses it without being a feature, so read it. It gives the function two more names:
    # calc (an alias) and get_rate (a wrapper).
    "If a file only passes it on under other names (an alias, a wrapper function, a re-export), Read that file and "
    "collect ALL those names.",

    # Step 5: Search for every exported name. Read the hits with care: tax.calc is a different function that
    # happens to share a name, and nightly renames calc once more, to price_it.
    "Grep for each of those names too.",

    "Asked who uses a function, answer with file names, one per line, and how each one reaches the function. "
    "Answer any other question in a few sentences, and name the files.",
]
SYSTEM = "You answer questions about a codebase you have not seen before.\n" + "\n".join(f"- {rule}" for rule in RULES)


def explore(client, ws: CodingTools, question: str, on_call=None) -> str:
    """Answer one question about the code, with tools that can only look."""
    definitions, functions = ws.toolbox("Grep", "Glob", "Read")
    return run_agent(client, [{"role": "user", "content": question}], SYSTEM, definitions, functions, on_call=on_call)


def compare(answer: str, ws: CodingTools, function: str) -> tuple[list[str], list[str], list[str]]:
    # Step 6: Check the answer against the code itself. mcp_server/code_index.py reads the syntax tree and
    # follows aliases and one-line wrappers, which are all the routes shipping_fee takes in Depot, so here it
    # gives the full list (S4.4 says what it can't see). A file too many is a mistake as well.
    callers = sorted({call["file"] for call in find_callers(function, ws.root)})
    missed = [name for name in callers if name not in answer]
    others = [name for name in ws.files() if name in answer and name not in (*callers, "shop/pricing.py")]
    return callers, missed, others


def main() -> None:
    from claude_env import get_client
    from demo.explore_replies import FUNCTION, SCRIPT, TASK
    from explain import explained

    say = explained({
        1: "Start at the entry point, the file that starts the program. From there you see which parts are really used.",
        2: "Its imports are the map of the program. Open another file only when an import or a search points to it.",
        3: "Now search for the function itself. If the three commands in run.py are missing, something else passes it on.",
        4: "This file passes it on under other names. Collect every name: stop at the first, and you miss callers.",
        5: "Search for every one of those names. Read the hits with care: tax.calc only shares a name, it is another function.",
        6: "Check the answer against the list the syntax tree gives. An extra file is a mistake too.",
    })

    ws, opened = CodingTools(), set()

    def on_call(round_no: int, name: str, args: dict, output: str) -> None:
        if name == "Read" and not output.startswith("Error"):
            opened.add(ws.name_of(args["file_path"]))
        # The script makes one call per round, in the order of the flow. Real Claude picks its own route.
        show(name, args, output, f"round {round_no}:" if LIVE else f"[{round_no}]", limit=9, say=say)

    words = " ".join(a for a in sys.argv[1:] if not a.startswith("--"))
    task = words if LIVE and words else TASK
    print(wrapped(task, "task: ") + "\n")
    answer = explore(get_client(SCRIPT), ws, task, on_call)
    print(f"\nanswer:\n{answer}\n")
    if task != TASK:  # the check below knows only who calls FUNCTION
        return
    callers, missed, others = compare(answer, ws, FUNCTION)
    who = "Claude" if LIVE else "scripted answer"
    say(f"[6] {who}: {len(callers) - len(missed)} of {len(callers)} calling files named")
    print(f"    missed: {', '.join(missed) or 'none'}")
    print(f"    other files named: {', '.join(others) or 'none'}")
    print(f"    files opened with Read: {len(opened)} of {len(ws.files())}")


if __name__ == "__main__":
    main()
