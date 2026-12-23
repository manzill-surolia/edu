"""
S4.4 · Tool descriptions: why Claude picks Grep over your better tool
Domain 2 · Tool Design & MCP Integration (18%)

WHAT THE EXAM TESTS
  - Claude chooses a tool by its description. A one-line description
    loses to a built-in tool that Claude knows well.
  - A useful description says what the tool does, what goes in, what
    comes back, and when to use it instead of the alternative.
  - It also says what the tool can't see and when NOT to use it, so it
    doesn't take over other questions.

KEY IDEAS
  - Fix the description first. It is a few lines, and every program that
    uses the server gets the better one.
  - Distractor: "remove Grep, so Claude has to use the new tool". Wrong:
    plain text searches, such as an error message, still need it.
  - Distractor: "write 'always use find_callers' in the system prompt".
    Wrong: then it is used where it doesn't fit.
  - Distractor: "add a router that picks the tool by keywords". Wrong as
    a first step: it is a lot of code around a description that is still
    vague.
  - Good to know, newer than the exam guide: Claude Code and the Agent
    SDK load MCP tools on demand by default. At first Claude sees only
    the tool's name and the server's `instructions`, and gets the
    description after searching for the tool. So say when to use the
    server in `instructions` too. (This page calls the API directly:
    each request holds the tool's full description, vague or clear,
    and there is no tool search.)

RUN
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


def by_text(ws: CodingTools, function: str) -> list[str]:
    # Step 1: What Grep can see. It matches text, so of the shop's modules it finds only the wrapper that
    # passes shipping_fee on. Invoices, labels and the nightly job call it under other names.
    return [name for name in ws.Grep(function).splitlines() if f"def {function}(" not in ws.text(name)]


def tools_with(description: str) -> list[dict]:
    return [DEFINITIONS["Grep"], DEFINITIONS["Read"], schema(CALLERS, description, {"function": STR})]


def first_choice(client, description: str, question: str) -> str:
    # Step 5: Ask with each description and look at the first tool Claude calls. Only the description
    # differs between the two runs: same question, same tools, same system prompt.
    response = client.messages.create(model=MODEL, max_tokens=16000, system=SYSTEM, tools=tools_with(description),
                                      messages=[{"role": "user", "content": question}])
    if response.stop_reason != "tool_use":
        return f"no tool ({response.stop_reason})"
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

    # Step 6: Count both kinds of question. A description that wins the first and loses the second has
    # only moved the mistake. Before you ship a change like this, use more questions and several runs.
    total = len(QUESTIONS)
    say(f"[6] right tool ({who}): vague {right['vague']} of {total}, clear {right['clear']} of {total}")


if __name__ == "__main__":
    main()
