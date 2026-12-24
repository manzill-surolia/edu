"""
C4.1 · Three search tools Claude can tell apart: describe them in full
Domain 2 · Tool Design & MCP Integration (18%)

WHAT THE EXAM TESTS
  - Claude picks a tool mainly by its description. One line such as
    "Finds references to a symbol" doesn't say when to use it.
  - A full description has the purpose, the input format, the output,
    example questions, the limits, and when another tool is right.
  - "Where is X used?" is a question about code. A text search answers
    it with noise: comments, texts in quotes, longer names.
  - The descriptions live in the MCP server. The client gets them with
    tools/list; .mcp.json only registers the server.

KEY IDEAS
  - The first fix is the one for the root cause that costs least: new
    words, same names, same inputs, same code.
  - Give every kind of question one owner. The boundary is written in
    all three descriptions, not only in the tool that was missed.
  - Distractor: "merge the three into one search tool". Wrong as a
    first step: the choice only moves inside that tool, and it is a
    redesign.
  - Distractor: "put a classifier in front that picks the tool".
    Wrong as a first step: new code to run and to maintain, while
    the three descriptions stay unclear.
  - Distractor: "show the right pick in a few examples in the system
    prompt". Wrong as a first step: every request gets longer, and
    the unclear descriptions are still in it. A good second step.

RUN
  python -m agent.explore          scripted replies, no key needed
  python -m agent.explore --live   real Claude picks (key in .env)
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

from agent.loop import Run, run_agent
from evals.noise import sort_matches
from mcp_server.code_index import ROOT, text_files
from mcp_server.search_tools import call_tool, matches_in
from mcp_server.tool_descriptions import AFTER, BEFORE

QUESTIONS = json.loads((Path(__file__).resolve().parents[1] / "evals" / "questions.json").read_text(encoding="utf-8"))
SETUPS = {"before": BEFORE, "after": AFTER}


@dataclass
class Outcome:
    """One question with one set of descriptions, judged by what was called and what came back."""
    run: Run
    right_tool: bool  # the first tool Claude called is the one on the label
    found: dict[str, dict]  # "teamcal/sign_in.py:8" -> the match, for all calls together
    missed: list[str]  # places on the hand-made list that no call sent back


def explore(client, item: dict, tools: list[dict]) -> Outcome:
    # Step 4: Send the question with one set of descriptions. The question, the system prompt, the inputs and
    # the code behind the tools stay the same, so a different pick can only come from the new words.
    run = run_agent(client, item["question"], tools=tools, call_tool=call_tool)
    found = {f"{match['file']}:{match['line']}": match for result in run.results for match in matches_in(result)}
    return Outcome(run, right_tool=run.finished and bool(run.calls) and run.calls[0][0] == item["tool"],
                   found=found, missed=[place for place in item["places"] if place not in found])


def score(outcomes: list[Outcome]) -> str:
    # Step 6: Count over every kind of question: a use, a definition, a text. A description that takes all
    # the questions about uses, and the others too, has only moved the mistake to another tool.
    places, missed = sum(len(item["places"]) for item in QUESTIONS), sum(len(o.missed) for o in outcomes)
    matches = sum(len(o.found) for o in outcomes)
    return (f"right tool {sum(o.right_tool for o in outcomes)} of {len(outcomes)}, places {places - missed} of {places}, "
            f"noise {matches - places + missed}")


def called(run: Run) -> str:
    return ", ".join(f"{name}({json.dumps(args)})" for name, args in run.calls) or "no tool"


def short(place: str) -> str:
    return place.removeprefix("teamcal/")


def picked(done: Outcome) -> str:
    """The first tool Claude called, and how many matches came back."""
    tool, count = done.run.calls[0][0] if done.run.calls else "no tool", len(done.found)
    verdict = "" if done.right_tool else "  WRONG TOOL" if done.run.finished else "  NOT FINISHED"  # cut off or refused
    return f"{tool}, {count} match{'' if count == 1 else 'es'}{verdict}"


def main() -> None:
    from claude_env import LIVE, get_client
    from demo.scripted_claude import scripted_claude
    from explain import explained

    say = explained({
        1: "None of these lines says which questions the tool is for, or when another tool is the right one.",
        2: "Look at what each match is. A text search can't tell a use from a comment or from a longer name.",
        3: "Same names, same inputs, new words: purpose, input, output, examples, limits, and the other tools.",
        4: "The same question again. Only the descriptions have changed.",
        5: "find_references asks what a name stands for, not how it is spelled. A use as People counts too.",
        6: "Try every kind of question. A description that takes them all has only moved the mistake.",
    })
    client = get_client([scripted_claude] * 100)  # the stand-in replies to whatever the code sends
    first, files = QUESTIONS[0], text_files(ROOT)
    outcomes = {label: [explore(client, first, tools)] for label, tools in SETUPS.items()}
    before, after, uses = outcomes["before"][0], outcomes["after"][0], len(first["places"])

    print(f'question: "{first["question"]}"\n\nBEFORE: one line per tool')
    for tool in BEFORE:
        say(f'[1] {tool["name"]}: "{tool["description"]}"')
    print(f"called: {called(before.run)}\nanswer: {before.run.answer}")
    say(f"[2] {len(before.found)} matches came back:")
    for kind, count in sort_matches(list(before.found.values()), first["name"], files).items():
        print(f"    {count:>2} {kind}")
    say(f"[2] real uses found: {uses - len(before.missed)} of {uses}")
    print(f"    missed: {', '.join(map(short, before.missed)) or 'none'}")

    print("\nAFTER: the same three tools, described in full")
    for old, new in zip(BEFORE, AFTER):
        say(f"[3] {new['name']}, {len(old['description'].split())} words -> {len(new['description'].split())}: "
            f'"{new["description"].splitlines()[0]}"')
    say(f"[4] called: {called(after.run)}")
    print(f"answer: {after.run.answer}")
    say(f"[5] {len(after.found)} matches, real uses found: {uses - len(after.missed)} of {uses}")
    for place, match in after.found.items():
        line = match["text"] if len(match["text"]) < 30 else match["text"][:27] + "..."
        print(f"  {match.get('how', 'text'):<11}{short(place):<14}{line}")

    print("\nBEFORE and AFTER, one question of every kind")
    for item in QUESTIONS[1:]:
        say(f'[6] "{item["question"]}"')
        for label, tools in SETUPS.items():
            outcomes[label].append(explore(client, item, tools))
            print(f"    {label:<7}{picked(outcomes[label][-1])}")
    say(f"[6] all {len(QUESTIONS)} questions, {'real' if LIVE else 'scripted'} Claude:")
    for label, done in outcomes.items():
        print(f"    {label:<7}{score(done)}")
    if not LIVE:
        print("The picks are scripted, the matches are real. Add --live to see what Claude picks.")


if __name__ == "__main__":
    main()
