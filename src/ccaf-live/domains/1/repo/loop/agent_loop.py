"""
The claims loop: stop_reason ends it, not a word or a count.

Claude asks for tools; this code runs them and sends the results back.
  - The loop goes on while stop_reason is "tool_use".
  - The round limit is a safety net, never the normal way out.

Run:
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

    #   Good practice: run every tool_use Claude asks for and answer each with a tool_result carrying its id, failures marked is_error, so Claude can match and react to each one.

    #   Bad practice: skipping a call, or dropping one that failed: every tool_use needs its tool_result in the very next message, or the API refuses the request.

    # Step 3:

    for block, result in zip(calls, run_calls(call_tool, calls)):
        # tool_use_id=block.id ties the result to its call; is_error is True when call_tool(name, input) failed, so Claude can react.
        results.append({"type": "tool_result", "tool_use_id": block.id,
                        "content": result["content"], "is_error": result["isError"]})
        # The log line shows the tool, the start of its input, and whether it worked.
        given = " ".join(str(v) for v in block.input.values())
        log(f"[3]   {block.name} {given[:60]} -> {'error' if result['isError'] else 'ok'}")
    return results


#   Good practice: keep the whole message list in your own code and send all of it with every request: each call knows only what that request carries.

#   Bad practice: sending only the newest message each round: Claude has lost the request and everything found so far, and starts over or guesses.

def run_agent(client, request: str, *, system: str, tools: list[dict], call_tool, history: list[dict] | None = None,
              max_rounds: int = MAX_ROUNDS, log=quiet, run_calls=one_by_one) -> Run:
    """Loop until Claude ends its turn.

    call_tool(name, input) returns {"content": [...], "isError": bool}.
      - It is the one place where a tool runs, so a check before a call
        or a change to its result can be wrapped around it.
    `history`: the messages of an earlier run to go on from (not changed).
    `run_calls`: runs all calls of one reply; results in the same order.
    """
    # Step 1:

    messages = [*(history or []), {"role": "user", "content": request}]
    # Run(messages=messages) holds that same list, so the record of the run always shows the whole history.
    run = Run(messages=messages)
    log(f"[1] request: {request}")

    for round_no in range(1, max_rounds + 1):
        response = client.messages.create(model=MODEL, max_tokens=16000, system=system, tools=tools, messages=messages)

        #   Good practice: branch your loop on stop_reason only, and treat the reply's text as something to show, never as a sign of whether Claude is done.

        #   Bad practice: checking the text for words like "done" or "I'll check": a reply can sound finished while it asks for a tool, or the other way round.

        # Step 2:

        run.rounds, run.stopped_by = round_no, response.stop_reason
        # words(response) is used only to note in the log that the reply had text too; it decides nothing.
        log(f"[2] round {round_no}: {response.stop_reason}{', with text' if words(response) else ''}")

        if response.stop_reason == "tool_use":
            results = run_tools(response, call_tool, log, run_calls)
            run.calls += [b.name for b in response.content if b.type == "tool_use"]

            #   Good practice: after each tool round, append Claude's reply unchanged, then one user message with all its tool_results, before you call the API again.

            #   Bad practice: leaving the results out of the history, as forgets_results does: each round looks like the first, and Claude asks for the same tool again and again.

            # Step 4:

            messages.append({"role": "assistant", "content": response.content})
            # Then one user message that holds every tool_result from run_tools(response, call_tool, log, run_calls).
            messages.append({"role": "user", "content": results})
            log(f"[4]   history: {len(messages)} messages")
            # continue starts the next round, which sends the longer history.
            continue

        #   Good practice: treat only stop_reason "end_turn" as finished, and handle max_tokens, refusal and any other value as unfinished work, whatever the text says.

        #   Bad practice: ending on any reply that isn't tool_use and taking it as a decision: a reply cut off by max_tokens lets a half-worked case through.

        # Step 5:

        run.finished = response.stop_reason == "end_turn"
        # words(response) becomes the answer only for a finished reply; any other gets "[stopped early: ...]" instead.
        run.answer = words(response) if run.finished else f"[stopped early: {response.stop_reason}]"
        # A finished answer joins the history as well, so a later run that goes on from here sees it.
        if run.finished and response.content:
            messages.append({"role": "assistant", "content": response.content})
        log(f"[5] {response.stop_reason}: {run.answer}")
        # Returning here ends the loop; process_claim(client, claim_id) then gives an unfinished claim to a person.
        return run

    #   Good practice: let end_turn end the loop, and set the round limit far above any real run, only as a safety net; mark a run that hits it as unfinished.

    #   Bad practice: a low cap as the main way out, like stops_at_five: a run that needs 6 rounds is cut off mid-task, after some of its actions have already happened.

    # Step 7:

    run.stopped_by = "round limit"
    # run.finished stays False and the answer says so, so process_claim(client, claim_id) hands the claim to a person.
    run.answer = f"[stopped: {max_rounds} rounds without an end]"
    return run


def request_for(claim_id: str) -> str:
    return f"New claim {claim_id}. Decide where it goes."


def process_claim(client, claim_id: str, *, max_rounds: int = MAX_ROUNDS, log=quiet) -> Run:
    """One claim from start to end.

    An unfinished run is no decision, so a person gets the claim.
    So does a run that ends normally but sends the claim nowhere.
    """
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
