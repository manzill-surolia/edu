"""
Test which tool Claude calls first, with a vague and a clear description.

Claude picks a tool by its description, so a vague one loses to Grep.
  - The two descriptions are in mcp_server/descriptions.py.
  - Same questions, tools and prompt: only the description changes.

Run:
  python -m mcp_server.tool_descriptions          scripted, no key
  python -m mcp_server.tool_descriptions --live   real Claude chooses
"""

from __future__ import annotations

from agent.coding_tools import DEFINITIONS, STR, CodingTools, schema
from agent.console import wrapped
from claude_env import LIVE, MODEL
from mcp_server.code_index import find_callers
from mcp_server.descriptions import CALLERS, FIND_CALLERS, VAGUE

SYSTEM = "You answer questions about the Depot codebase. Start with the one tool call that fits the question best."


#   Good practice: measure what the model's default tool misses before you add a new one, so you know which questions the new tool has to win.

#   Bad practice: adding a new tool without first seeing what Grep misses: you can't tell which questions it must win, or later whether it helped at all.

# by_text(): shows what a plain text search finds: the files that hold the function's name, without the one that defines it.
#   def by_text(...)  makes a function with this name; main() below calls it
#   ws: CodingTools   input: a throwaway copy of legacy/depot/
#   function: str     input: the function's name, "shipping_fee"
#   -> list[str]      returns file names: ["shop/compat.py", "tests.py"]
def by_text(ws: CodingTools, function: str) -> list[str]:
    # Step 1:

    # ws.Grep(function) gives the files whose text holds the name, one per line: "shop/compat.py\nshop/pricing.py\ntests.py".
    found = ws.Grep(function)

    # callers will hold the files that use the name without defining it.
    callers = []

    # We go through the file names, one per line (splitlines()).
    for name in found.splitlines():
        # If the file's text, ws.text(name), has no "def shipping_fee(", it doesn't define the function, so we keep it.
        if f"def {function}(" not in ws.text(name):
            callers.append(name)

    # We return the files Grep found, without the one that defines the function.
    return callers


def tools_with(description: str) -> list[dict]:
    return [DEFINITIONS["Grep"], DEFINITIONS["Read"], schema(CALLERS, description, {"function": STR})]


#   Good practice: test a tool description by the first tool the model calls, changing only the description; the model never sees the tool's code, only its name, description and inputs.

#   Bad practice: judging a description by reading it yourself: words that look clear to you can still lose to Grep, and only a run (VAGUE against FIND_CALLERS) shows it.

# first_choice(): asks the model one question with the tools of tools_with(description), and gives the first tool it calls.
#   def first_choice(...)  makes a function with this name; main() below
#                          and tests/test_tool_descriptions.py call it
#   client                 the connection to the model, or a scripted one
#   description: str       input: the tool's description, VAGUE or
#                          FIND_CALLERS
#   question: str          input: "Who calls shipping_fee? We want to
#                          change it."
#   -> str                 returns the tool's name: "Grep"
def first_choice(client, description: str, question: str) -> str:
    # Step 5:

    # We send the question to the model with client.messages.create(), with the same SYSTEM prompt and tools each time; only the description changes.
    #   tools=tools_with(description)  Grep, Read and the team's tool
    #   messages=[{...}]               one message: the question
    response = client.messages.create(model=MODEL, max_tokens=16000, system=SYSTEM, tools=tools_with(description),
                                      messages=[{"role": "user", "content": question}])

    # If the model stopped for any other reason than "tool_use", it called no tool, and we return that with its stop_reason.
    if response.stop_reason != "tool_use":
        return f"no tool ({response.stop_reason})"

    # We go through the reply's blocks in their order (response.content).
    for block in response.content:
        # Only the first tool_use block counts, the tool the model reached for first: we return its name at once.
        if block.type == "tool_use":
            return block.name

    # A reply that stopped for "tool_use" always holds a tool_use block; if one ever didn't, we raise StopIteration: no tool was found.
    raise StopIteration


# main(): runs the whole comparison and prints each step.
#   def main()  makes a function with this name; python -m
#               mcp_server.tool_descriptions runs it
#   -> None     returns nothing: it prints
def main() -> None:
    # get_client() gives the real client with --live, or one that plays back scripted replies.
    from claude_env import get_client

    # From demo/description_replies.py: the function to search for, the questions with the tool that fits each, and the scripted replies.
    from demo.description_replies import FUNCTION, QUESTIONS, SCRIPT

    # explained() gives a print function that puts each step's note above that step's first [n] line.
    from explain import explained

    # say prints like print(), with the note for steps 1 to 6 from this dict.
    say = explained({
        1: "Grep matches text. A file that calls the function under another name doesn't contain the word, so it is missing.",
        2: "The team's tool reads the code's structure, not its text: it follows aliases and one-line wrappers of the function.",
        3: "Claude chooses by the description. Grep searches code too, so this one gives no reason to try an unknown tool.",
        4: "This one says what the tool finds, what goes in and comes back, when to use it, and when Grep is right.",
        5: "Same questions, same tools, same system prompt: only the description changes. What counts is the first tool called.",
        6: "Count both kinds of question. A description that wins the first and loses the second only moves the mistake.",
    })

    # CodingTools() makes a throwaway copy of legacy/depot/ with the coding tools.
    ws = CodingTools()

    # grep is what a text search finds, from by_text(): ["shop/compat.py", "tests.py"].
    grep = by_text(ws, FUNCTION)

    # calls is what find_callers() finds in the copy's syntax tree: one dict per call.
    calls = find_callers(FUNCTION, ws.root)

    # We print the files Grep found, joined with commas.
    say(f"[1] Grep '{FUNCTION}', without the file that defines it:\n      {', '.join(grep)}")

    # We print the heading for find_callers' list.
    say(f"[2] find_callers('{FUNCTION}'):")

    # We print each call find_callers() found: its file, line and the name used there.
    for call in calls:
        print(f"      {call['file']}:{call['line']}  as {call['called_as']}")

    # calling_files holds each file with a call, once (the braces are a short for loop that makes a set).
    calling_files = {call["file"] for call in calls}

    # not_shown is the calling files Grep did not show: calling_files minus Grep's files (`-` on sets).
    not_shown = calling_files - set(grep)

    # We print how many files that is (len()).
    print(f"      files Grep did not show: {len(not_shown)}")

    # We count the vague description's words: split() cuts it into words, and len() counts them: 5.
    vague_words = len(VAGUE.split())

    # We print the vague description behind its number of words, wrapped to fit a narrow terminal.
    say(wrapped(VAGUE, f"[3] vague, {vague_words} words: "))

    # We count the clear description's words the same way: 112.
    clear_words = len(FIND_CALLERS.split())

    # We print the clear description the same way.
    say(wrapped(FIND_CALLERS, f"[4] clear, {clear_words} words: "))

    # We get the client for SCRIPT: the real one with --live, the scripted one otherwise.
    client = get_client(SCRIPT)

    # If the run is live (LIVE), we set who to the real model's name, which the output shows in front of each pick.
    if LIVE:
        who = "Claude"
    else:
        # If not, we set who to "scripted": the picks come from the scripted replies.
        who = "scripted"

    # right will count the right picks of each description.
    right = {}

    # We go through both descriptions, the vague one and then the clear one, each with its label.
    for label, description in (("vague", VAGUE), ("clear", FIND_CALLERS)):
        # We print which description is tested now.
        say(f"[5] with the {label} description:")

        # The count of right picks for this description starts at 0.
        right[label] = 0

        # We ask each question, which has the tool that fits it (wanted).
        for question, wanted in QUESTIONS:
            # first_choice() gives the first tool the model called with this description.
            picked = first_choice(client, description, question)

            # A right pick adds 1 (True counts as 1, False as 0).
            right[label] += picked == wanted

            # If the pick is right, we put nothing after it.
            if picked == wanted:
                mark = ""
            else:
                # If not, we mark it with "<- wrong tool".
                mark = "   <- wrong tool"

            # We print the question and the pick, with its mark.
            print(f"      {question}\n        {who}: {picked}{mark}")

    #   Good practice: test a new tool description on questions meant for the other tools too, so you see it wins its own questions without taking theirs.

    #   Bad practice: testing only "who calls X?" questions: a description that pulls every search away from Grep scores perfectly, while plain-text searches now go to the wrong tool.

    # Step 6:

    # total is the number of questions asked with each description.
    total = len(QUESTIONS)

    # We print the right picks of both descriptions out of total, so a description that wins one kind of question and loses the other shows it.
    say(f"[6] right tool ({who}): vague {right['vague']} of {total}, clear {right['clear']} of {total}")


if __name__ == "__main__":
    main()
