"""
S4.4 · Tool descriptions: why Claude picks Grep over your better tool
Scenario 4 · Developer Productivity with Claude

WHAT THE EXAM TESTS
  - Claude chooses a tool by its description. A one-line description loses to a built-in it knows well.
  - A useful description says what the tool does, what goes in, what comes back, and when to use it instead
    of the alternative. It also says when NOT to use it.

EXAM TRAP
  Taking Grep away, or writing "always use find_callers" in the system prompt. The first breaks plain text
  searches, the second gets the tool used where it doesn't fit. Fix the description first.

GOOD TO KNOW
  This page sends both full descriptions with every request. Claude Code and the Agent SDK load MCP tools on
  demand by default: at first Claude sees only the tool's name and the server's `instructions`, and gets the
  description after searching for the tool. So say when to use the server in `instructions` too (code_index.py).

RUN
  python 04_tool_descriptions.py          scripted replies, no key needed
  python 04_tool_descriptions.py --live   real Claude chooses, with both descriptions
"""

from __future__ import annotations

from claude_env import LIVE, MODEL, get_client, reply, tool_use
from code_index import FIND_CALLERS, find_callers
from codetools import BUILT_IN, STR, Workspace, say, schema

SYSTEM = "You answer questions about the Depot codebase. Start with the one tool call that fits the question best."
CALLERS = "mcp__code-index__find_callers"  # the name the tool has in Claude Code and the Agent SDK


def compare_results(ws: Workspace) -> None:
    # Step 1: What Grep can see. It matches text, so of the shop's modules it finds only the wrapper that
    # passes shipping_fee on. Invoices, labels and the nightly job call it under other names.
    by_grep = [name for name in ws.Grep("shipping_fee").splitlines() if name != "shop/pricing.py"]
    print(f"[1] Grep 'shipping_fee': {', '.join(by_grep)}")

    # Step 2: What the custom tool can see. It reads the code's structure and follows each new name, so the
    # same question gets the complete answer. Claude has no way to know that unless the description says so.
    calls = find_callers("shipping_fee", ws.root)
    print("[2] find_callers('shipping_fee'):")
    for call in calls:
        print(f"      {call['file']}:{call['line']}  as {call['called_as']}")
    extra = {call["file"] for call in calls} - set(by_grep)
    print(f"      files Grep did not show: {len(extra)}")


# Step 3: The description the tool started with. "Searches code" is what Grep does too, so there is no
# reason to prefer an unknown tool. It says nothing about aliases, the input or the result.
VAGUE = "Searches code for a function."

# Step 4: The description it has now, from code_index.py: what it finds, the input with an example, the
# result with an example, when to use it instead of Grep, and when Grep is the right one.
CLEAR = FIND_CALLERS

QUESTIONS = [
    ("Who calls shipping_fee? We want to change it.", CALLERS),
    ("Which file has the comment 'never put back'?", "Grep"),  # a better description must not take over everything
]


def tools_with(description: str) -> list[dict]:
    return [BUILT_IN["Grep"], BUILT_IN["Read"], schema(CALLERS, description, {"function": STR})]


def first_choice(client, description: str, question: str) -> str:
    # Step 5: Ask with each description and look at the first tool Claude calls. Only the description
    # differs between the two runs: same question, same tools, same system prompt.
    response = client.messages.create(model=MODEL, max_tokens=16000, system=SYSTEM, tools=tools_with(description),
                                      messages=[{"role": "user", "content": question}])
    if response.stop_reason != "tool_use":
        return f"no tool ({response.stop_reason})"
    return next(block.name for block in response.content if block.type == "tool_use")


# Scripted choices: they show how the comparison works, not how Claude behaves. Run --live for that.
SCRIPT = [
    reply("tool_use", tool_use("t1", "Grep", {"pattern": "shipping_fee"})),
    reply("tool_use", tool_use("t2", "Grep", {"pattern": "never put back"})),
    reply("tool_use", tool_use("t3", CALLERS, {"function": "shipping_fee"})),
    reply("tool_use", tool_use("t4", "Grep", {"pattern": "never put back"})),
]


def main() -> None:
    compare_results(Workspace())
    say(VAGUE, f"[3] vague, {len(VAGUE.split())} words: ")
    say(CLEAR, f"[4] clear, {len(CLEAR.split())} words: ")

    client = get_client(SCRIPT)
    who = "Claude" if LIVE else "scripted"
    score = {}
    for label, description in (("vague", VAGUE), ("clear", CLEAR)):
        print(f"[5] with the {label} description:")
        right = 0
        for question, wanted in QUESTIONS:
            picked = first_choice(client, description, question)
            right += picked == wanted
            print(f"      {question}\n        {who}: {picked}{'' if picked == wanted else '   <- wrong tool'}")
        score[label] = right

    # Step 6: Count both kinds of question. A description that wins the first and loses the second has
    # only moved the mistake. Before you ship a change like this, use more questions and several runs.
    print(f"[6] right tool ({who}): vague {score['vague']} of {len(QUESTIONS)}, clear {score['clear']} of {len(QUESTIONS)}")


if __name__ == "__main__":
    main()
