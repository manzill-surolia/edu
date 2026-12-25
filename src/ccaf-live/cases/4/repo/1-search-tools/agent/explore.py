"""
Three search tools Claude can tell apart: describe them in full.

The same questions go to Claude twice: with the old one-line
descriptions, then with the full ones. Only the words change.
  - Code counts the right picks, the places found, and the noise.

Run:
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


#   Good practice: Test a description change by changing nothing else, and judge it by which tool the model called, not by how sure its answer sounds.

#   Bad practice: Changing the prompt and the descriptions at once, or reading only the answer text, hides which change worked and lets a wrong tool call pass.

# explore(): asks one question with one set of tool descriptions, and judges the run by what was called and what came back.
#   def explore(...)   makes a function with this name; main() and the
#                      tests in tests/test_descriptions.py run it
#   client             the connection to the model, or scripted replies
#   item: dict         input: one question of evals/questions.json, with
#                      its right tool "find_references" and its places
#   tools: list[dict]  input: the tool definitions, BEFORE or AFTER
#   -> Outcome         returns an Outcome: the run, whether the first
#                      tool was right, the matches found, the places missed
def explore(client, item: dict, tools: list[dict]) -> Outcome:
    # Step 4:

    # We run the agent loop with run_agent(): the question from item, the descriptions in tools, and call_tool, which runs each call the model asks for.
    run = run_agent(client, item["question"], tools=tools, call_tool=call_tool)

    # We start the dict found empty; it will keep every match from all calls together, keyed by "file:line".
    found = {}

    # We go through the results of the run's calls (run.results), one by one.
    for result in run.results:
        # We go through the matches in this result: matches_in() reads them out of it.
        for match in matches_in(result):
            # We build the key of this match with an f-string: its file and line, "teamcal/sign_in.py:8".
            place = f"{match['file']}:{match['line']}"

            # We store the match under its key; a place sent back twice is kept once, with its last match.
            found[place] = match

    # right_tool is True when the model finished, made a call, and its first call (run.calls[0][0]) is the tool on the label in evals/questions.json; `and` stops at the first False.
    #   run.finished     True when the model ended its turn normally
    #   bool(run.calls)  True when it made at least one call
    #   run.calls[0][0]  the name of the first tool it called
    #   == item["tool"]  the same as the right tool: "find_references"
    right_tool = run.finished and bool(run.calls) and run.calls[0][0] == item["tool"]

    # We start the list missed empty; it will hold the right places that no call sent back.
    missed = []

    # We go through the right places of this question (item["places"]), in their order.
    for place in item["places"]:
        # If no call sent this place back (it is not a key of found), we add it to missed.
        if place not in found:
            missed.append(place)

    # We return an Outcome made of the run, right_tool, the matches found and the places missed.
    return Outcome(run, right_tool=right_tool, found=found, missed=missed)


#   Good practice: After rewriting tool descriptions, test every kind of question, not only the one you fixed, so a wider description doesn't move the mistake elsewhere.

#   Bad practice: Testing only the question that failed: a description that now grabs too much can quietly take other questions away from the right tool.

# score(): sums up the outcomes of one set of descriptions in one line of text: right tools, places found, and noise.
#   def score(...)           makes a function with this name; main() and
#                            tests/test_descriptions.py run it
#   outcomes: list[Outcome]  input: one Outcome per question, all with
#                            the same descriptions, BEFORE or AFTER
#   -> str                   returns a line: "right tool 5 of 5,
#                            places 16 of 16, noise 0"
def score(outcomes: list[Outcome]) -> str:
    # Step 6:

    # We start the list place_counts empty; it will hold how many right places each question has.
    place_counts = []

    # We go through every question of QUESTIONS, in their order.
    for item in QUESTIONS:
        # We add the number of its right places, len(item["places"]), to place_counts.
        place_counts.append(len(item["places"]))

    # We add up the right places of all questions with sum(): places is 16 here.
    places = sum(place_counts)

    # We start the list missed_counts empty; it will hold how many places each outcome missed.
    missed_counts = []

    # We go through the outcomes, one per question.
    for outcome in outcomes:
        # We add the number of places this outcome missed, len(outcome.missed), to missed_counts.
        missed_counts.append(len(outcome.missed))

    # We add up the missed places of all outcomes with sum().
    missed = sum(missed_counts)

    # We start the list found_counts empty; it will hold how many matches came back in each outcome.
    found_counts = []

    # We go through the outcomes again.
    for outcome in outcomes:
        # We add the number of matches that came back in this outcome, len(outcome.found), to found_counts.
        found_counts.append(len(outcome.found))

    # We add up every match that came back, in all outcomes together, so the noise is every match beyond the right places found.
    matches = sum(found_counts)

    # We start the list right_picks empty; it will hold True or False for each outcome: was its first tool the right one?
    right_picks = []

    # We go through the outcomes once more.
    for outcome in outcomes:
        # We add this outcome's right_tool, True or False, to right_picks.
        right_picks.append(outcome.right_tool)

    # We count the right first tools: sum() counts each True as 1 and each False as 0.
    right_tools = sum(right_picks)

    # We return one line: the right first tools, the places found (places - missed), and the noise (matches - places + missed).
    #   {right_tools} of {len(outcomes)}  "5 of 5": right picks of all
    #   {places - missed} of {places}     the right places that came back
    #   {matches - places + missed}       the extra matches: the noise
    return (f"right tool {right_tools} of {len(outcomes)}, places {places - missed} of {places}, "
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
