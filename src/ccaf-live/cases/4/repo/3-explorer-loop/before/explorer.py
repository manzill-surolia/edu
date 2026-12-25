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


# waits_for_a_word(): the first old loop. It stops as soon as the model writes "summary" in its text, and never reads stop_reason.
#   def waits_for_a_word(...)  makes a function with this name; main() in
#                              agent/explorer.py runs it, and so do the
#                              tests
#   client                     the connection to the model
#   question: str              input: "Trace the authentication flow
#                              from login endpoint to database."
#   log=quiet                  where the log goes; quiet writes it nowhere
#   -> Exploration             returns an Exploration: what happened
def waits_for_a_word(client, question: str, log=quiet) -> Exploration:
    # The conversation starts with one user message: the question.
    messages = [{"role": "user", "content": question}]

    # run keeps what happens; it holds the same messages list, so every message added below is in run.messages too.
    run = Exploration(messages=messages)

    # asked_again notes whether the loop has sent "Continue." yet; it starts as False.
    asked_again = False

    # We go round after round, counting from 1, at most MAX_ITERATIONS (10) times.
    for round_no in range(1, MAX_ITERATIONS + 1):
        # ask() sends the prompt, the tools and all messages so far to the model with client.messages.create(), and returns its reply.
        response = ask(client, messages)

        # We note the round's number in run.rounds.
        run.rounds = round_no

        # We note the reply's text in run.answer, which words(response) joins from its text blocks; stop_reason is never read.
        run.answer = words(response)

        #   Good practice: End an agent loop on stop_reason, never on words in the model's text, because a reply can say "Summary" and still ask for tools.

        #   Bad practice: Stopping when "summary" appears (waits_for_a_word) skips the calls of that reply and returns half a trace as the answer.

        # Step 1:

        # The mistake: if the text holds the word "summary" (lower() makes it lower case first), the loop stops here, whatever stop_reason says.
        if "summary" in run.answer.lower():
            # We log under step 1 that the word is in the text, so the loop returns.
            log(f'[1] round {round_no}: "summary" is in the text, so it returns')

            # We count the tool calls that calls_in(response) still finds in that reply, with len(): none of them ever runs.
            unrun_calls = len(calls_in(response))

            # We log the text, and that count.
            log(f'    "{run.answer}"\n    calls of that reply that never run: {unrun_calls}')

            # stopped_by names the word as what ended the run.
            run.stopped_by = "the word"

            # The mistake: finished = True calls half a trace an answer, so the engineer can't tell it from a full one.
            run.finished = True

            # We return the run as if it were done.
            return run

        #   Good practice: Read stop_reason on every reply: "end_turn" means the model has finished, so return its answer instead of asking it to go on.

        #   Bad practice: Sending "Continue." after a finished answer, as the old loop does, makes the model repeat its searches with small changes until the cap is hit.

        # Step 2:

        # run_calls() runs every call of the reply; a reply without calls gives an empty list.
        results = run_calls(response, run)

        # We add the model's reply to messages as an assistant message.
        messages.append({"role": "assistant", "content": response.content})

        # The mistake: with no results to send, "Continue." takes their place (`or` takes the second when the list is empty), and the finished answer is passed over.
        messages.append({"role": "user", "content": results or "Continue."})

        # A reply without calls was the answer, but the loop only notes that it asked again.
        if not results:
            # We log under step 2 that the answer came without the word, and that the loop sends "Continue.".
            log(f'[2] round {round_no}: the answer, without the word. It sends "Continue."')

            # asked_again becomes True, so the rounds after it log their searches.
            asked_again = True
        elif asked_again:
            # From then on, each round logs the last call it ran (run.calls[-1]): the search the model makes again.
            log(f"    round {round_no}: {run.calls[-1]}")

    # BUG 4: a number ends the run: after MAX_ITERATIONS rounds, stopped_by names the cap.
    run.stopped_by = f"the cap of {MAX_ITERATIONS}"

    # The mistake: finished = True, so the last sentence is returned as if it were the answer.
    run.finished = True

    # We return the run, as if it were finished.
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
