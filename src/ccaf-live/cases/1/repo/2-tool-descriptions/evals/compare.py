"""
C1.2 · Two look-ups Claude can tell apart: fix the descriptions first
Domain 2 · Tool Design & MCP Integration (18%)

WHAT THE EXAM TESTS
  - Claude chooses between tools mainly by their descriptions. When
    two of them mean the same, it can only guess.
  - A useful description says what goes in, what comes back, when to
    use the tool, and when another tool is the right one.
  - The cheapest fix comes first: rewrite the descriptions. A few
    examples in the prompt are a good second step.
  - Few-shot examples work best for the unclear cases, and each one
    says why that action was chosen.

KEY IDEAS
  - A wrong pick here is no error: the history tool answers with a
    long list. Count what was called and what came back to see it.
  - Distractor: "start with more examples in the prompt". Wrong as the
    first fix: every request gets longer, and the two descriptions
    still say the same thing.
  - Distractor: "give the history tool a better name and leave the
    rest". Wrong: a name is short. It can't say what comes back or
    when the other tool is right.
  - Distractor: "let code choose the tool by keywords". Wrong as the
    first fix: new code to maintain, while the cause is two sentences
    that nobody has rewritten yet.

RUN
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


def try_request(client, item: dict, tools: list[dict], system: str) -> Outcome:
    # Step 5: Send one labelled request through the agent loop. Tools, prompt and request are all that
    # changes. It is right when the run ended normally and called the labelled tool and no other.
    run = run_agent(client, item["request"], system=system, tools=tools, call_tool=call_tool)
    wanted = {item["tool"]} if item["tool"] else set()  # no label means: call nothing, ask the customer
    return Outcome(run, right=run.finished and set(run.calls) == wanted,
                   orders=sum(orders_in(r) for r in run.results),
                   size=sum(len(part["text"]) for r in run.results for part in r["content"]))


def score(outcomes: list[Outcome]) -> str:
    # Step 6: Count over all requests, both kinds of them. A description that wins every single-order
    # request and loses the list requests has only moved the mistake.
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
