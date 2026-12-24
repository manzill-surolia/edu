"""
The two loops the agent had before, with their four bugs.

Kept to compare with agent/explorer.py:
  - the same prompt, tools and question; another way to end.
  - Both call whatever they return an answer,
    so the engineer can't tell a full trace from half of one.
  - BUG 2 is in both loops: nobody reads stop_reason.
"""

from __future__ import annotations

from agent.explorer import Exploration, ask, calls_in, quiet, run_calls, words

MAX_ITERATIONS = 10


def waits_for_a_word(client, question: str, log=quiet) -> Exploration:
    """The first loop: the exploration is over when Claude writes "summary"."""
    messages = [{"role": "user", "content": question}]
    run, asked_again = Exploration(messages=messages), False
    for round_no in range(1, MAX_ITERATIONS + 1):
        response = ask(client, messages)
        run.rounds, run.answer = round_no, words(response)

        # Step 1: Show bug 1, checking natural language for completion: the word "summary" decides when to stop.
        #
        #   In round 4 Claude writes "Summary so far: login.py calls sign_in.py." while the same reply still asks to read three more files. The old loop sees the word and stops, so it returns incomplete answers before all tools finish executing: half a trace goes out as the answer.
        #
        #   Good practice: End an agent loop on stop_reason, never on words in Claude's text, because a reply can say "Summary" and still ask for tools.
        #   Bad practice: Stopping when "summary" appears (waits_for_a_word) skips the calls of that reply and returns half a trace as the answer.
        #
        #   This is the loop as it was: waits_for_a_word(client, question, log) looks for the word in Claude's text and returns as soon as it finds it.
        # words(response) is all of Claude's text in the reply; one "summary" in it is enough to stop the loop.
        if "summary" in run.answer.lower():
            log(f'[1] round {round_no}: "summary" is in the text, so it returns')
            # calls_in(response) still holds the tool calls of that reply: none of them ever runs.
            log(f'    "{run.answer}"\n    calls of that reply that never run: {len(calls_in(response))}')
            # finished = True calls half a trace an answer, so the engineer can't tell it from a full one.
            run.stopped_by, run.finished = "the word", True
            return run

        # Step 2: Show bug 2, not checking stop_reason at all: it keeps calling Grep even after finding all results.
        #
        #   In another run Claude ends its turn with the full answer but never writes "summary". The loop doesn't read stop_reason, so it can't see that Claude is done: it sends "Continue.", and Claude, with nothing left to find, keeps calling Grep repeatedly with slight query variations until the cap of 10.
        #
        #   Good practice: Read stop_reason on every reply: "end_turn" means Claude has finished, so return its answer instead of asking it to go on.
        #   Bad practice: Sending "Continue." after a finished answer, as the old loop does, makes Claude repeat its searches with small changes until the cap is hit.
        #
        #   This is the same old loop on replies without the word: waits_for_a_word(client, question, log) runs the calls with run_calls(response, run) and answers a reply without calls with "Continue.".
        # run_calls(response, run) runs whatever calls the reply has; the reply with the answer has none.
        results = run_calls(response, run)
        messages.append({"role": "assistant", "content": response.content})
        # With no results to send, "Continue." takes their place, and the finished answer is passed over.
        messages.append({"role": "user", "content": results or "Continue."})
        # A reply without calls was the answer, but the loop only notes that it asked again.
        if not results:
            log(f'[2] round {round_no}: the answer, without the word. It sends "Continue."')
            asked_again = True
        # From then on, each round logs the search Claude makes again.
        elif asked_again:
            log(f"    round {round_no}: {run.calls[-1]}")

    # BUG 4: a number ends the run.
    # The last sentence is returned as if it were the answer.
    run.stopped_by, run.finished = f"the cap of {MAX_ITERATIONS}", True
    return run


def waits_for_no_tool_call(client, question: str) -> Exploration:
    """The first repair: forget the word. A reply without a tool call is the answer."""
    messages = [{"role": "user", "content": question}]
    run = Exploration(messages=messages)
    for round_no in range(1, MAX_ITERATIONS + 1):
        response = ask(client, messages)
        run.rounds, run.answer = round_no, words(response)
        results = run_calls(response, run)
        if not results:  # BUG 3: the tokens can run out in the middle of a sentence, and that has no tool call either
            run.stopped_by, run.finished = "no tool call", True
            return run
        messages.append({"role": "assistant", "content": response.content})
        messages.append({"role": "user", "content": results})
    run.stopped_by, run.finished = f"the cap of {MAX_ITERATIONS}", True  # BUG 4 again
    return run
