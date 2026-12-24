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


#   Good practice: measure what Claude's default tool misses before you add a new one, so you know which questions the new tool has to win.

#   Bad practice: adding a new tool without first seeing what Grep misses: you can't tell which questions it must win, or later whether it helped at all.

def by_text(ws: CodingTools, function: str) -> list[str]:
    # Step 1:

    return [name for name in ws.Grep(function).splitlines() if f"def {function}(" not in ws.text(name)]


def tools_with(description: str) -> list[dict]:
    return [DEFINITIONS["Grep"], DEFINITIONS["Read"], schema(CALLERS, description, {"function": STR})]


#   Good practice: test a tool description by the first tool Claude calls, changing only the description; Claude never sees the tool's code, only its name, description and inputs.

#   Bad practice: judging a description by reading it yourself: words that look clear to you can still lose to Grep, and only a run (VAGUE against FIND_CALLERS) shows it.

def first_choice(client, description: str, question: str) -> str:
    # Step 5:

    response = client.messages.create(model=MODEL, max_tokens=16000, system=SYSTEM, tools=tools_with(description),
                                      messages=[{"role": "user", "content": question}])
    if response.stop_reason != "tool_use":
        return f"no tool ({response.stop_reason})"
    # Only the first tool_use block counts: the name of the tool Claude reached for first.
    return next(block.name for block in response.content if block.type == "tool_use")


def main() -> None:
    from claude_env import get_client
    from demo.description_replies import FUNCTION, QUESTIONS, SCRIPT
    from explain import explained

    say = explained({
        1: "Grep matches text. A file that calls the function under another name doesn't contain the word, so it is missing.",
        2: "The team's tool reads the code's structure, not its text: it follows aliases and one-line wrappers of the function.",
        3: "Claude chooses by the description. Grep searches code too, so this one gives no reason to try an unknown tool.",
        4: "This one says what the tool finds, what goes in and comes back, when to use it, and when Grep is right.",
        5: "Same questions, same tools, same system prompt: only the description changes. What counts is the first tool called.",
        6: "Count both kinds of question. A description that wins the first and loses the second only moves the mistake.",
    })

    ws = CodingTools()
    grep, calls = by_text(ws, FUNCTION), find_callers(FUNCTION, ws.root)
    say(f"[1] Grep '{FUNCTION}', without the file that defines it:\n      {', '.join(grep)}")
    say(f"[2] find_callers('{FUNCTION}'):")
    for call in calls:
        print(f"      {call['file']}:{call['line']}  as {call['called_as']}")
    print(f"      files Grep did not show: {len({call['file'] for call in calls} - set(grep))}")
    say(wrapped(VAGUE, f"[3] vague, {len(VAGUE.split())} words: "))
    say(wrapped(FIND_CALLERS, f"[4] clear, {len(FIND_CALLERS.split())} words: "))

    client, who, right = get_client(SCRIPT), "Claude" if LIVE else "scripted", {}
    for label, description in (("vague", VAGUE), ("clear", FIND_CALLERS)):
        say(f"[5] with the {label} description:")
        right[label] = 0
        for question, wanted in QUESTIONS:
            picked = first_choice(client, description, question)
            right[label] += picked == wanted
            print(f"      {question}\n        {who}: {picked}{'' if picked == wanted else '   <- wrong tool'}")

    #   Good practice: test a new tool description on questions meant for the other tools too, so you see it wins its own questions without taking theirs.

    #   Bad practice: testing only "who calls X?" questions: a description that pulls every search away from Grep scores perfectly, while plain-text searches now go to the wrong tool.

    # Step 6:

    total = len(QUESTIONS)
    say(f"[6] right tool ({who}): vague {right['vague']} of {total}, clear {right['clear']} of {total}")


if __name__ == "__main__":
    main()
