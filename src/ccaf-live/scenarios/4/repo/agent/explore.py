"""
Answer a question about unknown code: entry point first, then the names.

Claude gets only Grep, Glob and Read, so it can look but not change.
  - The rules in SYSTEM say how to search; compare() checks the answer.

Run:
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
    # Step 1: Explore unfamiliar codebases by starting with Grep to find entry points, the files that start the program.
    #
    #   An engineer asks who calls shipping_fee, in code nobody on the team wrote. Opening files at random wastes time, but the file that starts the program, here run.py, shows which parts of Depot are really used.
    #
    #   Good practice: tell Claude in the system prompt to start unknown code at its entry point, the file that starts the program, and give it only read-only tools while it explores.
    #   Bad practice: asking only "who calls shipping_fee?" with no rules: Claude may open files at random, spending turns and context on code nobody uses.
    #
    #   So the first rule tells Claude where to begin, and explore(client, ws, question, on_call) sends the rules as the system prompt, with only Grep, Glob and Read.
    # This rule becomes one line of SYSTEM; in the scripted run, Grep for `__main__` finds run.py.
    "Start at the entry point: Grep for it.",

    # Step 2: Then use Read to follow imports and trace flows, rather than reading all files upfront.
    #
    #   run.py imports invoice, labels and nightly: those three are Depot's features, and the imports are the map of the program. Reading all ten files upfront would fill the context with code that doesn't matter.
    #
    #   Good practice: tell Claude to open a file only when an import or a search points to it, so its context holds only the code that matters.
    #   Bad practice: reading all ten Depot files up front: the context fills with code that has nothing to do with the question.
    #
    #   So the rule says to open a file only when a search or an import points to it, and explore(client, ws, question, on_call) sends it with the other rules.
    # These two strings are one rule of SYSTEM: read the entry point, then only what an import or a search points to.
    "Read it, and see what it imports. Read a file only when a search or an import points to it. "
    "Never read every file.",

    # Step 3: Select Grep for searching code content across a codebase: search the function's own name.
    #
    #   A Grep for shipping_fee shows who calls it by that name: compat.py and tests.py. But invoice, labels and nightly all work out prices and none of them shows up, so something must pass the function on.
    #
    #   Good practice: have Claude search for a function's own name first, and treat callers that should be there but aren't as a sign that something passes it on.
    #   Bad practice: taking a name search as the full list of callers: it finds only compat.py and tests.py, and misses every file that uses another name.
    #
    #   So the rule says to Grep the name first, and Grep(pattern, path, output_mode) with output_mode "content" shows each matching line.
    # This rule of SYSTEM asks for the search by name; the gaps it leaves are what Steps 4 and 5 fill.
    "To find who uses a function, Grep its name.",

    # Step 4: Trace function usage across wrapper modules, by first identifying all exported names they give it.
    #
    #   compat.py is not a feature, yet it uses shipping_fee: it gives it two more names, calc (an alias) and get_rate (a wrapper function). If you stop at the first name you find, you miss the files that use the others.
    #
    #   Good practice: tell Claude to collect every other name a file gives a function (aliases, wrapper functions, re-exports) before it searches again.
    #   Bad practice: stopping at the first name: labels.py and nightly.py call it as compat.calc and price_it, so a search for shipping_fee never shows them.
    #
    #   So the rule says to Read such a file and collect ALL its names before searching again, with Read(file_path).
    # These two strings are one rule of SYSTEM: an alias, a wrapper function and a re-export all count as other names.
    "If a file only passes it on under other names (an alias, a wrapper function, a re-export), Read that file and "
    "collect ALL those names.",

    # Step 5: Then Grep every name, searching for each name across the codebase, and read the hits with care.
    #
    #   A Grep for get_rate and calc finds invoice, labels and nightly. But tax.calc is another function that only shares the name, and nightly renames calc once more, to price_it, so each hit needs a look.
    #
    #   Good practice: have Claude search for every name it collected and read each hit, because a match on the name alone can be a different function.
    #   Bad practice: counting every match as a caller: tax.calc only shares the name calc, so the answer would name a file that never calls shipping_fee.
    #
    #   So the rule asks Claude to search for each name the wrapper gave, and one Grep(pattern, path, output_mode) can take them all in one regular expression.
    # This rule of SYSTEM closes the search; the rule after it says how to write the answer, one file per line.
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
    # Step 6: Check the answer against the syntax tree: finding all callers of a function means none missed, none extra.
    #
    #   An answer can sound sure and still be wrong. A file it missed is a mistake, and so is a file it names that never calls shipping_fee, so we check it against a list that code works out, not Claude.
    #
    #   Good practice: check Claude's answer against a list worked out by code when you can; a confident answer can still miss items or add wrong ones.
    #   Bad practice: accepting a sure-sounding list of callers: one missed file or one extra file is a mistake, and the tone of the answer won't show it.
    #
    #   So the program compares the answer with the files found in the syntax tree, Python's own breakdown of the code into calls and names, which sees a call under any name: compare(answer, ws, function).
    # find_callers(function, ws.root) in mcp_server/code_index.py reads the syntax tree and follows aliases and one-line wrappers: all the routes shipping_fee takes in Depot.
    callers = sorted({call["file"] for call in find_callers(function, ws.root)})
    # missed is every calling file the answer doesn't name.
    missed = [name for name in callers if name not in answer]
    # others is every file of the copy that the answer names but that doesn't call it (shop/pricing.py defines it, so it is left out).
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
        # The script makes one call per round, in the order of the flow.
        # Real Claude picks its own route.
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
