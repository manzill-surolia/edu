"""
S2.5 · Iterate with an interview, examples and tests
Domain 3 · Claude Code Configuration & Workflows (20%)

WHAT THE EXAM TESTS
  - Two or three input/output examples say more than prose when a
    description can be read in several ways.
  - Test-driven iteration: write the tests first, then send the failures
    back until they pass.
  - The interview pattern: let Claude ask questions before it builds
    something you haven't thought through.
  - Problems that affect each other go in ONE message; independent
    problems can go one at a time.

KEY IDEAS
  - In Claude Code you type these messages in one session, and Claude
    runs the test file itself. Here the page sends them through the API,
    so you can see each one.
  - Distractor: "describe the wanted result again, in more detail".
    Wrong: prose that was misread once is misread again. Show the pair
    (input, output).
  - Distractor: "say: it still gets some weights wrong, please fix it".
    Wrong: it names no case. Send the input, the result and the expected
    value.
  - Distractor: "ask Claude whether the code is right now". Wrong: the
    tests decide.

RUN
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


def agree_on_the_task(client, messages: list, idea: str, decisions: str, examples: list,
                      edge_cases: list, say=print) -> tuple[str, list]:
    """Before any code: returns the request with its examples, and the tests."""
    # Step 1: Interview first. One sentence of prose hides decisions nobody has made yet. Claude's questions
    # bring them up now, when an answer costs a line of text and not a rewrite.
    questions = ask(client, messages, f"{idea}\nDon't write code yet. Ask me at most 3 short questions about cases "
                                      "I may have forgotten.")
    say("[1] Claude asks:\n" + "\n".join("      " + q for q in questions.splitlines()))

    # Step 2: Answer, and add examples. "Turn it into grams" can be read in several ways; ("heavy", None) can't.
    # The exam's number is two or three. We use four, because each one settles a different case.
    request = f"{decisions}\nExamples:\n" + "\n".join(f"parse_weight({i!r}) == {o!r}" for i, o in examples)
    say(f"\n[2] we answer, with {len(examples)} examples such as\n      {request.splitlines()[-1]}")

    # Step 3: Write the tests before the code, from the decisions and not from Claude's answer. They go
    # further than the examples, so a function that only copes with the examples fails.
    tests = examples + edge_cases
    say(f"\n[3] {len(tests)} tests are ready, no code yet")
    return request, tests


def iterate(client, messages: list, request: str, tests: list, say=print) -> bool:
    """Ask, test, send the failures back. True when every test passes."""
    message = request + "\nNow write the function."
    for attempt in range(1, MAX_ATTEMPTS + 1):
        # Step 4: Ask for the code in the same session, so Claude still has the questions, the answers and
        # its last attempt. The schema gives us the source only, without any text around it.
        code = json.loads(ask(client, messages, message, output_config=CODE_FORMAT))["code"]
        say(f"\n[4] attempt {attempt}: {len(code.splitlines())} lines of code")

        # Step 5: Let the tests decide whether it is done, not Claude's own opinion and not a quick look.
        passed, failures = run_tests(code, tests)
        say(f"[5]   {passed} of {len(tests)} tests pass")
        if not failures:
            return True
        if attempt == MAX_ATTEMPTS:
            break  # nothing more is sent, so don't say it was

        # Step 6: Send every failure with input, result and expected value, all in one message, because fixes in one
        # function can affect each other. Here "1,5 KG" needs two: with only the letter case fixed it goes from None
        # to 15000, which is worse. Independent bugs can go one at a time.
        message = "These tests fail. Fix them together:\n" + "\n".join(failures)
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
