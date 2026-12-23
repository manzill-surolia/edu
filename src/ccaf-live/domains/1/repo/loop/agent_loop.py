"""
D1.1 · The claims loop: stop_reason ends it, not a word or a count
Domain 1 · Agentic Architecture & Orchestration (27%)

WHAT THE EXAM TESTS
  - stop_reason controls the loop: go on while it is "tool_use", stop
    when it is "end_turn".
  - The API keeps nothing between calls. Claude's reply and the tool
    results both go into messages before the next call.
  - Claude picks the next tool from what the last result showed. An
    order fixed in code can't react to what it finds.
  - A limit on the rounds is a safety net, set far above what a normal
    run needs. It is not the way to finish.

KEY IDEAS
  - Wording changes from run to run. stop_reason is a field with a fixed
    set of values, so code can rely on it.
  - Distractor: "ask Claude to close with a fixed word and look for it".
    Wrong: the word can be missing, or stand next to a tool call.
  - Distractor: "keep the messages short: send a summary of each tool
    result". Wrong: the next tool needs the exact amount and number.
  - Distractor: "let the payment tool ignore a second call". Wrong: the
    claim is still worked twice; it hides the loop's mistake.
  - Distractor: "five rounds are too few, so allow ten". Wrong: a number
    still decides, and a longer claim is cut off again.

RUN
  python -m loop.agent_loop          scripted replies, no key needed
  python -m loop.agent_loop --live   real Claude (key in .env)
"""

from __future__ import annotations

from dataclasses import dataclass, field

from backend import store
from claude_env import MODEL
from loop.prompts import SYSTEM
from tools import claim_tools

MAX_ROUNDS = 20  # safety net only; the longest run of this project needs 8


@dataclass
class Run:
    """What happened in one run. Check this and the backend, not the wording of the answer."""
    answer: str = ""
    finished: bool = False  # True only when Claude ended its turn normally
    stopped_by: str = ""  # the last stop_reason, or "round limit"
    rounds: int = 0
    calls: list[str] = field(default_factory=list)  # the tools Claude asked for, in order
    messages: list[dict] = field(default_factory=list)  # the whole history


def quiet(line: str) -> None:
    """The default log: say nothing."""


def words(response) -> str:
    return "".join(b.text for b in response.content if b.type == "text")


def one_by_one(call_tool, calls: list) -> list[dict]:
    """Run the calls of one reply in their order. subagents/ hands run_agent another one, which runs them side by side."""
    return [call_tool(call.name, call.input) for call in calls]


def run_tools(response, call_tool, log=quiet, run_calls=one_by_one) -> list[dict]:
    """Run every tool Claude asked for in one reply, and return one tool_result for each call."""
    results = []
    calls = [b for b in response.content if b.type == "tool_use"]
    # Step 3: Claude asks, this code runs the tool. The result carries the id of its call. A failure
    # goes back as well, marked is_error, so that Claude can react to it.
    for block, result in zip(calls, run_calls(call_tool, calls)):
        results.append({"type": "tool_result", "tool_use_id": block.id,
                        "content": result["content"], "is_error": result["isError"]})
        given = " ".join(str(v) for v in block.input.values())
        log(f"[3]   {block.name} {given[:60]} -> {'error' if result['isError'] else 'ok'}")
    return results


def run_agent(client, request: str, *, system: str, tools: list[dict], call_tool, history: list[dict] | None = None,
              max_rounds: int = MAX_ROUNDS, log=quiet, run_calls=one_by_one) -> Run:
    """Loop until Claude ends its turn. call_tool(name, input) returns {"content": [...], "isError": bool}. It is the
    one place where a tool runs, so a check before a call or a change to its result can be wrapped around it.
    `history` is the messages of an earlier run to go on from; that list itself is not changed. `run_calls` runs all
    the calls of one reply and returns their results in the same order."""
    # Step 1: The history starts with the request. The API keeps nothing between two calls, so this list
    # is all that Claude knows, and every round sends all of it.
    messages = [*(history or []), {"role": "user", "content": request}]
    run = Run(messages=messages)
    log(f"[1] request: {request}")

    for round_no in range(1, max_rounds + 1):
        response = client.messages.create(model=MODEL, max_tokens=16000, system=system, tools=tools, messages=messages)
        # Step 2: Read stop_reason first. Text decides nothing: Claude can write a sentence and ask for a
        # tool in the same reply. "tool_use" is the only value that keeps the loop going.
        run.rounds, run.stopped_by = round_no, response.stop_reason
        log(f"[2] round {round_no}: {response.stop_reason}{', with text' if words(response) else ''}")

        if response.stop_reason == "tool_use":
            results = run_tools(response, call_tool, log, run_calls)
            run.calls += [b.name for b in response.content if b.type == "tool_use"]
            # Step 4: Add Claude's reply unchanged, then all the results in ONE user message. The next round
            # sends them too, so Claude can decide from what it just learned.
            messages.append({"role": "assistant", "content": response.content})
            messages.append({"role": "user", "content": results})
            log(f"[4]   history: {len(messages)} messages")
            continue

        # Step 5: "end_turn" is the only normal way out, whatever the text says. max_tokens, refusal and the
        # rest are reported as unfinished, and no tool of that reply runs: a cut-off call can look complete.
        run.finished = response.stop_reason == "end_turn"
        run.answer = words(response) if run.finished else f"[stopped early: {response.stop_reason}]"
        if run.finished and response.content:  # the answer is part of the history, for a run that goes on from here
            messages.append({"role": "assistant", "content": response.content})
        log(f"[5] {response.stop_reason}: {run.answer}")
        return run

    # Step 7: The safety net. Only a run that never ends gets here, and it counts as unfinished: the
    # limit protects the budget, it doesn't say that the work is done.
    run.stopped_by = "round limit"
    run.answer = f"[stopped: {max_rounds} rounds without an end]"
    return run


def request_for(claim_id: str) -> str:
    return f"New claim {claim_id}. Decide where it goes."


def process_claim(client, claim_id: str, *, max_rounds: int = MAX_ROUNDS, log=quiet) -> Run:
    """One claim from start to end. An unfinished run is no decision, so a person gets the claim. The same goes for a run
    that ends normally but sends the claim nowhere."""
    run = run_agent(client, request_for(claim_id), system=SYSTEM, tools=claim_tools.TOOLS, call_tool=claim_tools.call_tool,
                    max_rounds=max_rounds, log=log)
    if not run.finished:
        store.hand_over(claim_id, f"unfinished: {run.stopped_by}")
    elif store.outcome(claim_id) == "not decided":
        store.hand_over(claim_id, "the run ended without a decision")
    return run


def main() -> None:
    from claude_env import LIVE, get_client
    from demo.claims_desk import SCRIPT
    from explain import explained
    from loop import old_loops

    say = explained({
        1: "The API keeps nothing between calls. This list is all that Claude knows, so every round sends all of it.",
        2: "The loop reads stop_reason, not the text. tool_use means that Claude is waiting for a result.",
        3: "Claude only asks for a tool. The code runs it, and the result carries the id of the call.",
        4: "Claude's reply and the results both join the history. Without them it would ask for the same again.",
        5: "end_turn is the only normal way out, whatever the text says. Anything else counts as unfinished.",
        6: "No order of tools is in the code. Claude picks each one from its description and the last result.",
        7: "The round limit is a safety net for a run that never ends. It is far above what a claim needs.",
    })
    client = get_client(SCRIPT)

    def title(claim_id: str) -> None:
        claim = store.claim(claim_id)
        print(f"{claim_id}: {claim['what']}, ${claim['amount']:,.2f}, policy {claim['policy_id']}")

    def before(mistake: str, claim_id: str, old_loop) -> None:
        """The same claim in an earlier loop, with the mistake it made. Scripted replies only."""
        if not LIVE:
            store.reset()
            did = old_loop(client, claim_id)
            print(f"  BEFORE, {mistake}\n    {did}\n    result: {store.outcome(claim_id)}")
        store.reset()

    title("CL-301")
    before("a loop that goes on until it reads \"completed\":", "CL-301", old_loops.reads_the_words)
    before("a loop that leaves the results out of the history:", "CL-301", old_loops.forgets_results)
    print("  AFTER, the loop as it is now:")
    process_claim(client, "CL-301", log=say)
    print(f"    result: {store.outcome('CL-301')}\n")

    title("CL-302")
    before("the same three calls for every claim:", "CL-302", old_loops.fixed_order)
    print("  AFTER, this claim and a small one:")
    for claim_id in ("CL-302", "CL-304"):
        run = process_claim(client, claim_id)
        say(f"[6] {claim_id}: {', '.join(run.calls) or 'no tool'}")
        print(f"    result: {store.outcome(claim_id)}")

    print()
    title("CL-303")
    before("a limit of 5 rounds as its way to stop:", "CL-303", old_loops.stops_at_five)
    print("  AFTER, the loop as it is now:")
    run = process_claim(client, "CL-303")
    say(f"[7] ended by {run.stopped_by}, round {run.rounds} of at most {MAX_ROUNDS}")
    print(f"    calls: {', '.join(run.calls) or 'no tool'}\n    result: {store.outcome('CL-303')}")


if __name__ == "__main__":
    main()
