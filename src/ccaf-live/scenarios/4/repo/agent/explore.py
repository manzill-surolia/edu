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

    #   Good practice: tell the model in the system prompt to start unknown code at its entry point, the file that starts the program, and give it only read-only tools while it explores.

    #   Bad practice: asking only "who calls shipping_fee?" with no rules: the model may open files at random, spending turns and context on code nobody uses.

    # Step 1:

    # The first rule: begin at the entry point, the file that starts the program, and find it with Grep.
    "Start at the entry point: Grep for it.",

    #   Good practice: tell the model to open a file only when an import or a search points to it, so its context holds only the code that matters.

    #   Bad practice: reading all ten Depot files up front: the context fills with code that has nothing to do with the question.

    # Step 2:

    # The second rule: read that file and its imports, and open another file only when a search or an import points to it.
    "Read it, and see what it imports. Read a file only when a search or an import points to it. "
    "Never read every file.",

    #   Good practice: have the model search for a function's own name first, and treat callers that should be there but aren't as a sign that something passes it on.

    #   Bad practice: taking a name search as the full list of callers: it finds only compat.py and tests.py, and misses every file that uses another name.

    # Step 3:

    # The third rule: to find who uses a function, search (Grep) for its own name first.
    "To find who uses a function, Grep its name.",

    #   Good practice: tell the model to collect every other name a file gives a function (aliases, wrapper functions, re-exports) before it searches again.

    #   Bad practice: stopping at the first name: labels.py and nightly.py call it as compat.calc and price_it, so a search for shipping_fee never shows them.

    # Step 4:

    # The fourth rule: when a file passes the function on under other names, read it and collect all those names.
    "If a file only passes it on under other names (an alias, a wrapper function, a re-export), Read that file and "
    "collect ALL those names.",

    #   Good practice: have the model search for every name it collected and read each hit, because a match on the name alone can be a different function.

    #   Bad practice: counting every match as a caller: tax.calc only shares the name calc, so the answer would name a file that never calls shipping_fee.

    # Step 5:

    # The fifth rule: search (Grep) for each of those names too.
    "Grep for each of those names too.",

    # The last rule says how to answer: the calling files one per line, with how each reaches the function; any other question in a few sentences.
    "Asked who uses a function, answer with file names, one per line, and how each one reaches the function. "
    "Answer any other question in a few sentences, and name the files.",
]

# SYSTEM is the system prompt: one opening line, then each rule of RULES on its own line after "- " (the brackets are a short for loop).
SYSTEM = "You answer questions about a codebase you have not seen before.\n" + "\n".join(f"- {rule}" for rule in RULES)

# What compare() gives back: the calling files, the ones the answer missed, and the other files it named.
CallerCheck = tuple[list[str], list[str], list[str]]


def explore(client, ws: CodingTools, question: str, on_call=None) -> str:
    """Answer one question about the code, with tools that can only look."""
    definitions, functions = ws.toolbox("Grep", "Glob", "Read")
    return run_agent(client, [{"role": "user", "content": question}], SYSTEM, definitions, functions, on_call=on_call)


#   Good practice: check the model's answer against a list worked out by code when you can; a confident answer can still miss items or add wrong ones.

#   Bad practice: accepting a sure-sounding list of callers: one missed file or one extra file is a mistake, and the tone of the answer won't show it.

# compare(): checks an answer against the callers that code finds in the syntax tree.
#   def compare(...)  makes a function with this name; main() and
#                     tests/test_explore.py run it
#   answer: str       input: the model's answer, the calling files one
#                     per line: "shop/invoice.py: as get_rate"
#   ws: CodingTools   input: the copy the model explored
#   function: str     input: the function asked about, "shipping_fee"
#   -> CallerCheck    returns three lists: the callers, the missed ones,
#                     the other files the answer named
def compare(answer: str, ws: CodingTools, function: str) -> CallerCheck:
    # Step 6:

    # find_callers(function, ws.root) reads the copy's syntax tree; we keep each calling file once (the braces make a set) and sort them.
    #   find_callers(...)       one dict per call: {"file": ..., ...}
    #   {call["file"] for ...}  a set: each calling file once
    #   sorted(...)             a list of them, in name order
    callers = sorted({call["file"] for call in find_callers(function, ws.root)})

    # We start an empty list for the calling files the answer missed.
    missed = []

    # We go through the calling files one at a time.
    for name in callers:
        # If the file's name is nowhere in the answer, the answer missed it.
        if name not in answer:
            missed.append(name)

    # We start an empty list for the files the answer names that are not callers.
    others = []

    # We go through every file of the copy, as ws.files() lists them.
    for name in ws.files():
        # If the answer names the file and it is not a caller, it is an extra file; shop/pricing.py is left out, because it defines the function.
        #   name in answer          the name is somewhere in the answer
        #   (*callers, "shop/...")  the callers, and shop/pricing.py
        if name in answer and name not in (*callers, "shop/pricing.py"):
            others.append(name)

    # We return the three lists together.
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
