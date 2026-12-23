"""
D2.1 · The document desk: six tools that Claude can tell apart
Domain 2 · Tool Design & MCP Integration (18%)

WHAT THE EXAM TESTS
  - Claude picks a tool mainly by its description. When two tools are
    described alike, it can only guess between them.
  - A good description gives the input and its form, what comes back,
    example questions, and the limits: when another tool is right.
  - Names and tools that overlap are renamed or split, so that each
    tool has one job, one input and one kind of result.
  - The system prompt counts too. A word in it that is also part of a
    tool's name can pull Claude there, against a good description.

KEY IDEAS
  - Start with the descriptions: it is little work, and every agent
    that uses the tools gets the better text.
  - Distractor: "merge the look-ups into one tool that finds out by
    itself what it was given". Too much for a first fix: the choice is
    only moved into the tool, and its description is still thin.
  - Distractor: "let each tool refuse what isn't its own and name the
    right one". Good as a second line. On its own, every wrong pick
    still costs a call, and the reason for it stays.
  - Distractor: "put many example questions into the system prompt".
    A later step: they are sent with every request, and the
    descriptions still say the same thing.
  - Distractor: "the prompt got worse, so add a rule for every tool".
    Wrong: take out the word that pulls. More rules bring more words
    that can work against the descriptions.

RUN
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
    # Step 5: Ask the same labelled question in every set-up and look at two things: which tool Claude called
    # first, and whether what was asked for came back. A wrong pick often gives a tidy result without it.
    run = run_agent(client, item["ask"], system=system, tools=tools, call_tool=run_tool)
    first = run.calls[0].name if run.calls else ""
    came_back = " ".join(part["text"] for c in run.calls if not c.result["isError"] for part in c.result["content"])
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
