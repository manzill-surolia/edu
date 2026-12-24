"""
The document desk: six tools that Claude can tell apart.

The same labelled questions run with the old texts and with the new.
  - Code notes which tool Claude picked first, and if the answer came back.
  - One sentence in the prompt can still pull Claude to the wrong tool.

Run:
  python -m descriptions.document_desk          scripted, no key
  python -m descriptions.document_desk --live   real Claude picks
"""

from __future__ import annotations

from dataclasses import dataclass

from agent.loop import Run, run_agent
from descriptions.check import check_tools, pulls
from descriptions.contracts import TOOLS
from descriptions.lookups import SCHEMAS, call_tool
from descriptions.old_tools import OLD_TOOLS, RENAMED, call_old_tool
from descriptions.prompts import PULLING, REPAIRED, SYSTEM


@dataclass
class Outcome:
    """One question, judged by what was called and what came back, not by the words of the answer."""
    run: Run
    first: str  # the tool Claude called first, by the name it had; "" when it called none
    right: bool  # that was the tool the question is labelled with
    answered: bool  # what the question asks for is in the results


def ask(client, item: dict, *, tools: list[dict], run_tool, system: str = SYSTEM) -> Outcome:
    """One labelled question in a conversation of its own."""
    # Step 5: Measure how overlapping tool descriptions cause misrouting: ask labelled questions, old texts and new.
    #
    #   A wrong pick is easy to miss, because the wrong tool often returns a tidy result: analyze_content gives a neat summary of policy LT-204, just without the baggage limit that was asked for. So every question in demo/desk_questions.py carries a label: the tool that is right for it, and the words its answer needs.
    #
    #   Good practice: Measure Claude's tool choice with test questions, each labelled with the right tool, and score the first tool called, not only how the answer reads.
    #   Bad practice: Judging only the final answer: a wrong tool often returns a neat result, such as a summary without the limit asked for, and the mistake goes unseen.
    #
    #   The same questions run with OLD_TOOLS and with TOOLS, and each one is scored on two things, the first tool called and whether the answer came back: ask(client, item, tools=tools, run_tool=run_tool, system=system) asks one.
    # run_agent(client, question, system=..., tools=..., call_tool=...) runs one conversation and keeps every call with its input and result.
    run = run_agent(client, item["ask"], system=system, tools=tools, call_tool=run_tool)
    # The tool Claude called first, by the name it had in that set; "" when it called none.
    first = run.calls[0].name if run.calls else ""
    # Everything that came back without an error, as one text to look for the needed words in.
    came_back = " ".join(part["text"] for c in run.calls if not c.result["isError"] for part in c.result["content"])
    # RENAMED turns an old name into the new one, so both sets meet the same label; answered needs every word in item["needs"].
    return Outcome(run, first, right=RENAMED.get(first, first) == item["tool"],
                   answered=all(words in came_back.replace(",", "") for words in item["needs"]))


def with_old_name() -> list[dict]:
    """The new tools, but one text still sends Claude to a tool by its old name."""
    return [tool | {"description": tool["description"].replace("use retrieve_internal_document", "use load_document")}
            if tool["name"] == "retrieve_external_url" else tool for tool in TOOLS]


def main() -> None:
    from claude_env import LIVE, get_client
    from demo.desk_questions import QUESTIONS, scripted_claude
    from explain import explained

    say = explained({
        1: "Claude never sees a tool's code. It chooses by name, description and input schema.",
        2: "A contract: what goes in, what comes back, when to use it, when another tool is right.",
        3: "Each name says what the tool takes, and each input has one form.",
        4: "A text can promise what the code doesn't do. So the check runs every example.",
        5: "Same questions, same code behind the tools. What Claude reads about the tools is new.",
        6: "Claude reads the prompt together with the descriptions. Only this sentence is new.",
        7: "The first word of a tool's name reads like an order. The check finds it in the prompt.",
    })
    client = get_client([scripted_claude] * 200)  # the scripted stand-in answers whatever the code sends
    who = "Claude" if LIVE else "scripted"

    def ask_all(tools: list[dict], run_tool, system: str = SYSTEM) -> list[Outcome]:
        return [ask(client, item, tools=tools, run_tool=run_tool, system=system) for item in QUESTIONS]

    def prompt_with(line: str) -> str:
        return f"{SYSTEM}\n{line}"

    def shown(outcome: Outcome) -> str:
        return f"{outcome.first or 'no tool'} ({'answered' if outcome.answered else 'no answer'})"

    def right(outcomes: list[Outcome]) -> str:
        return f"{sum(o.right for o in outcomes)} of {len(outcomes)}"

    print("BEFORE, the tools as they were")
    say("[1] two of the six descriptions, complete:")
    for tool in OLD_TOOLS[:2]:
        print(f'  {tool["name"]}: "{tool["description"]}"')
    old = ask_all(OLD_TOOLS, call_old_tool)
    print(f'question: "{QUESTIONS[0]["ask"]}"\n  called: {", ".join(c.name for c in old[0].run.calls) or "no tool"}')
    for call in old[0].run.calls:
        print(f"  came back: {call.result['content'][0]['text']}")
    print(f"  the limit is in there: {'yes' if old[0].answered else 'no'}")

    print("\nAFTER, the same code behind new names and texts")
    say(f"[2] {TOOLS[0]['name']}:")
    for line in TOOLS[0]["description"].splitlines():
        print(f"  {line}")
    say("[3] three look-ups, renamed after what they take:")
    for old_name, name in list(RENAMED.items())[1:]:
        print(f"  {old_name} -> {name}({', '.join(SCHEMAS[name]['properties'])})")
    refused = call_tool("retrieve_external_url", {"url": "DOC-32"})
    print(f"  retrieve_external_url with DOC-32: {'refused' if refused['isError'] else 'opened'}")
    found = {finding.split(":")[0] for finding in check_tools(OLD_TOOLS, call_old_tool)}
    say(f"[4] the check has findings on {len(found)} of the 6 old tools")
    print(f"  the new tools: {'; '.join(check_tools(TOOLS, call_tool)) or 'no findings'}\n  with one old name left in a text:")
    for finding in check_tools(with_old_name(), call_tool):
        print(f"    {finding}")

    new = ask_all(TOOLS, call_tool)
    say(f"[5] {len(QUESTIONS)} labelled questions, old tools -> new tools:")
    for item, was, now in zip(QUESTIONS, old, new):
        if not (was.right and now.right):
            print(f'  "{item["ask"]}"\n    {shown(was)} -> {shown(now)}')
    print(f"  the other {sum(a.right and b.right for a, b in zip(old, new))}: the right tool both times")
    print(f"  right tool first ({who}): {right(old)} -> {right(new)}")

    print("\nBEFORE, the new tools and one more sentence in the system prompt")
    say(f'[6] "{PULLING}"')
    pulled = ask_all(TOOLS, call_tool, prompt_with(PULLING))
    for item, outcome in zip(QUESTIONS, pulled):
        if not outcome.right:
            print(f'  {shown(outcome)}: "{item["ask"]}"')
    print(f"  right tool first ({who}): {right(pulled)}")

    print("\nAFTER, the same wish in other words")
    for word, name in pulls(PULLING, TOOLS):
        say(f'[7] the check: "{word}" in the prompt pulls towards {name}')
    print(f'  now: "{REPAIRED}"\n  the check: {pulls(REPAIRED, TOOLS) or "no findings"}')
    print(f"  right tool first ({who}): {right(ask_all(TOOLS, call_tool, prompt_with(REPAIRED)))}")
    if not LIVE:
        print("\nThe picks are scripted. Add --live to see what Claude picks.")


if __name__ == "__main__":
    main()
