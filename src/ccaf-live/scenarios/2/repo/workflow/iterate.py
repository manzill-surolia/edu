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


#   Good practice: ask Claude to ask you a few questions before it writes code, because otherwise it silently picks an answer for every case you didn't mention.

#   Bad practice: asking for code straight from a one-line idea: Claude guesses what "1,5 kg" or a bare number means, and you find out only when the code is wrong.

def agree_on_the_task(client, messages: list, idea: str, decisions: str, examples: list,
                      edge_cases: list, say=print) -> tuple[str, list]:
    """Before any code: returns the request with its examples, and the tests."""
    # Step 1:

    questions = ask(client, messages, f"{idea}\nDon't write code yet. Ask me at most 3 short questions about cases "
                                      "I may have forgotten.")
    # Each question is printed on a line of its own, so that we can answer every one.
    say("[1] Claude asks:\n" + "\n".join("      " + q for q in questions.splitlines()))

    #   Good practice: put a few input and output examples in a request for code, one per kind of case, including an input that should be rejected, so Claude has nothing to guess.

    #   Bad practice: describing the result only in words, such as "turn it into grams": Claude decides by itself what comes back for text that is no weight.

    # Step 2:

    request = f"{decisions}\nExamples:\n" + "\n".join(f"parse_weight({i!r}) == {o!r}" for i, o in examples)
    # The run shows the last example, the one for text that is no weight.
    say(f"\n[2] we answer, with {len(examples)} examples such as\n      {request.splitlines()[-1]}")

    #   Good practice: write the tests from your decisions before Claude writes any code, with edge cases the examples don't show, so the code can't just fit the examples.

    #   Bad practice: asking Claude for tests after the code: they tend to check what the code does, not what you decided, so its mistakes pass.

    # Step 3:

    tests = examples + edge_cases
    # No code exists yet: the tests wait for the first attempt.
    say(f"\n[3] {len(tests)} tests are ready, no code yet")
    return request, tests


def iterate(client, messages: list, request: str, tests: list, say=print) -> bool:
    """Ask, test, send the failures back. True when every test passes."""
    message = request + "\nNow write the function."
    for attempt in range(1, MAX_ATTEMPTS + 1):
        #   Good practice: ask for the code in the same conversation as the questions and answers, because Claude knows only what is in the messages you send it.

        #   Bad practice: starting a new conversation for the code: Claude knows none of the answers or examples, so you must retell them or it guesses again.

        # Step 4:

        code = json.loads(ask(client, messages, message, output_config=CODE_FORMAT))["code"]
        # The run prints the size of each attempt, in lines.
        say(f"\n[4] attempt {attempt}: {len(code.splitlines())} lines of code")

        #   Good practice: let tests decide when code is done, and run every test on every attempt, because Claude saying "done", or code that looks right, is not proof.

        #   Bad practice: trusting Claude's "it's done": in this run the first attempt looked fine but failed 2 of 9 tests, on "1,5 KG" and "2 LB".

        # Step 5:

        passed, failures = run_tests(code, tests)
        say(f"[5]   {passed} of {len(tests)} tests pass")
        # No failure: every test passes, so the work is done.
        if not failures:
            return True
        # The last attempt failed too: stop here, before a [6] line could say that the failures were sent back.
        if attempt == MAX_ATTEMPTS:
            break

        #   Good practice: send all related failures back in one message, each with its input, what came back and what was expected, so Claude can fix them together.

        #   Bad practice: sending one failure at a time: fix only the capital letters and "1,5 KG" goes from None to 15000, a wrong number that is worse than no answer.

        # Step 6:

        message = "These tests fail. Fix them together:\n" + "\n".join(failures)
        # The run shows exactly what was sent back.
        say("[6]   sent back:\n" + "\n".join("      " + f for f in failures))
    print(f"\nStill failing after {MAX_ATTEMPTS} attempts:\n" + "\n".join("      " + f for f in failures)
          + "\nRead the code yourself, or go back to the examples.")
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
