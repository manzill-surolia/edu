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
    first: str  # the tool the model called first, by the name it had; "" when it called none
    right: bool  # that was the tool the question is labelled with
    answered: bool  # what the question asks for is in the results


#   Good practice: Measure the model's tool choice with test questions, each labelled with the right tool, and score the first tool called, not only how the answer reads.

#   Bad practice: Judging only the final answer: a wrong tool often returns a neat result, such as a summary without the limit asked for, and the mistake goes unseen.

# ask(): puts one labelled question to the model, in a conversation of its own, and judges the run.
#   def ask(...)          makes a function with this name
#   client                the connection to the model
#   item: dict            input: one question, with the tool that fits
#                         it and the words its answer needs
#   *                     the inputs after it are passed by name: tools=
#   tools: list[dict]     input: the set of tools the model picks from
#   run_tool              input: the function that runs a tool of the set
#   system: str = SYSTEM  input: the system prompt; SYSTEM if left out
#   -> Outcome            returns the run and how it was judged
def ask(client, item: dict, *, tools: list[dict], run_tool, system: str = SYSTEM) -> Outcome:
    # Step 5:

    # run_agent() is the loop: the model asks for tools until it is done.
    #   item["ask"]         the question, as the first message
    #   system=system       the system prompt for this run
    #   tools=tools         the tools that the model may ask for
    #   call_tool=run_tool  the function that runs a tool (no () behind
    #                       it: we pass it on, not call it)
    run = run_agent(client, item["ask"], system=system, tools=tools, call_tool=run_tool)

    # If the model made any calls (run.calls, in order), first is the tool of the first call: "analyze_content".
    if run.calls:
        first = run.calls[0].name

    # Else the model called no tool, and first is "".
    else:
        first = ""

    # We start an empty list, texts, for everything that came back without an error.
    texts = []

    # We go through the calls that the model made, in order.
    for call in run.calls:
        # If the call failed (its result's "isError" is True), we skip it with continue: its error text doesn't count as an answer.
        if call.result["isError"]:
            continue

        # We go through the blocks of the call's result, its "content".
        for part in call.result["content"]:
            # We append the text of each block to texts.
            texts.append(part["text"])

    # " ".join() puts the texts together into one text, a space between them, to look for the needed words in.
    came_back = " ".join(texts)

    # RENAMED.get() gives the new name of an old tool, so both sets meet the same label; any other name stays as it is (first is the default).
    first_by_new_name = RENAMED.get(first, first)

    # right is True when that is the tool the question is labelled with, item["tool"]; it is judged by the call, not the words.
    right = first_by_new_name == item["tool"]

    # We start with answered as True: with no word missing, the answer came back.
    answered = True

    # We go through the words that the answer needs, item["needs"]: "2000".
    for words in item["needs"]:
        # We take the commas out of what came back with replace(), so that 2,000 reads 2000.
        without_commas = came_back.replace(",", "")

        # If the text doesn't hold the words (not in), the answer didn't come back.
        if words not in without_commas:
            # We set answered to False.
            answered = False

            # We stop the loop with break: one missing word is enough, so we don't look for the others.
            break

    # We return the Outcome, with its four fields: the run, the first tool, was it right, and did the answer come back.
    return Outcome(run, first, right=right, answered=answered)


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
