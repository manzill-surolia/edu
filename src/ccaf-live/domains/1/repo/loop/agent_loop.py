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
    finished: bool = False  # True only when the model ended its turn normally
    stopped_by: str = ""  # the last stop_reason, or "round limit"
    rounds: int = 0
    calls: list[str] = field(default_factory=list)  # the tools the model asked for, in order
    messages: list[dict] = field(default_factory=list)  # the whole history


def quiet(line: str) -> None:
    """The default log: say nothing."""


def words(response) -> str:
    return "".join(b.text for b in response.content if b.type == "text")


def one_by_one(call_tool, calls: list) -> list[dict]:
    """Run the calls of one reply in their order. subagents/ hands run_agent another one, which runs them side by side."""
    return [call_tool(call.name, call.input) for call in calls]


# run_tools(): runs every tool the model asked for in one reply.
#   def run_tools(...)    makes a function with this name
#   response              input: the model's reply, with its tool calls
#   call_tool             input: the function that runs one tool
#   log=quiet             where the log goes; quiet writes it nowhere
#   run_calls=one_by_one  how the calls run: one_by_one, in their order
#   -> list[dict]         returns a list: one tool_result for each call
def run_tools(response, call_tool, log=quiet, run_calls=one_by_one) -> list[dict]:
    # We start an empty list of tool_results.
    results = []

    # We start an empty list for the calls the model asked for.
    calls = []

    # We go through the blocks of the reply (response.content) one at a time, in their order.
    for block in response.content:
        # If the block asks for a tool (its type is "tool_use"), we add it to calls; any other block, such as text, is left out.
        if block.type == "tool_use":
            calls.append(block)

    #   Good practice: run every tool_use the model asks for and answer each with a tool_result carrying its id, failures marked is_error, so the model can match and react to each one.

    #   Bad practice: skipping a call, or dropping one that failed: every tool_use needs its tool_result in the very next message, or the API refuses the request.

    # Step 3:

    # We run all the calls, then go through each call with its result.
    #   run_calls(call_tool, calls)  runs them: one result for each call
    #   zip(calls, ...)              pairs each call with its result
    #   for block, result in ...     fills two names from each pair
    for block, result in zip(calls, run_calls(call_tool, calls)):
        # We add one tool_result for this call, so the model can match it to its call and react to a failure.
        #   results.append({...})    adds a dict at the end of results
        #   "type": "tool_result"    says what the dict is
        #   "tool_use_id": block.id  the id of the call that it answers
        #   "content": ...           what the tool gave back
        #   "is_error": ...          True when the tool failed
        results.append({"type": "tool_result", "tool_use_id": block.id,
                        "content": result["content"], "is_error": result["isError"]})

        # The values of the call's input as one text, for the log.
        #   block.input.values()  the input's values, without their names
        #   str(v) for v in ...   turns each value into text: "1840.0"
        #   " ".join(...)         one text of them: "P-21 water 1840.0"
        given = " ".join(str(v) for v in block.input.values())

        # If the tool failed (result["isError"] is True), we set status to "error" for the log.
        if result["isError"]:
            status = "error"
        else:
            # If not, we set status to "ok".
            status = "ok"

        # We log the tool, the start of its input, and whether it worked: "read_claim CL-301 -> ok".
        #   f"..."        a text with a value in each { }
        #   {given[:60]}  the first 60 characters of given
        #   {status}      "error" or "ok"
        log(f"[3]   {block.name} {given[:60]} -> {status}")

    # We return one tool_result for each call.
    return results


#   Good practice: keep the whole message list in your own code and send all of it with every request: each call knows only what that request carries.

#   Bad practice: sending only the newest message each round: the model has lost the request and everything found so far, and starts over or guesses.

# run_agent(): asks the model, and goes round while it asks for tools.
#   def run_agent(...)          makes a function with this name
#   client                      the connection to the model
#   request: str                input: what is asked, as text
#   *                           the inputs after it are given by name
#   system: str                 input: the system prompt
#   tools: list[dict]           input: the tools the model may ask for
#   call_tool                   input: the function that runs one tool
#   history: list[dict] | None  input: an earlier run's messages, or None
#   = None                      when it is left out: no earlier run
#   max_rounds: int             input: the most rounds it may go
#   = MAX_ROUNDS                when it is left out: 20
#   log=quiet                   where the log goes; quiet writes it nowhere
#   run_calls=one_by_one        how a reply's calls run: in their order
#   -> Run                      returns a Run: what happened in the run
def run_agent(client, request: str, *, system: str, tools: list[dict], call_tool, history: list[dict] | None = None,
              max_rounds: int = MAX_ROUNDS, log=quiet, run_calls=one_by_one) -> Run:
    # Step 1:

    # A new list of messages: the earlier ones, if any, then the request.
    #   history or []          the earlier messages; [] when there are none
    #   *(...)                 lays that list out, message by message
    #   {"role": "user", ...}  the request, as a message from the user
    #   [..., ...]             a new list: history itself is not changed
    messages = [*(history or []), {"role": "user", "content": request}]

    # Run(messages=messages) holds that same list, so the record of the run always shows the whole history.
    run = Run(messages=messages)

    # We log the request.
    log(f"[1] request: {request}")

    # We go round at most max_rounds times; round_no counts from 1.
    for round_no in range(1, max_rounds + 1):
        # We send the whole message list, the system prompt and the tools to the model with client.messages.create().
        #   client.messages.create(...)  sends it and waits for the reply
        #   model=MODEL                  which model answers
        #   max_tokens=16000             the reply's upper limit, in tokens
        #   system=system                the system prompt
        #   tools=tools                  the tools it may ask for
        #   messages=messages            the whole history, in every round
        response = client.messages.create(model=MODEL, max_tokens=16000, system=system, tools=tools, messages=messages)

        #   Good practice: branch your loop on stop_reason only, and treat the reply's text as something to show, never as a sign of whether the model is done.

        #   Bad practice: checking the text for words like "done" or "I'll check": a reply can sound finished while it asks for a tool, or the other way round.

        # Step 2:

        # We note this round's number in run.rounds.
        run.rounds = round_no

        # We note why the reply ended, its stop_reason, in run.stopped_by.
        run.stopped_by = response.stop_reason

        # If the reply has text too (words(response) is not ""), we set text_note to ", with text"; the text only feeds the log and decides nothing.
        if words(response):
            text_note = ", with text"
        else:
            # If not, we set text_note to "", so the log adds nothing after the stop_reason.
            text_note = ""

        # We log the round's number, its stop_reason and the note: "[2] round 3: tool_use, with text".
        log(f"[2] round {round_no}: {response.stop_reason}{text_note}")

        # If stop_reason is "tool_use", the model waits for tool results: we run the tools and send the results back.
        if response.stop_reason == "tool_use":
            # We run every tool the reply asks for with run_tools(response, call_tool, log, run_calls).
            results = run_tools(response, call_tool, log, run_calls)

            # We start an empty list for the names of the tools asked for in this reply.
            tool_names = []

            # We go through the blocks of the reply (response.content) one at a time, in their order.
            for block in response.content:
                # If the block asks for a tool (its type is "tool_use"), we add the tool's name to tool_names.
                if block.type == "tool_use":
                    tool_names.append(block.name)

            # We add those names at the end of run.calls (+= extends the list), so the run keeps every call in order.
            run.calls += tool_names

            #   Good practice: after each tool round, append the model's reply unchanged, then one user message with all its tool_results, before you call the API again.

            #   Bad practice: leaving the results out of the history, as forgets_results does: each round looks like the first, and the model asks for the same tool again and again.

            # Step 4:

            # We append the model's reply unchanged, as an assistant message.
            messages.append({"role": "assistant", "content": response.content})

            # Then we append one user message that holds every tool_result from run_tools(response, call_tool, log, run_calls).
            messages.append({"role": "user", "content": results})

            # We log how many messages the history holds now.
            log(f"[4]   history: {len(messages)} messages")

            # continue starts the next round, which sends the longer history.
            continue

        #   Good practice: treat only stop_reason "end_turn" as finished, and handle max_tokens, refusal and any other value as unfinished work, whatever the text says.

        #   Bad practice: ending on any reply that isn't tool_use and taking it as a decision: a reply cut off by max_tokens lets a half-worked case through.

        # Step 5:

        # The run is finished only when stop_reason is "end_turn"; max_tokens, refusal and any other value leave it unfinished.
        #   response.stop_reason == "end_turn"  a test: True or False
        #   run.finished = ...                  keeps that True or False
        run.finished = response.stop_reason == "end_turn"

        # If the run finished, we keep the reply's text, words(response), as the answer.
        if run.finished:
            run.answer = words(response)
        else:
            # If not, the reply's text is no decision, so we keep a note with the stop_reason as the answer: "[stopped early: max_tokens]".
            run.answer = f"[stopped early: {response.stop_reason}]"

        # If the run finished with content, we append the reply to the history as well, so a later run that goes on from here sees it.
        if run.finished and response.content:
            messages.append({"role": "assistant", "content": response.content})

        # We log the stop_reason and the answer.
        log(f"[5] {response.stop_reason}: {run.answer}")

        # We return the run, which ends the loop; process_claim(client, claim_id) then gives an unfinished claim to a person.
        return run

    #   Good practice: let end_turn end the loop, and set the round limit far above any real run, only as a safety net; mark a run that hits it as unfinished.

    #   Bad practice: a low cap as the main way out, like stops_at_five: a run that needs 6 rounds is cut off mid-task, after some of its actions have already happened.

    # Step 7:

    # The loop used all max_rounds without an end, so we note "round limit" as what stopped it.
    run.stopped_by = "round limit"

    # run.finished stays False and the answer says so, so process_claim(client, claim_id) hands the claim to a person.
    run.answer = f"[stopped: {max_rounds} rounds without an end]"

    # We return the unfinished run.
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
