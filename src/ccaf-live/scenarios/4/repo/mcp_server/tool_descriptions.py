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

# We define by_text(): it shows what a plain text search finds for the function, as a list of file names (-> list[str]).
def by_text(ws: CodingTools, function: str) -> list[str]:
    # Step 1:

    # ws.Grep(function) gives the files whose text holds the name; we keep those without "def function(", so the file that defines it is left out (the brackets are a short for loop).
    return [name for name in ws.Grep(function).splitlines() if f"def {function}(" not in ws.text(name)]


def tools_with(description: str) -> list[dict]:
    return [DEFINITIONS["Grep"], DEFINITIONS["Read"], schema(CALLERS, description, {"function": STR})]


#   Good practice: test a tool description by the first tool the model calls, changing only the description; the model never sees the tool's code, only its name, description and inputs.

#   Bad practice: judging a description by reading it yourself: words that look clear to you can still lose to Grep, and only a run (VAGUE against FIND_CALLERS) shows it.

# We define first_choice(): it asks one question with the tools of tools_with(description), and returns the name of the first tool the model calls (-> str).
def first_choice(client, description: str, question: str) -> str:
    # Step 5:

    # We send the question to the model with client.messages.create(), with the same SYSTEM prompt and tools each time; only the description changes.
    response = client.messages.create(model=MODEL, max_tokens=16000, system=SYSTEM, tools=tools_with(description),
                                      messages=[{"role": "user", "content": question}])

    # If the model stopped for any other reason than "tool_use", it called no tool, and we return that with its stop_reason.
    if response.stop_reason != "tool_use":
        return f"no tool ({response.stop_reason})"

    # Only the first tool_use block counts: next() gives the name of the first one in response.content, the tool the model reached for first.
    return next(block.name for block in response.content if block.type == "tool_use")


# We define main(): it runs the whole comparison and prints each step, and returns nothing (-> None).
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

    # grep is what a text search finds (by_text()), calls is what find_callers() finds in the copy's syntax tree.
    grep, calls = by_text(ws, FUNCTION), find_callers(FUNCTION, ws.root)

    # We print the files Grep found, joined with commas.
    say(f"[1] Grep '{FUNCTION}', without the file that defines it:\n      {', '.join(grep)}")

    # We print the heading for find_callers' list.
    say(f"[2] find_callers('{FUNCTION}'):")

    # We print each call find_callers() found: its file, line and the name used there.
    for call in calls:
        print(f"      {call['file']}:{call['line']}  as {call['called_as']}")

    # We count the calling files Grep did not show: the set of calling files minus the set of Grep's files (`-` on sets).
    print(f"      files Grep did not show: {len({call['file'] for call in calls} - set(grep))}")

    # We print the vague description and its number of words (split() cuts it into words), wrapped to fit a narrow terminal.
    say(wrapped(VAGUE, f"[3] vague, {len(VAGUE.split())} words: "))

    # We print the clear description and its number of words the same way.
    say(wrapped(FIND_CALLERS, f"[4] clear, {len(FIND_CALLERS.split())} words: "))

    # We get the client for SCRIPT; who names who chooses (the model's name live, "scripted" otherwise, by `if … else`); right will count the right picks per description.
    client, who, right = get_client(SCRIPT), "Claude" if LIVE else "scripted", {}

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

            # We print the question and the pick, with "<- wrong tool" after a wrong one (`if … else`).
            print(f"      {question}\n        {who}: {picked}{'' if picked == wanted else '   <- wrong tool'}")

    #   Good practice: test a new tool description on questions meant for the other tools too, so you see it wins its own questions without taking theirs.

    #   Bad practice: testing only "who calls X?" questions: a description that pulls every search away from Grep scores perfectly, while plain-text searches now go to the wrong tool.

    # Step 6:

    # total is the number of questions asked with each description.
    total = len(QUESTIONS)

    # We print the right picks of both descriptions out of total, so a description that wins one kind of question and loses the other shows it.
    say(f"[6] right tool ({who}): vague {right['vague']} of {total}, clear {right['clear']} of {total}")


if __name__ == "__main__":
    main()
