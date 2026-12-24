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

        # Step 1: Show bug 1: the words in the text decide when to stop.
        #   Why: "Summary so far" is no end; the same reply asks for more files.
        #   - The loop returns before those calls run.
        #   - Half a trace goes out as the answer.
        if "summary" in run.answer.lower():
            log(f'[1] round {round_no}: "summary" is in the text, so it returns')
            log(f'    "{run.answer}"\n    calls of that reply that never run: {len(calls_in(response))}')
            run.stopped_by, run.finished = "the word", True
            return run

        # Step 2: Show bug 2: stop_reason is never read.
        #   Why: Claude ended its turn with the answer, but without the word.
        #   - So the loop sends "Continue.".
        #   - Claude can only search for the same again.
        results = run_calls(response, run)
        messages.append({"role": "assistant", "content": response.content})
        messages.append({"role": "user", "content": results or "Continue."})
        if not results:
            log(f'[2] round {round_no}: the answer, without the word. It sends "Continue."')
            asked_again = True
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
