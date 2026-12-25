"""
Two order look-ups Claude can tell apart: fix the descriptions first.

The run shows the problem, then fixes it one change at a time.
  - Audit the vague descriptions, rewrite them, add a prompt.
  - Then send every request through three set-ups and count.

Run:
  python -m evals.compare          scripted replies, no key needed
  python -m evals.compare --live   real Claude picks (key in .env)
"""

from __future__ import annotations

import json
import textwrap
from dataclasses import dataclass
from pathlib import Path

from agent.loop import Run, run_agent
from agent.prompts import EXAMPLES, TREE, system_prompt
from evals.audit import audit, shared
from mcp_server.lookups import call_tool, orders_in
from mcp_server.order_tools import AFTER, BEFORE

CUSTOMER = "C-999"
REQUESTS = json.loads((Path(__file__).parent / "requests.json").read_text(encoding="utf-8"))
SETUPS = [  # name, the tool definitions, the system prompt: each one changes one thing
    ("vague", BEFORE, system_prompt(CUSTOMER, guided=False)),
    ("clear", AFTER, system_prompt(CUSTOMER, guided=False)),
    ("+ prompt", AFTER, system_prompt(CUSTOMER, guided=True)),
]


@dataclass
class Outcome:
    """One request in one set-up, judged by what was called and what came back."""
    run: Run
    right: bool
    orders: int  # how many orders the tools sent back to Claude
    size: int  # characters of tool results: Claude reads them again on every later turn


#   Good practice: Test tool choice on sample requests, each labelled with the right tool or none, and judge each run by the calls it made, not by its answer.

#   Bad practice: Comparing set-ups that also differ in model, loop or messages: when the score changes, you can't tell whether the new words did it.

# try_request(): runs one labelled request with one set-up's tools and system prompt, and judges the run by what it called and what came back.
#   def try_request(...)  makes a function with this name; main() calls it
#                         for every request in every set-up
#   client                input: the connection to the model
#   item: dict            input: one labelled request, {"request": "Was
#                         O-13035 delivered?", "tool": "lookup_order"}
#   tools: list[dict]     input: the set-up's tool definitions, BEFORE
#                         or AFTER
#   system: str           input: the set-up's system prompt
#   -> Outcome            returns an Outcome: the run, right or not, how
#                         many orders and characters came back
def try_request(client, item: dict, tools: list[dict], system: str) -> Outcome:
    # Step 5:

    # We send the request's text through run_agent() with this set-up's tools and system prompt; call_tool runs the look-ups.
    #   item["request"]      the customer's words, "Was O-13035 delivered?"
    #   system=system        the set-up's system prompt
    #   tools=tools          the set-up's tool definitions
    #   call_tool=call_tool  our function that runs one look-up
    run = run_agent(client, item["request"], system=system, tools=tools, call_tool=call_tool)

    # If the request has a label, the right move is that one tool: wanted is a set with it.
    if item["tool"]:
        wanted = {item["tool"]}
    else:
        # No label means the right move is to call nothing and ask the customer, so we want an empty set (set()).
        wanted = set()

    # The run is right when it ended normally and called the labelled tool and no other.
    #   run.finished    True when the model ended its turn normally
    #   and             both sides must be true; the right side is
    #                   only looked at when the run finished
    #   set(run.calls)  the tools it called, each once
    #   == wanted       the same tools as the label: True or False
    right = run.finished and set(run.calls) == wanted

    # We start an empty list for the number of orders in each tool result.
    order_counts = []

    # We go through the tool results of the run, in the order they came back.
    for result in run.results:
        # orders_in() counts the orders in one result, and we append that number.
        order_counts.append(orders_in(result))

    # sum() adds up the numbers: all the orders the tools sent back to the model.
    orders = sum(order_counts)

    # We start an empty list for the length of each piece of text the tools sent back.
    text_lengths = []

    # We go through the tool results of the run again.
    for result in run.results:
        # We go through the parts of one result's content.
        for part in result["content"]:
            # len() counts the characters of the part's text, and we append that number.
            text_lengths.append(len(part["text"]))

    # sum() adds up the lengths: all the characters the model reads again on every later turn.
    size = sum(text_lengths)

    # We return an Outcome with the run and the three things we worked out.
    return Outcome(run, right=right, orders=orders, size=size)


#   Good practice: Score each set-up over all test requests, counting wrong picks and the size of what the tools sent back, because every result stays in context for later turns.

#   Bad practice: Judging by one request, or by the answer's text: a set-up that always picks one tool can look fine, and a wrong pick raises no error, so only counting shows it.

# score(): sums up one set-up's outcomes in one line of text: how many were right, how many orders came back and how many characters.
#   def score(...)           makes a function with this name; main() calls
#                            it once for each set-up
#   outcomes: list[Outcome]  input: the set-up's outcomes, one per request
#   -> str                   returns the line, "4 of 5 right, 64 orders,
#                            6,477 characters"
def score(outcomes: list[Outcome]) -> str:
    # Step 6:

    # We count the right outcomes, add up the orders and the characters, and return it all as f-strings.
    #   sum(o.right for o in ...)   the right ones: True counts as 1
    #   len(outcomes)               how many requests there were
    #   sum(o.orders for o in ...)  all the orders that came back
    #   sum(o.size for o in ...)    all the characters that came back
    #   :,                          puts commas in big numbers: 6,477
    return (f"{sum(o.right for o in outcomes)} of {len(outcomes)} right, {sum(o.orders for o in outcomes)} orders, "
            f"{sum(o.size for o in outcomes):,} characters")


def count(orders: int) -> str:
    return f"{orders:>2} order{'' if orders == 1 else 's'}"


def verdict(done: Outcome) -> str:
    return "" if done.right else "  WRONG" if done.run.finished else "  NOT FINISHED"  # cut off or refused, only with --live


def main() -> None:
    from claude_env import LIVE, get_client
    from demo.scripted_claude import scripted_claude
    from explain import explained

    say = explained({
        1: "The audit reads the descriptions only. It needs no Claude, so it can run on every change.",
        2: "Same names, same inputs, new words: input, result, when to use it, and when the other tool is right.",
        3: "A description speaks for its own tool. The prompt covers the message that fits neither: ask, don't guess.",
        4: "One example per rule, with the reason. They add to clear descriptions and don't replace them.",
        5: "Every request runs three times, once per set-up. Only the words Claude reads are different.",
        6: "Judge by the calls and by what came back, not by the answer. A wrong pick here is no error.",
    })
    client = get_client([scripted_claude] * 100)  # the scripted stand-in replies to whatever the code sends

    name, tools, system = SETUPS[0]
    first = try_request(client, REQUESTS[0], tools, system)
    print(f'customer: "{REQUESTS[0]["request"]}"')
    print(f"with the vague descriptions, called: {', '.join(first.run.calls) or 'no tool'}")
    print(f"sent back to Claude: {count(first.orders).strip()}, {first.size:,} characters")
    print(f"the tracking number is in there: {'yes' if any('TRK-' in str(r) for r in first.run.results) else 'no'}\n")

    for tool in BEFORE:
        say(f'[1] {tool["name"]}: "{tool["description"]}"')
    for finding in audit(BEFORE):
        print(f"  - {finding}")

    for old, new in zip(BEFORE, AFTER):
        say(f"[2] {new['name']}: {len(old['description'].split())} words -> {len(new['description'].split())} words")
        print(f'  "{". ".join(new["description"].split(". ")[:2])}. ..."')
    print(f"  audit: {'; '.join(audit(AFTER)) or 'no findings'}, they share {shared(*AFTER)[0]} of {shared(*AFTER)[1]} words")

    say("[3] added to the system prompt, a decision tree:")
    print(textwrap.indent("\n".join(TREE.splitlines()[1:-1]), "  "))
    say(f"[4] and {len(EXAMPLES)} examples:")
    for said, action, _ in EXAMPLES:
        print(f'  "{said}" -> {action}')

    outcomes: dict[str, list[Outcome]] = {name: [] for name, _, _ in SETUPS}
    for item in REQUESTS:
        say(f'[5] "{item["request"]}"')
        for name, tools, system in SETUPS:
            done = try_request(client, item, tools, system)
            outcomes[name].append(done)
            print(f"  {name:<9}{', '.join(done.run.calls) or 'no tool':<31}{count(done.orders)}{verdict(done)}")

    say(f"[6] {'real' if LIVE else 'scripted'} Claude, {len(REQUESTS)} requests:")
    for name, results in outcomes.items():
        print(f"  {name:<9}{score(results)}")
    if not LIVE:
        print("The picks are scripted. Add --live to see what Claude picks.")


if __name__ == "__main__":
    main()
