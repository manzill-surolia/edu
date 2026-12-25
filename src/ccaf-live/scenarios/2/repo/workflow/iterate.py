"""
Iterate with an interview, examples and tests until the code is right.

Claude asks first; our answers and examples go into the request.
  - Tests are written before the code, from the decisions.
  - Every failure goes back in one message, until all tests pass.

Run:
  python -m workflow.iterate          scripted replies, no key needed
  python -m workflow.iterate --live   real Claude; asks you before it
                                      runs the code Claude wrote
"""

from __future__ import annotations

import json
import sys
import textwrap

from claude_env import LIVE, MODEL

MAX_ATTEMPTS = 4
CODE_FORMAT = {"format": {"type": "json_schema", "schema": {
    "type": "object", "properties": {"code": {"type": "string", "description": "Python source, no Markdown"}},
    "required": ["code"], "additionalProperties": False}}}


def ask(client, messages: list, message: str, **options) -> str:
    """Add one user message to the session and return Claude's text."""
    messages.append({"role": "user", "content": message})
    response = client.messages.create(model=MODEL, max_tokens=16000, messages=messages, **options)
    if response.stop_reason != "end_turn":  # refusal, max_tokens, schema_enforcement_failed: no usable answer
        sys.exit(f"Stopped: {response.stop_reason}")
    messages.append({"role": "assistant", "content": response.content})
    return "".join(block.text for block in response.content if block.type == "text")


def run_tests(code: str, tests: list) -> tuple[int, list[str]]:
    """Return how many tests pass, and one line per failure: the input, what came back, what was expected."""
    if LIVE:  # this code came from a model a moment ago: read it before it runs on your machine
        print("\n" + textwrap.indent(code, "      ") + "\n")
        if input("Run this code here? [y/N] ").strip().lower() != "y":
            sys.exit("Not run.")
    space: dict = {}
    try:
        exec(code, space)  # noqa: S102 - see the question above
    except Exception as exc:  # noqa: BLE001
        return 0, [f"the code doesn't load: {exc}"]
    failures = []
    for given, expected in tests:
        try:
            got = space["parse_weight"](given)
        except Exception as exc:  # noqa: BLE001
            got = f"{type(exc).__name__}: {exc}"
        if got != expected:
            failures.append(f"parse_weight({given!r}) returned {got!r}, expected {expected!r}")
    return len(tests) - len(failures), failures


#   Good practice: ask the model to ask you a few questions before it writes code, because otherwise it silently picks an answer for every case you didn't mention.

#   Bad practice: asking for code straight from a one-line idea: the model guesses what "1,5 kg" or a bare number means, and you find out only when the code is wrong.

# agree_on_the_task(): before any code, the model asks its questions; then we write the request, with our decisions and examples, and the tests.
#   def agree_on_the_task(...)  makes a function with this name; main() and
#                               tests/test_iterate.py run it
#   client                      the connection to the model
#   messages: list              input: the session's history, [] at first
#   idea: str                   input: "I need a Python function ..."
#   decisions: str              input: our answers to its questions:
#                               "A comma is a decimal comma ..."
#   examples: list              input: (input, output) pairs: ("500g", 500)
#   edge_cases: list            input: more tests: ("2 LB", 907)
#   say=print                   where the run's lines go; print by default
#   -> tuple[str, list]         returns the request, and the tests
def agree_on_the_task(client, messages: list, idea: str, decisions: str, examples: list,
                      edge_cases: list, say=print) -> tuple[str, list]:
    # Step 1:

    # ask() adds the idea and "Don't write code yet. Ask me at most 3 short questions" to messages, sends them to the model and returns its text.
    questions = ask(client, messages, f"{idea}\nDon't write code yet. Ask me at most 3 short questions about cases "
                                      "I may have forgotten.")

    # We start an empty list for the questions as the run prints them.
    indented = []

    # We go through the model's text one line at a time (splitlines()): one question per line.
    for question in questions.splitlines():
        # We add the question with six spaces in front of it.
        indented.append("      " + question)

    # We print the questions under the [1] line, one under another ("\n".join), so that we can answer every one.
    say("[1] Claude asks:\n" + "\n".join(indented))

    #   Good practice: put a few input and output examples in a request for code, one per kind of case, including an input that should be rejected, so the model has nothing to guess.

    #   Bad practice: describing the result only in words, such as "turn it into grams": the model decides by itself what comes back for text that is no weight.

    # Step 2:

    # The request is our decisions, then "Examples:" and one line per (input, output) pair, written as parse_weight(input) == output (`!r` prints a value the way Python writes it).
    #   f"{decisions}\nExamples:\n"  our answers, then the heading Examples:
    #   for i, o in examples         each pair: i the input, o the output
    #   f"parse_weight(...) == ..."  a line: parse_weight('500g') == 500
    #   "\n".join(...)               puts those lines one under another
    request = f"{decisions}\nExamples:\n" + "\n".join(f"parse_weight({i!r}) == {o!r}" for i, o in examples)

    # The run shows how many examples there are, and the last line of request: the example for text that is no weight, "heavy".
    #   len(examples)             4: how many examples there are
    #   request.splitlines()[-1]  the last line of request:
    #                             parse_weight('heavy') == None
    say(f"\n[2] we answer, with {len(examples)} examples such as\n      {request.splitlines()[-1]}")

    #   Good practice: write the tests from your decisions before the model writes any code, with edge cases the examples don't show, so the code can't just fit the examples.

    #   Bad practice: asking the model for tests after the code: they tend to check what the code does, not what you decided, so its mistakes pass.

    # Step 3:

    # We join the examples and the edge cases they don't show into one list of tests, with +.
    tests = examples + edge_cases

    # No code exists yet: the run says how many tests wait for the first attempt.
    say(f"\n[3] {len(tests)} tests are ready, no code yet")

    # We return the request and the tests together, as a tuple.
    return request, tests


# iterate(): asks for the code, tests it and sends the failures back, until every test passes or the attempts run out.
#   def iterate(...)  makes a function with this name; main() and
#                     tests/test_iterate.py run it
#   client            the connection to the model
#   messages: list    input: the history: its questions, our answers
#   request: str      input: our decisions and examples, as text
#   tests: list       input: 9 (input, output) pairs: ("2 LB", 907)
#   say=print         where the run's lines go; print by default
#   -> bool           returns True when every test passes
def iterate(client, messages: list, request: str, tests: list, say=print) -> bool:
    # The first message is the request with "Now write the function." added at the end.
    message = request + "\nNow write the function."

    # We try at most MAX_ATTEMPTS times; range(1, MAX_ATTEMPTS + 1) counts the attempts 1, 2, 3, 4.
    for attempt in range(1, MAX_ATTEMPTS + 1):
        #   Good practice: ask for the code in the same conversation as the questions and answers, because the model knows only what is in the messages you send it.

        #   Bad practice: starting a new conversation for the code: the model knows none of the answers or examples, so you must retell them or it guesses again.

        # Step 4:

        # ask() sends the message in the same conversation with output_config=CODE_FORMAT, so the model answers with JSON text: {"code": "..."}.
        answer = ask(client, messages, message, output_config=CODE_FORMAT)

        # json.loads reads the JSON text into a dict, and we keep its "code": the Python source of this attempt.
        code = json.loads(answer)["code"]

        # We count the lines of the code: len() of the list that splitlines() gives.
        line_count = len(code.splitlines())

        # The run prints the size of each attempt, in lines.
        say(f"\n[4] attempt {attempt}: {line_count} lines of code")

        #   Good practice: let tests decide when code is done, and run every test on every attempt, because the model saying "done", or code that looks right, is not proof.

        #   Bad practice: trusting the model's "it's done": in this run the first attempt looked fine but failed 2 of 9 tests, on "1,5 KG" and "2 LB".

        # Step 5:

        # run_tests(code, tests) runs every test on this attempt and gives back how many passed and one line per failure.
        #   run_tests(code, tests)  runs the 9 tests on this attempt's code
        #   passed, failures = ...  fills two names: 7, and the 2 failures
        passed, failures = run_tests(code, tests)

        # The run prints how many of the tests pass.
        say(f"[5]   {passed} of {len(tests)} tests pass")

        # If there is no failure, every test passes, so the work is done and we return True.
        if not failures:
            return True

        # If the last attempt failed too, break stops the loop here, before a [6] line could say that the failures were sent back.
        if attempt == MAX_ATTEMPTS:
            break

        #   Good practice: send all related failures back in one message, each with its input, what came back and what was expected, so the model can fix them together.

        #   Bad practice: sending one failure at a time: fix only the capital letters and "1,5 KG" goes from None to 15000, a wrong number that is worse than no answer.

        # Step 6:

        # The next message lists every failure, one per line with join, under "These tests fail. Fix them together:".
        message = "These tests fail. Fix them together:\n" + "\n".join(failures)

        # We start an empty list for the failures as the run prints them.
        shown = []

        # We go through the failures one at a time.
        for failure in failures:
            # We add the failure with six spaces in front of it.
            shown.append("      " + failure)

        # The run shows exactly what was sent back, one failure under another ("\n".join).
        say("[6]   sent back:\n" + "\n".join(shown))

    # We start an empty list for the failures that are left, as the run prints them.
    left = []

    # We go through the failures of the last attempt one at a time.
    for failure in failures:
        # We add the failure with six spaces in front of it.
        left.append("      " + failure)

    # We print the failures that are left, one under another, and tell the reader to read the code or go back to the examples.
    print(f"\nStill failing after {MAX_ATTEMPTS} attempts:\n" + "\n".join(left)
          + "\nRead the code yourself, or go back to the examples.")

    # Some tests still fail, so we return False.
    return False


def main() -> None:
    from claude_env import get_client
    from demo import weight_replies as task
    from explain import explained

    say = explained({
        1: "Task: turn typed weights into grams. Claude asks first, so open decisions come up while an answer costs one line.",
        2: "A description can be read in several ways, an example with its input and result can't.",
        3: "The tests come first and go further than the examples, so code that only copes with the examples fails.",
        4: "We ask in the same session, so Claude still has the questions, the answers and any earlier attempt.",
        5: "The tests decide whether the code is done, not Claude's own opinion and not a quick look.",
        6: "Every failure goes back with its input, result and expected value, all in one message: fixes can affect each other.",
    })
    client, messages = get_client(task.SCRIPT), []
    request, tests = agree_on_the_task(client, messages, task.IDEA, task.DECISIONS, task.EXAMPLES, task.EDGE_CASES, say)
    iterate(client, messages, request, tests, say)


if __name__ == "__main__":
    main()
